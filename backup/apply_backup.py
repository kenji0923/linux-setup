"""Sets up vss-restic-backup profiles and their scheduled tasks on a Windows
machine. Runs as the ssh login user, who must be an administrator (an
OpenSSH session of an administrator is elevated); deploy-backup.sh sends it
with its data on stdin (see RunPythonWithData in lib/run-payload.sh).

1. restic and rclone: installed with scoop if missing.
2. C:\\ProgramData\\restic-backup: created, readable only by SYSTEM,
   Administrators and this user. Gets backup.py and Register-BackupTask.ps1
   from the submodule, a profile <host>-<name>.json for each profile and, if
   missing, the
   repository password file copied from the machine that already has it. A
   different existing password file stops the run.
3. rclone: the remote of the repository is added to this user's rclone.conf
   if it has no remote of that name.
4. Each restic repository is created if it does not exist.
5. The task Restic-<Name>-<Host> runs backup.py with its profile daily. It
   uses S4U logon: it runs while the user is logged off and stores no
   password, which an ssh session could not type in. S4U has no network
   credentials, which restic and rclone do not need for Google Drive.
"""

import base64
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys

kDir = r'C:\ProgramData\restic-backup'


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


def InstallTools(dry):
  missing = [tool for tool in ('restic', 'rclone') if not shutil.which(tool)]
  if not missing:
    Report('restic, rclone', 'found', dry)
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


def PrepareDirectory(dry):
  exists = os.path.isdir(kDir)
  if not dry:
    os.makedirs(os.path.join(kDir, 'logs'), exist_ok=True)
    Run(['icacls', kDir, '/inheritance:r',
         '/grant:r', '*S-1-5-18:(OI)(CI)F',       # SYSTEM
         '/grant:r', '*S-1-5-32-544:(OI)(CI)F',   # Administrators
         '/grant:r', f'*{UserSid()}:(OI)(CI)F'])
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


def InitRepository(profile, dry):
  repository = profile['repository']
  restic = shutil.which(profile['restic']) or profile['restic']
  if dry and not os.path.exists(restic):
    Report(f'repository {repository}', 'checked after restic is installed',
           dry)
    return
  base = [restic, '-r', repository, '--password-file',
          profile['password_file']]
  if dry and not os.path.exists(profile['password_file']):
    Report(f'repository {repository}', 'checked after the password file '
           'is copied', dry)
    return
  check = Run(base + ['cat', 'config'], check=False)
  if check.returncode == 0:
    Report(f'repository {repository}', 'exists', dry)
    return
  if 'does not exist' not in check.stderr:
    sys.exit(f'Could not open {repository}:\n{check.stderr.strip()}')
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
  InstallTools(dry)
  PrepareDirectory(dry)
  for name, content in data['files'].items():
    WriteIfChanged(os.path.join(kDir, name), base64.b64decode(content),
                   os.path.join(kDir, name), dry)
  for password_file in sorted({i['profile']['password_file']
                               for i in profiles}):
    CopyPassword(data, password_file, dry)
  for remote, section in sorted(data['rclone_sections'].items()):
    AddRcloneRemote(remote, section, dry)
  for item in profiles:
    profile = item['profile']
    print(f'-- {item["profile_name"]}')
    profile_path = os.path.join(kDir, item['profile_name'] + '.json')
    WriteIfChanged(profile_path,
                   (json.dumps(profile, indent=2) + '\n').encode(),
                   profile_path, dry)
    InitRepository(profile, dry)
    RegisterTask(item, profile_path, dry)


main()
