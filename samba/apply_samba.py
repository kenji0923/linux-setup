#!/usr/bin/env python3
"""Sets up Samba on this machine from a plan made by render_samba.py.

Installs Samba, creates the groups, writes /etc/samba/smb.conf after checking
it with testparm (keeping the old file as a backup), sets the SELinux
booleans and labels, opens 445/tcp with the firewalld service smb, asks for
the Samba password of each listed user who has none yet, and enables and
reloads smb.

Run as root, normally through enable-samba.sh.

Usage: apply_samba.py <plan as base64 JSON> <firewalld smb.xml as base64>
                      <dry run: 0|1>
"""

import base64
import datetime
import grp
import json
import os
import pwd
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile

kSmbConf = '/etc/samba/smb.conf'
# Relabelling these would break the system; use the samba_export_all_*
# booleans for them instead.
kNoLabel = ('/', '/home', '/root', '/usr', '/etc', '/var', '/boot', '/opt',
            '/tmp', '/srv')


class Runner:

  def __init__(self, dry):
    self.dry = dry

  def Run(self, command, **kwargs):
    print(f'  {"would run" if self.dry else "run"}: {shlex.join(command)}',
          flush=True)
    if not self.dry:
      subprocess.run(command, check=True, **kwargs)


def Output(command):
  return subprocess.run(command, capture_output=True, text=True).stdout


def Installed(package):
  return subprocess.run(['rpm', '-q', package],
                        capture_output=True).returncode == 0


def Packages(run):
  missing = [p for p in ('samba', 'samba-common-tools',
                         'policycoreutils-python-utils')
             if not Installed(p)]
  if missing:
    run.Run(['dnf', 'install', '-y', *missing])


def Groups(run, groups):
  for group, members in groups.items():
    try:
      current = set(grp.getgrnam(group).gr_mem)
    except KeyError:
      run.Run(['groupadd', group])
      current = set()
    for member in members:
      try:
        pwd.getpwnam(member)
      except KeyError:
        sys.exit(f'User {member} (group {group}) does not exist here;'
                 ' create it first, for example with users/port-users.sh.')
      if member not in current:
        run.Run(['gpasswd', '-a', member, group])


def Config(run, text):
  """Writes smb.conf if it changed; returns True if it did."""
  with tempfile.NamedTemporaryFile('w', suffix='.conf', delete=False) as f:
    f.write(text)
    candidate = f.name
  try:
    if shutil.which('testparm'):
      check = subprocess.run(['testparm', '-s', candidate],
                             capture_output=True, text=True)
      if check.returncode != 0:
        sys.exit(f'testparm rejected the generated smb.conf:\n'
                 f'{check.stderr.strip()}')
      warnings = [line for line in check.stderr.splitlines()
                  if 'WARNING' in line or 'Unknown parameter' in line]
      for line in warnings:
        print(f'  testparm: {line.strip()}', flush=True)
    current = open(kSmbConf).read() if os.path.exists(kSmbConf) else None
    if current == text:
      print(f'  {kSmbConf} is up to date.', flush=True)
      return False
    if run.dry:
      print(f'  would write {kSmbConf}'
            + (', keeping the old one as a backup' if current else ''),
            flush=True)
      return True
    if current is not None:
      backup = f'{kSmbConf}.bak-{datetime.datetime.now():%Y%m%d-%H%M%S}'
      shutil.copy2(kSmbConf, backup)
      print(f'  saved the old file as {backup}', flush=True)
    shutil.copyfile(candidate, kSmbConf)
    os.chmod(kSmbConf, 0o644)
    subprocess.run(['restorecon', kSmbConf], check=False)
    print(f'  wrote {kSmbConf}', flush=True)
    return True
  finally:
    os.remove(candidate)


def SeLinux(run, booleans, labels):
  if not shutil.which('getenforce') or \
      Output(['getenforce']).strip() == 'Disabled':
    print('  SELinux is disabled; nothing to do.', flush=True)
    return
  for name, value in booleans.items():
    state = Output(['getsebool', name]).split()
    wanted = 'on' if value else 'off'
    if state[-1:] != [wanted]:
      run.Run(['setsebool', '-P', name, wanted])
  for path in labels:
    path = os.path.realpath(path)
    if path in kNoLabel or path.rstrip('/') in kNoLabel:
      print(f'  not relabelling {path}; use samba_export_all_rw or'
            ' selinux_label: false', flush=True)
      continue
    if not os.path.isdir(path):
      print(f'  warning: share path {path} does not exist', flush=True)
      continue
    context = Output(['stat', '-c', '%C', path]).strip()
    if ':samba_share_t:' in context:
      continue
    run.Run(['semanage', 'fcontext', '-a', '-t', 'samba_share_t',
             f'{path}(/.*)?'])
    run.Run(['restorecon', '-R', path])


def Firewall(run, smb_xml):
  if subprocess.run(['systemctl', 'is-active', '--quiet', 'firewalld'],
                    capture_output=True).returncode != 0:
    print('  firewalld is not running; nothing to do.', flush=True)
    return
  zone = Output(['firewall-cmd', '--get-default-zone']).strip()
  for query in (['--query-service=smb'], ['--query-service=samba'],
                ['--query-port=445/tcp']):
    if subprocess.run(['firewall-cmd', '--permanent', f'--zone={zone}',
                       *query], capture_output=True).returncode == 0:
      print(f'  445/tcp is already open in zone {zone}.', flush=True)
      return
  path = '/etc/firewalld/services/smb.xml'
  if not os.path.exists(path):
    print(f'  {"would write" if run.dry else "write"} {path}', flush=True)
    if not run.dry:
      with open(path, 'wb') as f:
        f.write(smb_xml)
      run.Run(['firewall-cmd', '--reload'])
  run.Run(['firewall-cmd', '--permanent', f'--zone={zone}',
           '--add-service=smb'])
  run.Run(['firewall-cmd', '--reload'])


def RandomPassword(run, user, entry):
  """Give <user> a random Samba password, written to ~/samba-password.txt,
  which only the user can read. The password is not shown."""
  path = os.path.join(entry.pw_dir, 'samba-password.txt')
  if run.dry:
    print(f'  would give {user} a random Samba password in {path}',
          flush=True)
    return
  password = secrets.token_urlsafe(12)
  print(f'  run: smbpasswd -a -s {user} (random password)', flush=True)
  subprocess.run(['smbpasswd', '-a', '-s', user], check=True, text=True,
                 input=f'{password}\n{password}\n',
                 stdout=subprocess.DEVNULL)
  fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
  with os.fdopen(fd, 'w') as f:
    f.write(f'Your Samba password on {socket.gethostname()}: {password}\n'
            'Change it with smbpasswd (it asks for this one first), then\n'
            'delete this file.\n')
  os.chown(path, entry.pw_uid, entry.pw_gid)
  print(f'  wrote {path} (only {user} can read it)', flush=True)


def Users(run, users, random_users):
  existing = {line.split(':')[0]
              for line in Output(['pdbedit', '-L']).splitlines()
              if ':' in line} if shutil.which('pdbedit') else set()
  for user in users + [u for u in random_users if u not in users]:
    if user in existing:
      print(f'  {user} has a Samba password already.', flush=True)
      continue
    try:
      entry = pwd.getpwnam(user)
    except KeyError:
      sys.exit(f'User {user} does not exist here; create it first.')
    if user in random_users and user not in users:
      RandomPassword(run, user, entry)
      continue
    if run.dry:
      print(f'  would ask for the Samba password of {user}', flush=True)
      continue
    print(f'  Samba password for {user}:', flush=True)
    run.Run(['smbpasswd', '-a', user])


def Service(run, changed):
  if subprocess.run(['systemctl', 'is-enabled', '--quiet', 'smb']
                    ).returncode != 0 or subprocess.run(
                        ['systemctl', 'is-active', '--quiet', 'smb']
                    ).returncode != 0:
    run.Run(['systemctl', 'enable', '--now', 'smb'])
  elif changed:
    run.Run(['systemctl', 'reload', 'smb'])
  else:
    print('  smb is enabled and running.', flush=True)


def main():
  plan = json.loads(base64.b64decode(sys.argv[1]))
  smb_xml = base64.b64decode(sys.argv[2])
  run = Runner(sys.argv[3] == '1')
  if os.geteuid() != 0:
    sys.exit('Run as root.')
  hostname = socket.gethostname().split('.')[0]
  if hostname != plan['hostname']:
    sys.exit(f'This is {hostname}, but the YAML is for {plan["hostname"]}.')

  print('== Packages', flush=True)
  Packages(run)
  print('== Groups', flush=True)
  Groups(run, plan['groups'])
  print('== smb.conf', flush=True)
  changed = Config(run, plan['smb_conf'])
  print('== SELinux', flush=True)
  SeLinux(run, plan['booleans'], plan['labels'])
  print('== Firewall', flush=True)
  Firewall(run, smb_xml)
  print('== Samba users', flush=True)
  Users(run, plan['users'], plan.get('random_users', []))
  print('== Service', flush=True)
  Service(run, changed)
  print('\nDry run: nothing changed.' if run.dry else '\nDone.')


if __name__ == '__main__':
  main()
