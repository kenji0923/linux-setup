"""Sets up vss-restic-backup profiles and their systemd timers on a Linux
machine, run by root. deploy-backup.sh runs it with sudo and gives it the
path of a file with its data, which holds the repository password: the file
is readable only by the login user, and this deletes it at once.

1. restic and rclone: installed with dnf if missing (EPEL). backup.py needs
   Python 3.10 or newer: python3, or else the newest python3.1x.
2. /usr/local/lib/restic-backup/backup.py from the submodule, and
   machine-inventory.sh. A profile with inventory runs it before each
   backup (ExecStartPre), to write what the machine has installed and
   enabled into its directory, which is one of the sources; it runs once
   here too, so that the directory exists.
3. /etc/restic-backup: a profile <host>-<name>.json for each profile,
   readable by all (no secrets), and, readable by root only, the repository
   password file copied from the machine that already has it and
   rclone.conf with the remote of the repository. A different existing
   password file stops the run.
4. For sftp: repositories, root gets its own ssh key,
   /etc/restic-backup/ssh/id_ed25519, made here if missing, and the ssh
   host names of the settings (ssh_hosts) in
   /etc/ssh/ssh_config.d/50-restic-backup.conf. The public key must be in
   the authorized_keys of the account on the server; until it is, the
   repository check stops the run and shows the line to add.
   Each restic repository is created if it does not exist. An sftp:
   repository is created only if its directory on the server is missing or
   empty: a directory with files but no restic config (a copy not yet
   finished, say) stops the run instead. All repositories are checked
   before any profile is written, so a run that stops there leaves the
   backups as they were.
5. restic-<name>.service runs backup.py with the profile as root, and
   restic-<name>.timer starts it daily. A systemd user timer of the same
   name, from a setup by hand as a user, is stopped and disabled, since the
   root timer replaces it.

Usage: apply_backup_linux.py <data file>
"""

import base64
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys

kDir = '/etc/restic-backup'
kRunnerDir = '/usr/local/lib/restic-backup'
kRcloneConfig = os.path.join(kDir, 'rclone.conf')
kUnitDir = '/etc/systemd/system'
kSshDir = os.path.join(kDir, 'ssh')
kSshKey = os.path.join(kSshDir, 'id_ed25519')
kSshConfig = '/etc/ssh/ssh_config.d/50-restic-backup.conf'


def Report(what, result, dry):
  if dry and not result.startswith(('unchanged', 'exists', 'found')):
    result = f'would be {result}'
  print(f'{what}: {result}')


def Run(command, check=True, **kwargs):
  run = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, **kwargs)
  if check and run.returncode != 0:
    sys.exit(f'Failed: {" ".join(command)}\n'
             f'{run.stdout}{run.stderr}'.rstrip())
  return run


def WriteIfChanged(path, content, mode, dry, what=None):
  """Writes a file with a mode; returns True if it changed."""
  what = what or path
  old = None
  if os.path.exists(path):
    with open(path, 'rb') as f:
      old = f.read()
  if old == content:
    if not dry:
      os.chmod(path, mode)
    Report(what, 'unchanged', dry)
    return False
  if not dry:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(descriptor, 'wb') as f:
      f.write(content)
    os.chmod(path, mode)
  Report(what, 'updated' if old is not None else 'created', dry)
  return True


def InstallTools(tools, dry):
  missing = [tool for tool in tools if not shutil.which(tool)]
  if not missing:
    Report(', '.join(tools), 'found', dry)
    return
  if not dry:
    Run(['dnf', 'install', '-y', *missing])
  Report(', '.join(missing), 'installed with dnf', dry)


def Python():
  """A Python of version 3.10 or newer for backup.py."""
  candidates = ['/usr/bin/python3'] + sorted(
      glob.glob('/usr/bin/python3.1[0-9]'),
      key=lambda p: int(p.rsplit('.', 1)[1]), reverse=True)
  for python in candidates:
    if not os.access(python, os.X_OK):
      continue
    run = Run([python, '-c', 'import sys; print(sys.version_info >= (3, 10))'],
              check=False)
    if run.stdout.strip() == 'True':
      return python
  sys.exit('backup.py needs Python 3.10 or newer: dnf install python3.12')


def CopyPassword(data, path, dry):
  if data['password'] is None:
    if not os.path.exists(path):
      sys.exit(f'{path} is missing.')
    Report(path, 'exists', dry)
    return
  password = base64.b64decode(data['password'])
  if os.path.exists(path):
    with open(path, 'rb') as f:
      if f.read() != password:
        sys.exit(f'{path} exists and holds another password; not replaced.')
    if not dry:
      os.chmod(path, 0o600)
    Report(path, 'unchanged', dry)
    return
  if not dry:
    os.makedirs(os.path.dirname(path), mode=0o755, exist_ok=True)
  WriteIfChanged(path, password, 0o600, dry, f'{path} (root only)')
  # Deployments before 2026-12-16 kept it in /etc, inside the system
  # profile's sources; remove that copy once the new one holds the same.
  old = os.path.join(kDir, 'repository.pw')
  if old != path and os.path.exists(old) and not dry:
    with open(old, 'rb') as f:
      if f.read() == password:
        os.remove(old)
        Report(old, 'removed (moved to ' + path + ')', dry)


def AddRcloneRemote(remote, section, dry):
  """Adds an rclone remote to kRcloneConfig if it has none of that name."""
  text = ''
  if os.path.exists(kRcloneConfig):
    with open(kRcloneConfig, encoding='utf-8') as f:
      text = f.read()
  if re.search(rf'^\[{re.escape(remote)}\]\s*$', text, re.M):
    Report(f'rclone remote {remote} in {kRcloneConfig}', 'unchanged', dry)
    return
  if section is None:
    sys.exit(f'No rclone remote {remote} in {kRcloneConfig} to copy.')
  if text and not text.endswith('\n'):
    text += '\n'
  WriteIfChanged(kRcloneConfig,
                 (text + ('\n' if text else '') + section).encode(), 0o600,
                 dry, f'rclone remote {remote} in {kRcloneConfig}')


def SshSetup(hosts, host, dry):
  """Root's ssh key and the ssh host names for sftp: repositories."""
  exists = os.path.exists(kSshKey)
  if not dry:
    os.makedirs(kSshDir, mode=0o755, exist_ok=True)
    os.chmod(kSshDir, 0o755)
    if not exists:
      Run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '',
           '-C', f'restic-backup@{host}', '-f', kSshKey])
    os.chmod(kSshKey, 0o600)
    os.chmod(kSshKey + '.pub', 0o644)
  Report(f'{kSshKey} (root only; .pub readable)',
         'exists' if exists else 'created', dry)
  lines = ['# Made by linux-setup backup/deploy-backup.sh: the ssh hosts of',
           "# root's restic sftp: repositories, with root's own key.", '']
  for name, options in sorted(hosts.items()):
    lines.append(f'Host {name}')
    for key, value in options.items():
      lines.append(f'  {key} {value}')
    lines += [f'  IdentityFile {kSshKey}', '  IdentitiesOnly yes',
              f'  UserKnownHostsFile {kSshDir}/known_hosts',
              '  StrictHostKeyChecking accept-new', '  BatchMode yes',
              '  ConnectTimeout 10', '  ServerAliveInterval 60', '']
  WriteIfChanged(kSshConfig, '\n'.join(lines).encode(), 0o644, dry)


def KeyLine():
  if not os.path.exists(kSshKey + '.pub'):
    return '(the key is made in the real run)'
  with open(kSshKey + '.pub') as f:
    return 'restrict ' + f.read().strip()


def SftpDirectoryEmpty(repository):
  """True if the directory of an sftp:<host>:/<path> repository is missing
  or empty on the server; it only reads."""
  match = re.fullmatch(r'sftp:([^:/@\s]+):(/\S*)', repository)
  if not match:
    sys.exit(f'Write an sftp: repository as sftp:<ssh host>:/<path>: '
             f'{repository}')
  host, path = match[1], match[2]
  run = Run(['ssh', '-o', 'ConnectTimeout=10', host,
             # 0: missing or empty; 1: has files; 2: cannot be read.
             f'p={shlex.quote(path)}; test -e "$p" || exit 0; '
             f'out=$(ls -A "$p") || exit 2; test -z "$out"'],
            check=False)
  if run.returncode not in (0, 1):
    sys.exit(f'Could not look into {path} on {host}:\n{run.stderr.strip()}')
  return run.returncode == 0


def InitRepository(profile, dry):
  repository = profile['repository']
  restic = shutil.which(profile['restic']) or profile['restic']
  needs_rclone = repository.startswith('rclone:')
  if dry and not (os.path.exists(restic) and
                  os.path.exists(profile['password_file']) and
                  (os.path.exists(kRcloneConfig) or not needs_rclone) and
                  (os.path.exists(kSshKey) or
                   not repository.startswith('sftp:'))):
    Report(f'repository {repository}', 'checked in the real run', dry)
    return
  base = [restic, '-r', repository, '--password-file',
          profile['password_file']]
  env = dict(os.environ, RCLONE_CONFIG=kRcloneConfig)
  check = Run(base + ['cat', 'config'], check=False, env=env)
  if check.returncode == 0:
    Report(f'repository {repository}', 'exists', dry)
    return
  if 'does not exist' not in check.stderr:
    hint = ''
    if repository.startswith('sftp:'):
      server = repository.split(':')[1]
      hint = (f'\nIf root cannot log in to {server}: add this line to '
              f'~/.ssh/authorized_keys of that account on the server, then '
              f'run again:\n{KeyLine()}')
    sys.exit(f'Could not open {repository}:\n{check.stderr.strip()}{hint}')
  if repository.startswith('sftp:') and not SftpDirectoryEmpty(repository):
    sys.exit(f'{repository} has files but no restic config (a copy not '
             f'finished?); not initialised. Run again when it is complete.')
  if not dry:
    Run(base + ['init'], env=env)
  Report(f'repository {repository}', 'created', dry)


def Units(item, python, profile_path):
  name = item['task_name']
  # "-": a failed inventory does not stop the backup; a failed command of
  # before does, so that an old copy of a database is not taken for new.
  inventory = (f'ExecStartPre=-/bin/bash {kRunnerDir}/machine-inventory.sh '
               f'{item["inventory"]}\n' if item.get('inventory') else '')
  if item.get('environment_file'):
    inventory = f'EnvironmentFile=-{item["environment_file"]}\n' + inventory
  inventory += ''.join(f'ExecStartPre={command}\n'
                       for command in item.get('before') or [])
  service = f'''[Unit]
Description=restic backup {item["profile_name"]}
Documentation=https://github.com/kenji0923/vss-restic-backup
Wants=network-online.target
After=network-online.target

[Service]
# Made by linux-setup backup/deploy-backup.sh.
Type=oneshot
Environment=RCLONE_CONFIG={kRcloneConfig}
# systemd before 255 sets no HOME for system services; restic needs it for
# its cache (/root/.cache/restic) and stops without it.
Environment=HOME=/root
{inventory}ExecStart={python} {kRunnerDir}/backup.py --config {profile_path}
Nice=10
IOSchedulingClass=idle
'''
  calendars = ''.join(f'OnCalendar=*-*-* {t}\n' for t in item['daily_at'])
  timer = f'''[Unit]
Description=Daily restic backup {item["profile_name"]}

[Timer]
{calendars}Persistent=true

[Install]
WantedBy=timers.target
'''
  return {f'{name}.service': service, f'{name}.timer': timer}


def ReplaceUserTimer(name, dry):
  """Stops and disables a user timer of the same name, set up by hand."""
  for unit in sorted(glob.glob(
      f'/home/*/.config/systemd/user/{name}.timer')):
    user = unit.split('/')[2]
    target = ['systemctl', '--user', '-M', f'{user}@']
    enabled = Run(target + ['is-enabled', f'{name}.timer'],
                  check=False).stdout.strip()
    if enabled != 'enabled':
      Report(f'user timer {name}.timer of {user}', f'unchanged ({enabled})',
             dry)
      continue
    if not dry:
      Run(target + ['disable', '--now', f'{name}.timer'])
    Report(f'user timer {name}.timer of {user}',
           'disabled, replaced by the root timer', dry)


def main():
  path = sys.argv[1]
  with open(path) as f:
    data = json.loads(base64.b64decode(f.readline()))
  os.remove(path)
  dry = data['dry']
  if os.geteuid() != 0:
    sys.exit('Run as root.')
  profiles = data['profiles']
  inventories = {item['inventory'] for item in profiles
                 if item.get('inventory')}
  # The sources of a profile with before are made by its commands.
  made = {s for item in profiles if item.get('before')
          for s in item['profile']['sources']}
  missing = [s for item in profiles for s in item['profile']['sources']
             if not os.path.isdir(s) and s not in inventories | made]
  if missing:
    sys.exit(f'Source directories missing: {", ".join(missing)}')
  repositories = [item['profile']['repository'] for item in profiles]
  InstallTools(['restic'] + (['rclone'] if any(
      r.startswith('rclone:') for r in repositories) else []), dry)
  python = Python()
  Report(f'Python for backup.py', f'found {python}', dry)
  for directory, mode in ((kRunnerDir, 0o755), (kDir, 0o755)):
    exists = os.path.isdir(directory)
    if not dry:
      os.makedirs(directory, mode=mode, exist_ok=True)
      os.chmod(directory, mode)
    Report(directory, 'exists' if exists else 'created', dry)
  for name, content in data['files'].items():
    if not dry:
      os.makedirs(os.path.dirname(os.path.join(kRunnerDir, name)),
                  mode=0o755, exist_ok=True)
    WriteIfChanged(os.path.join(kRunnerDir, name), base64.b64decode(content),
                   0o644, dry)
  for directory in sorted(made - inventories):
    if not os.path.isdir(directory):
      if not dry:
        os.makedirs(directory, mode=0o700)
      Report(f'{directory} (filled before each backup)', 'created', dry)
  for item in profiles:
    path = item.get('environment_file')
    if path and not os.path.exists(path):
      print(f'{path}: missing; make it by hand, root only (mode 600), '
            f'before the first backup of {item["profile_name"]}')
  for directory in sorted(inventories):
    if not dry:
      Run(['/bin/bash', os.path.join(kRunnerDir, 'machine-inventory.sh'),
           directory])
    Report(f'{directory} (what is installed and enabled)', 'written', dry)
  for password_file in sorted({i['profile']['password_file']
                               for i in profiles}):
    CopyPassword(data, password_file, dry)
  for remote, section in sorted(data['rclone_sections'].items()):
    AddRcloneRemote(remote, section, dry)
  if any(r.startswith('sftp:') for r in repositories):
    SshSetup(data.get('ssh_hosts') or {}, data['host'], dry)
    print(f'Key for the server (authorized_keys): {KeyLine()}')
  changed_units = False
  timers = []
  # Every repository first: if one cannot be opened (a key not yet in
  # authorized_keys), the profiles and timers stay as they were.
  for item in profiles:
    InitRepository(item['profile'], dry)
  for item in profiles:
    profile = item['profile']
    print(f'-- {item["profile_name"]}')
    profile_path = os.path.join(kDir, item['profile_name'] + '.json')
    WriteIfChanged(profile_path,
                   (json.dumps(profile, indent=2) + '\n').encode(), 0o644,
                   dry)
    for unit, text in Units(item, python, profile_path).items():
      changed_units |= WriteIfChanged(os.path.join(kUnitDir, unit),
                                      text.encode(), 0o644, dry)
    ReplaceUserTimer(item['task_name'], dry)
    timers.append(f'{item["task_name"]}.timer')
  if not dry:
    if changed_units:
      Run(['systemctl', 'daemon-reload'])
    Run(['systemctl', 'enable', '--now', *timers])
  for item, timer in zip(profiles, timers):
    Report(f'{timer} at {", ".join(item["daily_at"])}', 'enabled', dry)


main()
