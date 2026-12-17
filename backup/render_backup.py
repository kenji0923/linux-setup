#!/usr/bin/env python3
"""Makes the data for apply_backup.py (Windows) or apply_backup_linux.py
from the YAML settings in private/backup. Runs on this machine, for
deploy-backup.sh.

<host>.yaml lists the host's profiles under profiles: <name>: with their
sources. The settings of a profile are merged from the top-level keys of
defaults.yaml, its profiles.<name> and the host file's profiles.<name>; a
later one overrides an earlier one, except that excludes add up. For a
Linux host, the keys under linux: in defaults.yaml come after the top-level
keys, and its linux.profiles take the place of profiles. {host} and {name}
in a value are replaced.

On Windows the profile <name> becomes
C:\\ProgramData\\restic-backup\\<host>-<name>.json, run by the task
Restic-<Name>-<Host>. On Linux it becomes /etc/restic-backup/<host>-<name>.json,
run by root with the systemd units restic-<name>.service and .timer.
Keys outside the profile format of vss-restic-backup:
  daily_at   times of the scheduled task or timer, as HH:MM
  inventory  Linux: true to write what the machine has installed and
             enabled (machine-inventory.sh) into kInventoryDir before each
             backup, and back it up too
  before     Linux: commands run as root before each backup (ExecStartPre),
             such as the database copies in dumps/, which apply installs in
             /usr/local/lib/restic-backup/dumps; a failed one stops the
             backup. Their output directories are among the sources.
  environment_file  Linux: a file of NAME=value lines for those commands,
             such as a token; root only, made by hand, never in the
             settings
and, at the top of defaults.yaml (or under linux:, for Linux only),
  ssh_hosts  ssh host names for sftp: repositories, with their ssh_config
             settings, such as {restic-fasrc: {HostName: ..., User: ...}}.
             The backups reach them with a key of their own: root's on
             Linux (apply_backup_linux.py), the scheduled tasks' on Windows
             (apply_backup.py). An sftp: repository is written
             sftp:<ssh host>:/<path>.

On Windows, an sftp: repository becomes rclone:<ssh host>:/<path>: restic
hangs when it runs Windows' OpenSSH for sftp (restic 0.20, OpenSSH for
Windows 9.5), so rclone's own sftp client reaches the server instead. The
profile gets the restic option rclone.args (key options) with the rclone
configuration that apply_backup.py writes from ssh_hosts,
kWindowsRcloneConfig, with the tasks' own key; the user's rclone remotes
play no part. It also gets rclone.connections=1: rclone holds a single sftp
connection, and restic's concurrent uploads over it hang.

The repository password and the rclone remote come from the machine that
already runs backups (kSecretHost), over ssh; they are not in the settings.
They are left out when the target is that machine.

Prints one line: base64 of JSON for apply_backup.py, or with --print the
profiles as JSON.

Usage: render_backup.py <defaults.yaml> <host.yaml> <host> <runner-dir>
                        <dry: 0|1> <windows|linux> [--print]
"""

import base64
import json
import os
import re
import subprocess
import sys

try:
  import yaml
except ImportError:
  sys.exit('PyYAML is missing: sudo dnf install python3-pyyaml')

kSecretHost = 'gen0'
kPasswordFile = r'C:\ProgramData\restic-backup\repository.pw'
kSecretPasswordFile = kPasswordFile   # on kSecretHost, a Windows machine
# Outside /etc, which the system profiles back up: backup.py refuses a
# password file inside the sources.
kLinuxPasswordFile = '/var/lib/restic-backup/repository.pw'
kInventoryDir = '/var/lib/restic-backup/inventory'
kInventoryScript = 'machine-inventory.sh'   # next to this file
kRunnerFiles = {'windows': ('backup.py', 'Register-BackupTask.ps1'),
                'linux': ('backup.py',)}
kProfileKeys = {'snapshot', 'sources', 'repository', 'password_file',
                'restic', 'log_directory', 'host', 'tags', 'excludes',
                'retention', 'log_group', 'options'}
# Forward slashes: restic splits rclone.args at spaces and takes a
# backslash for an escape. Keep in step with apply_backup.py.
kWindowsRcloneConfig = 'C:/ProgramData/restic-backup/ssh/rclone.conf'


def SftpHost(repository):
  """The ssh host of an sftp:<host>:/<path> repository, else None."""
  match = re.fullmatch(r'sftp:([^:/@\s]+):(/\S*)', repository)
  if repository.startswith('sftp:') and not match:
    sys.exit(f'Write an sftp: repository as sftp:<ssh host>:/<path>, with '
             f'the user in ssh_hosts: {repository}')
  return match[1] if match else None


def RepositoryHost(repository):
  """The ssh host of a repository: sftp:<host>:/<path>, or on Windows the
  rclone:<host>:/<path> made of it."""
  match = re.fullmatch(r'(?:sftp|rclone):([^:/@\s]+):(/\S*)', repository)
  return match[1] if match else None


def SshHosts(defaults, system):
  """ssh_hosts of defaults.yaml: the top-level ones and, for Linux, those
  under linux:."""
  hosts = dict(defaults.get('ssh_hosts') or {})
  if system == 'linux':
    hosts.update((defaults.get('linux') or {}).get('ssh_hosts') or {})
  return hosts


def Substitute(value, host, name):
  if isinstance(value, str):
    return value.replace('{host}', host).replace('{name}', name)
  if isinstance(value, list):
    return [Substitute(item, host, name) for item in value]
  if isinstance(value, dict):
    return {key: Substitute(item, host, name) for key, item in value.items()}
  return value


def Load(path):
  with open(path) as f:
    data = yaml.safe_load(f) or {}
  if not isinstance(data, dict):
    sys.exit(f'{path}: expected a mapping.')
  return data


def Merge(settings, extra):
  for key, value in (extra or {}).items():
    if key == 'excludes':
      settings['excludes'] = settings.get('excludes', []) + value
    else:
      settings[key] = value


def Profiles(defaults_path, host_path, host, system):
  """Returns [(name, daily_at, extra, profile)] for the profiles of a host;
  extra holds inventory, before and environment_file. system is windows or
  linux."""
  defaults = Load(defaults_path)
  ssh_hosts = SshHosts(defaults, system)
  defaults.pop('ssh_hosts', None)
  per_name = defaults.pop('profiles', {}) or {}
  linux = defaults.pop('linux', {}) or {}
  linux.pop('ssh_hosts', None)
  if system == 'linux':
    per_name = linux.pop('profiles', {}) or {}
    Merge(defaults, linux)
  hosted = Load(host_path).get('profiles') or {}
  if not hosted:
    sys.exit(f'{host_path}: list the profiles under profiles:.')
  result = []
  for name, extra in hosted.items():
    if not re.fullmatch(r'[a-z][a-z0-9]*', name):
      sys.exit(f'{host_path}: use a lowercase word as profile name: {name}')
    settings = json.loads(json.dumps(defaults))
    Merge(settings, per_name.get(name))
    Merge(settings, extra)
    settings = Substitute(settings, host, name)
    settings.setdefault('host', host)
    daily_at = [str(t) for t in settings.pop('daily_at', ['01:00'])]
    inventory = settings.pop('inventory', False) is True
    extra = {'before': [str(c) for c in settings.pop('before', [])],
             'environment_file': settings.pop('environment_file', None)}
    if system != 'linux' and (extra['before'] or extra['environment_file']):
      sys.exit(f'{name}: before and environment_file are for Linux.')
    if inventory:
      if system != 'linux':
        sys.exit(f'{name}: inventory is for Linux.')
      settings['sources'] = list(settings.get('sources') or []) + [
          kInventoryDir]
    unknown = settings.keys() - kProfileKeys
    if unknown:
      sys.exit(f'{name}: unknown keys: {", ".join(sorted(unknown))}')
    if not settings.get('sources'):
      sys.exit(f'{host_path}: give the sources of {name}.')
    ssh_host = SftpHost(str(settings.get('repository', '')))
    if ssh_host is not None:
      if ssh_host not in ssh_hosts:
        sys.exit(f'{name}: no ssh host {ssh_host} in ssh_hosts of '
                 f'{defaults_path}.')
      if system == 'windows':
        settings['repository'] = 'rclone:' + settings['repository'][5:]
        # One connection between restic and rclone: rclone keeps a single
        # sftp connection (connections = 1 in its configuration), and with
        # restic's default of 5 concurrent uploads the first pack stalled
        # half written and the backup hung (micro0, micro2, 2026-12-17).
        settings['options'] = [o for o in settings.get('options') or []
                               if not o.startswith(('rclone.args=',
                                                    'rclone.connections='))] + [
            f'rclone.args=serve restic --stdio --config '
            f'{kWindowsRcloneConfig}', 'rclone.connections=1']
    if not all(re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', t) for t in daily_at):
      sys.exit(f'{name}: daily_at: use HH:MM.')
    result.append((name, daily_at, dict(extra, inventory=inventory),
                   settings))
  return result


def SshBytes(command):
  """Runs a command on kSecretHost and returns its output. The output is
  secret: it is captured, never printed."""
  run = subprocess.run(['ssh', '-T', '-o', 'ConnectTimeout=10', kSecretHost,
                        command], stdin=subprocess.DEVNULL,
                       capture_output=True)
  if run.returncode != 0:
    sys.exit(f'Could not run on {kSecretHost}: {command}')
  return run.stdout


def Ssh(command):
  return SshBytes(command).decode().replace('\r\n', '\n')


def RcloneSection(remote):
  path = Ssh('rclone config file').strip().splitlines()[-1].strip()
  config = Ssh(f'type "{path}"')
  match = re.search(rf'^\[{re.escape(remote)}\]\n(?:(?!\[).*\n?)*', config,
                    re.M)
  if not match:
    sys.exit(f'No rclone remote {remote} on {kSecretHost}.')
  return match[0].rstrip() + '\n'


def main():
  defaults, host_file, host, runner_dir, dry, system = sys.argv[1:7]
  if system not in kRunnerFiles:
    sys.exit(f'Unknown system: {system}')
  profiles = Profiles(defaults, host_file, host, system)
  if '--print' in sys.argv[7:]:
    print(json.dumps({f'{host}-{name}': dict(
        profile, daily_at=daily_at, **{k: v for k, v in extra.items() if v})
                      for name, daily_at, extra, profile in profiles},
                     indent=2))
    return
  data = {
      'host': host,
      'profiles': [{
          'profile_name': f'{host}-{name}',
          'task_name': f'Restic-{name.capitalize()}-{host.capitalize()}'
                       if system == 'windows' else f'restic-{name}',
          'daily_at': daily_at,
          'inventory': kInventoryDir if extra['inventory'] else None,
          'before': extra['before'],
          'environment_file': extra['environment_file'],
          'profile': profile,
      } for name, daily_at, extra, profile in profiles],
      'files': {},
      'password': None,
      'rclone_sections': {},
      # Only the hosts of this machine's repositories.
      'ssh_hosts': {name: options for name, options
                    in SshHosts(Load(defaults), system).items()
                    if any(RepositoryHost(p['repository']) == name
                           for _, _, _, p in profiles)},
      'dry': dry == '1',
  }
  for file in kRunnerFiles[system]:
    with open(os.path.join(runner_dir, file), 'rb') as f:
      data['files'][file] = base64.b64encode(f.read()).decode()
  if system == 'linux':
    here = os.path.dirname(os.path.abspath(__file__))
    # The dumps go only where a command of before runs them.
    commands = ' '.join(c for _, _, extra, _ in profiles
                        for c in extra['before'])
    for file in [kInventoryScript] + sorted(
        'dumps/' + n for n in os.listdir(os.path.join(here, 'dumps'))
        if n.endswith('.sh') and f'dumps/{n}' in commands):
      with open(os.path.join(here, file), 'rb') as f:
        data['files'][file] = base64.b64encode(f.read()).decode()
  remotes = {p['repository'].split(':')[1] for _, _, _, p in profiles
             if p['repository'].startswith('rclone:')} - set(data['ssh_hosts'])
  passwords = {p['password_file'] for _, _, _, p in profiles}
  if host != kSecretHost:
    wanted = kPasswordFile if system == 'windows' else kLinuxPasswordFile
    if passwords != {wanted}:
      sys.exit(f'password_file must be {wanted}, the file copied '
               f'from {kSecretHost}.')
    # The exact bytes, so that the copy matches the original file.
    data['password'] = base64.b64encode(
        SshBytes(f'type "{kSecretPasswordFile}"')).decode()
    for remote in sorted(remotes):
      data['rclone_sections'][remote] = RcloneSection(remote)
  else:
    data['rclone_sections'] = {remote: None for remote in remotes}
  print(base64.b64encode(json.dumps(data).encode()).decode())


main()
