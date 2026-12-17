"""Sets up vss-restic-backup profiles and their scheduled tasks on a Windows
machine. Runs as the ssh login user, who must be an administrator (an
OpenSSH session of an administrator is elevated); deploy-backup.sh sends it
with its data on stdin (see RunPythonWithData in lib/run-payload.sh).

1. restic, and rclone for rclone: repositories: installed with scoop if
   missing.
2. C:\\ProgramData\\restic-backup: created, readable only by SYSTEM,
   Administrators and this user. Gets backup.py and Register-BackupTask.ps1
   from the submodule, a profile <host>-<name>.json for each profile and, if
   missing, the
   repository password file copied from the machine that already has it. A
   different existing password file stops the run.
3. rclone: the remote of an rclone: repository is added to this user's
   rclone.conf if it has no remote of that name.
4. Repositories on an ssh server (sftp: in the settings, which
   render_backup.py turns into rclone:<ssh host>:/<path>, as restic hangs
   when it runs Windows' OpenSSH itself): the backup tasks get an ssh key of
   their own, C:\\ProgramData\\restic-backup\\ssh\\id_ed25519 (comment
   restic-backup@<host>), made here if missing; next to it an ssh
   configuration and an rclone configuration (rclone.conf, a remote of type
   sftp for each ssh host of the settings, ssh_hosts) with that key and its
   own known_hosts, so the user's ssh settings, keys and rclone remotes play
   no part. The profile runs restic with that rclone configuration (option
   rclone.args, set by render_backup.py). Windows' OpenSSH logs in once to
   record the server's host key and to see that the key works. The public
   key must be in the authorized_keys of the account on the server; until
   it is, the run stops there and shows the line to add.
5. Each restic repository is created if it does not exist. A repository on
   an ssh server is created only if its directory there is missing or
   empty: a directory with files but no restic config (a copy not yet
   finished, say) stops the run instead. All repositories are checked
   before any profile is written, so a run that stops there leaves the
   backups as they were.
6. The task Restic-<Name>-<Host> runs backup.py with its profile daily. It
   uses S4U logon: it runs while the user is logged off and stores no
   password, which an ssh session could not type in. S4U has no network
   credentials, which restic, rclone and ssh with a key do not need.
"""

import base64
import ctypes
import json
import os
import re
import shlex
import shutil
import subprocess
import sys

kDir = r'C:\ProgramData\restic-backup'
kSshDir = os.path.join(kDir, 'ssh')
kSshKey = os.path.join(kSshDir, 'id_ed25519')
kSsh = r'C:\Windows\System32\OpenSSH\ssh.exe'
kSshKeygen = r'C:\Windows\System32\OpenSSH\ssh-keygen.exe'


def Slashes(path):
  """A Windows path with forward slashes, as the ssh configuration and
  rclone take it."""
  return path.replace('\\', '/')


kSshConfig = os.path.join(kSshDir, 'config')
kRcloneConfig = os.path.join(kSshDir, 'rclone.conf')   # kWindowsRcloneConfig
gSshHosts = {}   # ssh_hosts of the data, set by main()


def Report(what, result, dry):
  if dry and not result.startswith(('unchanged', 'exists', 'found')):
    result = f'would be {result}'
  print(f'{what}: {result}')


def Run(command, check=True, **kwargs):
  run = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, **kwargs)
  if check and run.returncode != 0:
    sys.exit(f'Failed: {command[0]} ... {command[-1]}\n'
             f'{run.stdout}{run.stderr}'.rstrip())
  return run


def PowerShell(script, check=True):
  encoded = base64.b64encode(script.encode('utf-16-le')).decode()
  return Run(['powershell', '-NoProfile', '-NonInteractive',
              '-EncodedCommand', encoded], check=check)


def Quote(value):
  """Quotes a string for PowerShell."""
  return "'" + str(value).replace("'", "''") + "'"


def WriteIfChanged(path, content, what, dry):
  old = None
  if os.path.exists(path):
    with open(path, 'rb') as f:
      old = f.read()
  if old == content:
    Report(what, 'unchanged', dry)
    return
  if not dry:
    with open(path, 'wb') as f:
      f.write(content)
  Report(what, 'updated' if old is not None else 'created', dry)


def InstallTools(tools, dry):
  missing = [tool for tool in tools if not shutil.which(tool)]
  if not missing:
    Report(', '.join(tools), 'found', dry)
    return
  if not dry:
    PowerShell('scoop install ' + ' '.join(missing))
  Report(', '.join(missing), 'installed with scoop', dry)


def UserSid():
  # whoami /user /fo csv /nh prints "machine\user","S-1-5-..."
  return Run(['whoami', '/user', '/fo', 'csv', '/nh']).stdout.strip() \
      .split(',')[-1].strip('"')


def UserName():
  # USERDOMAIN can be WORKGROUP in an ssh session; the account is local.
  return f'{os.environ["COMPUTERNAME"]}\\{os.environ["USERNAME"]}'


def Restrict(path, *options):
  """Lets only SYSTEM, Administrators and this user reach a file or
  directory, and what a directory holds."""
  Run(['icacls', path, '/inheritance:r',
       '/grant:r', '*S-1-5-18:(OI)(CI)F',       # SYSTEM
       '/grant:r', '*S-1-5-32-544:(OI)(CI)F',   # Administrators
       '/grant:r', f'*{UserSid()}:(OI)(CI)F', *options])


def PrepareDirectory(dry):
  exists = os.path.isdir(kDir)
  if not dry:
    os.makedirs(os.path.join(kDir, 'logs'), exist_ok=True)
    Restrict(kDir)
  Report(kDir, ('exists' if exists else 'created') +
         ', for SYSTEM, Administrators and this user only', dry)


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
    Report(path, 'unchanged', dry)
    return
  if not dry:
    with open(path, 'wb') as f:
      f.write(password)
  Report(path, 'copied', dry)


def AddRcloneRemote(remote, section, dry):
  """Adds an rclone remote to this user's rclone.conf if it has none of that
  name. section is None on the machine the remote was copied from."""
  if section is None:
    Report(f'rclone remote {remote}', 'unchanged', dry)
    return
  rclone = shutil.which('rclone')
  if rclone:
    path = Run([rclone, 'config', 'file']).stdout.strip().splitlines()[-1]
  else:  # installed by this run only in a real run
    path = os.path.join(os.environ['APPDATA'], 'rclone', 'rclone.conf')
  path = path.strip()
  text = ''
  if os.path.exists(path):
    with open(path, encoding='utf-8') as f:
      text = f.read()
  if re.search(rf'^\[{re.escape(remote)}\]\s*$', text, re.M):
    Report(f'rclone remote {remote} in {path}', 'unchanged', dry)
    return
  if not dry:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if text and not text.endswith('\n'):
      text += '\n'
    with open(path, 'w', encoding='utf-8') as f:
      f.write(text + ('\n' if text else '') + section)
  Report(f'rclone remote {remote} in {path}', 'added', dry)


def SshSetup(hosts, host, dry):
  """The backup tasks' ssh key, ssh and rclone configuration for the
  repositories on ssh servers,
  readable only by SYSTEM, Administrators and this user, as Windows'
  OpenSSH demands of a key and a configuration file."""
  for tool in (kSsh, kSshKeygen):
    if not os.path.exists(tool):
      sys.exit(f'{tool} is missing: add the Windows feature OpenSSH Client.')
  exists = os.path.exists(kSshKey)
  if not dry:
    os.makedirs(kSshDir, exist_ok=True)
    if not exists:
      # An empty argument becomes "" on the command line: no passphrase.
      Run([kSshKeygen, '-q', '-t', 'ed25519', '-N', '',
           '-C', f'restic-backup@{host}', '-f', kSshKey])
    # The files take the directory's permissions by inheritance (icacls /T
    # with the directory's (OI)(CI) grants would leave a file with none),
    # also a config written below.
    Restrict(kSshDir)
    for name in os.listdir(kSshDir):
      Run(['icacls', os.path.join(kSshDir, name), '/reset'])
  Report(f'{kSshKey} (SYSTEM, Administrators and this user only)',
         'exists' if exists else 'created', dry)
  print(f'Key for the server (authorized_keys): {KeyLine()}')
  lines = ['# Made by linux-setup backup/deploy-backup.sh: the ssh hosts of',
           "# the restic sftp: repositories, with the backup tasks' own key.",
           '# deploy-backup.sh logs in with -F and this file to record the',
           '# host key; restic reaches the server with rclone.conf here.', '']
  for name, options in sorted(hosts.items()):
    lines.append(f'Host {name}')
    for key, value in options.items():
      lines.append(f'  {key} {value}')
    lines += [f'  IdentityFile {Slashes(kSshKey)}', '  IdentitiesOnly yes',
              f'  UserKnownHostsFile {Slashes(kSshDir)}/known_hosts',
              '  StrictHostKeyChecking accept-new', '  BatchMode yes',
              '  ConnectTimeout 10', '  ServerAliveInterval 60', '']
  WriteIfChanged(kSshConfig, '\n'.join(lines).encode(), kSshConfig, dry)
  rclone = ['# Made by linux-setup backup/deploy-backup.sh: rclone remotes for',
            "# the restic repositories on ssh servers, with the backup tasks'",
            '# own key. Only ed25519 host keys: those are what the ssh login',
            '# below records in known_hosts.', '']
  for name, options in sorted(hosts.items()):
    options = {k.lower(): v for k, v in options.items()}
    rclone += [f'[{name}]', 'type = sftp',
               f'host = {options.get("hostname", name)}']
    rclone += [f'{key} = {options[k]}' for k, key in
               (('user', 'user'), ('port', 'port')) if k in options]
    rclone += [f'key_file = {kSshKey}',
               f'known_hosts_file = {os.path.join(kSshDir, "known_hosts")}',
               'host_key_algorithms = ssh-ed25519',
               # No md5sum or sha1sum on the server for a restricted key.
               'disable_hashcheck = true',
               # One connection, so one login node of a round-robin name: a
               # directory made on one is not at once seen on another.
               'connections = 1', '']
  WriteIfChanged(kRcloneConfig, '\n'.join(rclone).encode(), kRcloneConfig,
                 dry)
  if dry:
    return
  for name in sorted(hosts):
    # Records the host key (accept-new) and shows that the key logs in.
    try:
      run = Run([kSsh, '-n', '-F', kSshConfig, name, 'exit'], check=False,
                timeout=120)
    except subprocess.TimeoutExpired:
      # Seen when the key is not yet in authorized_keys: ssh then hangs
      # in an ssh session without a console instead of failing.
      sys.exit(f'The ssh login to {name} did not finish in 2 minutes. If '
               f'the key is not yet on the server, add this line to '
               f'~/.ssh/authorized_keys of that account, then run again:\n'
               f'{KeyLine()}')
    if run.returncode != 0:
      sys.exit(f'The backup tasks cannot log in to {name}:\n'
               f'{run.stderr.strip()}\nAdd this line to ~/.ssh/authorized_keys '
               f'of that account on the server, then run again:\n{KeyLine()}')
    Report(f'ssh login to {name} with the key', 'works', dry)


def KeyLine():
  if not os.path.exists(kSshKey + '.pub'):
    return '(the key is made in the real run)'
  with open(kSshKey + '.pub') as f:
    return 'restrict ' + f.read().strip()


def SftpParts(repository):
  """(ssh host, path) of a repository on an ssh server,
  rclone:<host>:/<path> with <host> in ssh_hosts, else None."""
  match = re.fullmatch(r'(?:sftp|rclone):([^:/@\s]+):(/\S*)', repository)
  if not match or match[1] not in gSshHosts:
    return None
  return match[1], match[2]


def SftpDirectoryEmpty(repository):
  """True if the directory of an sftp: repository is missing or empty on
  the server; it only reads."""
  host, path = SftpParts(repository)
  run = Run([kSsh, '-F', kSshConfig, '-o', 'ConnectTimeout=10', host,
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
  sftp = SftpParts(repository) is not None
  if dry and not os.path.exists(restic):
    Report(f'repository {repository}', 'checked after restic is installed',
           dry)
    return
  base = [restic, '-r', repository, '--password-file',
          profile['password_file']]
  for option in profile.get('options') or []:
    base += ['-o', option]
  if dry and not os.path.exists(profile['password_file']):
    Report(f'repository {repository}', 'checked after the password file '
           'is copied', dry)
    return
  if dry and sftp and not (os.path.exists(kSshKey) and
                           os.path.exists(kSshConfig)):
    Report(f'repository {repository}', 'checked in the real run, after the '
           'ssh key is made', dry)
    return
  check = Run(base + ['cat', 'config'], check=False)
  if check.returncode == 0:
    Report(f'repository {repository}', 'exists', dry)
    return
  if 'does not exist' not in check.stderr:
    hint = ''
    if sftp:
      server = SftpParts(repository)[0]
      hint = (f'\nIf the backup tasks cannot log in to {server}: add this '
              f'line to ~/.ssh/authorized_keys of that account on the '
              f'server, then run again:\n{KeyLine()}')
    sys.exit(f'Could not open {repository}:\n{check.stderr.strip()}{hint}')
  if sftp and not SftpDirectoryEmpty(repository):
    sys.exit(f'{repository} has files but no restic config (a copy not '
             f'finished?); not initialised. Run again when it is complete.')
  if not dry:
    Run(base + ['init'])
  Report(f'repository {repository}', 'created', dry)


def RegisterTask(item, profile_path, dry):
  python = sys.executable
  runner = os.path.join(kDir, 'backup.py')
  name = item['task_name']
  triggers = ', '.join(
      f"(New-ScheduledTaskTrigger -Daily -At {Quote(t)})"
      for t in item['daily_at'])
  exists = PowerShell(f'Get-ScheduledTask -TaskName {Quote(name)} '
                      '-ErrorAction SilentlyContinue', check=False).stdout
  if not dry:
    user = UserName()
    PowerShell(f'''$ErrorActionPreference = 'Stop'
$action = New-ScheduledTaskAction -Execute {Quote(python)} `
  -Argument {Quote(f'"{runner}" --config "{profile_path}"')} `
  -WorkingDirectory {Quote(kDir)}
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable
$principal = New-ScheduledTaskPrincipal -UserId {Quote(user)} -LogonType S4U -RunLevel Highest
Register-ScheduledTask -TaskName {Quote(name)} -TaskPath '\\' -Action $action `
  -Trigger @({triggers}) -Settings $settings -Principal $principal -Force `
  -Description 'Runs a restic backup using the specified backup profile. Made by linux-setup backup/deploy-backup.sh.' | Out-Null
''')
  Report(f'task {name} at {", ".join(item["daily_at"])} ({python})',
         'updated' if exists.strip() else 'registered', dry)


def main():
  data = json.loads(base64.b64decode(sys.stdin.readline()))
  dry = data['dry']
  if os.name != 'nt':
    sys.exit('This sets up Windows backups only.')
  if not ctypes.windll.shell32.IsUserAnAdmin():
    sys.exit('Run as an administrator.')
  if sys.version_info < (3, 10):
    sys.exit(f'backup.py needs Python 3.10 or newer: {sys.executable}')
  profiles = data['profiles']
  missing = [s for item in profiles for s in item['profile']['sources']
             if not os.path.isdir(s)]
  if missing:
    sys.exit(f'Source directories missing: {", ".join(missing)}')
  repositories = [item['profile']['repository'] for item in profiles]
  gSshHosts.update(data.get('ssh_hosts') or {})
  for repository in repositories:
    if repository.startswith('sftp:'):
      sys.exit(f'On Windows, render_backup.py makes an sftp: repository '
               f'rclone:<ssh host>:/<path>: {repository}')
  InstallTools(['restic'] + (['rclone'] if any(
      r.startswith('rclone:') for r in repositories) else []), dry)
  PrepareDirectory(dry)
  for name, content in data['files'].items():
    WriteIfChanged(os.path.join(kDir, name), base64.b64decode(content),
                   os.path.join(kDir, name), dry)
  for password_file in sorted({i['profile']['password_file']
                               for i in profiles}):
    CopyPassword(data, password_file, dry)
  for remote, section in sorted(data['rclone_sections'].items()):
    AddRcloneRemote(remote, section, dry)
  if any(SftpParts(r) for r in repositories):
    SshSetup(gSshHosts, data['host'], dry)
  # Every repository first: if one cannot be opened (a key not yet in
  # authorized_keys), the profiles and tasks stay as they were.
  for item in profiles:
    InitRepository(item['profile'], dry)
  for item in profiles:
    profile = item['profile']
    print(f'-- {item["profile_name"]}')
    profile_path = os.path.join(kDir, item['profile_name'] + '.json')
    WriteIfChanged(profile_path,
                   (json.dumps(profile, indent=2) + '\n').encode(),
                   profile_path, dry)
    RegisterTask(item, profile_path, dry)


main()
