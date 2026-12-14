#!/usr/bin/env python3
"""Makes the data for apply_backup.py from the YAML settings in
private/backup. Runs on this machine, for deploy-backup.sh.

<host>.yaml lists the host's profiles under profiles: <name>: with their
sources. The settings of a profile are merged from the top-level keys of
defaults.yaml, its profiles.<name> and the host file's profiles.<name>; a
later one overrides an earlier one, except that excludes add up. {host} and
{name} in a value are replaced. The profile <name> becomes
C:\\ProgramData\\restic-backup\\<host>-<name>.json, run by the task
Restic-<Name>-<Host>. A key outside the profile format of vss-restic-backup:
  daily_at  times of the scheduled task, as HH:MM

The repository password and the rclone remote come from the machine that
already runs backups (kSecretHost), over ssh; they are not in the settings.
They are left out when the target is that machine.

Prints one line: base64 of JSON for apply_backup.py, or with --print the
profiles as JSON.

Usage: render_backup.py <defaults.yaml> <host.yaml> <host> <runner-dir>
                        <dry: 0|1> [--print]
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
kRunnerFiles = ('backup.py', 'Register-BackupTask.ps1')
kProfileKeys = {'snapshot', 'sources', 'repository', 'password_file',
                'restic', 'log_directory', 'host', 'tags', 'excludes',
                'retention'}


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


def Profiles(defaults_path, host_path, host):
  """Returns [(name, daily_at, profile)] for the profiles of a host."""
  defaults = Load(defaults_path)
  per_name = defaults.pop('profiles', {}) or {}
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
    unknown = settings.keys() - kProfileKeys
    if unknown:
      sys.exit(f'{name}: unknown keys: {", ".join(sorted(unknown))}')
    if not settings.get('sources'):
      sys.exit(f'{host_path}: give the sources of {name}.')
    if not all(re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', t) for t in daily_at):
      sys.exit(f'{name}: daily_at: use HH:MM.')
    result.append((name, daily_at, settings))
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
  defaults, host_file, host, runner_dir, dry = sys.argv[1:6]
  profiles = Profiles(defaults, host_file, host)
  if '--print' in sys.argv[6:]:
    print(json.dumps({f'{host}-{name}': dict(profile, daily_at=daily_at)
                      for name, daily_at, profile in profiles}, indent=2))
    return
  data = {
      'host': host,
      'profiles': [{
          'profile_name': f'{host}-{name}',
          'task_name': f'Restic-{name.capitalize()}-{host.capitalize()}',
          'daily_at': daily_at,
          'profile': profile,
      } for name, daily_at, profile in profiles],
      'files': {},
      'password': None,
      'rclone_sections': {},
      'dry': dry == '1',
  }
  for file in kRunnerFiles:
    with open(os.path.join(runner_dir, file), 'rb') as f:
      data['files'][file] = base64.b64encode(f.read()).decode()
  remotes = {p['repository'].split(':')[1] for _, _, p in profiles
             if p['repository'].startswith('rclone:')}
  passwords = {p['password_file'] for _, _, p in profiles}
  if host != kSecretHost:
    if passwords != {kPasswordFile}:
      sys.exit(f'password_file must be {kPasswordFile}, the file copied '
               f'from {kSecretHost}.')
    # The exact bytes, so that the copy matches the original file.
    data['password'] = base64.b64encode(
        SshBytes(f'type "{kPasswordFile}"')).decode()
    for remote in sorted(remotes):
      data['rclone_sections'][remote] = RcloneSection(remote)
  else:
    data['rclone_sections'] = {remote: None for remote in remotes}
  print(base64.b64encode(json.dumps(data).encode()).decode())


main()
