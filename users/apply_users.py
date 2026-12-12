#!/usr/bin/env python3
"""Creates the selected users on this machine from a fetch_users.py archive.

Each user gets the same UID and GID as on the source, its groups (missing
groups are created, with the source GID where it is free), the password hash
of the source and its ~/.ssh. A user whose name or UID clashes with a
different account here is skipped. A user that already exists with the same
UID is not recreated: it only gets missing groups and the ~/.ssh files it
does not have yet, and keys missing from its authorized_keys are appended;
nothing here is overwritten.

The archive is deleted afterwards. Run as root, normally through
port-users.sh.

Usage: apply_users.py <archive> <selection as base64 JSON> <dry run: 0|1>
"""

import base64
import grp
import json
import os
import pwd
import shlex
import shutil
import subprocess
import sys
import tarfile


def Lookup(function, key):
  try:
    return function(key)
  except KeyError:
    return None


class Plan:
  """Runs commands, or only prints them in a dry run."""

  def __init__(self, dry):
    self.dry = dry

  def Run(self, command, stdin=None):
    print(f'    {"would run" if self.dry else "run"}: {shlex.join(command)}',
          flush=True)
    if not self.dry:
      subprocess.run(command, input=stdin, text=True, check=True)


def EnsureGroup(plan, name, gid, notes):
  """Creates group name, with gid if it is free. False on a clash."""
  group = Lookup(grp.getgrnam, name)
  if group:
    return True
  if gid is not None and Lookup(grp.getgrgid, gid) is None:
    plan.Run(['groupadd', '-g', str(gid), name])
  else:
    plan.Run(['groupadd', name])
    notes.append(f'group {name} created with a new GID'
                 f' (GID {gid} is taken here)')
  return True


def MergeKeys(plan, source, path):
  """Appends the keys of source that path lacks; returns how many."""
  with open(path) as f:
    present = {line.strip() for line in f}
  new = [line.strip() for line in source.read().decode().splitlines()
         if line.strip() and not line.startswith('#')
         and line.strip() not in present]
  if new and not plan.dry:
    with open(path, 'a') as f:
      f.write(''.join(f'{line}\n' for line in new))
  return len(new)


def CopySsh(plan, tar, name, home, uid, gid, notes):
  """Copies ssh/<name>/ from the archive to home/.ssh, never overwriting."""
  prefix = f'ssh/{name}/'
  members = [m for m in tar.getmembers() if m.name.startswith(prefix)]
  target = os.path.join(home, '.ssh')
  copied, skipped = 0, []
  if not plan.dry and not os.path.isdir(target):
    os.makedirs(target, mode=0o700)
    os.chown(target, uid, gid)
  for member in members:
    relative = os.path.normpath(member.name[len(prefix):])
    if relative.startswith('..') or os.path.isabs(relative):
      continue
    path = os.path.join(target, relative)
    if os.path.lexists(path):
      if relative in ('authorized_keys', 'authorized_keys2') and \
          member.isfile() and os.path.isfile(path) and \
          not os.path.islink(path):
        added = MergeKeys(plan, tar.extractfile(member), path)
        print(f'    ~/.ssh/{relative}: {"would add" if plan.dry else "added"}'
              f' {added} keys to the ones here', flush=True)
      elif not member.isdir():
        skipped.append(relative)
      continue
    copied += not member.isdir()
    if plan.dry:
      continue
    if member.isdir():
      os.makedirs(path, mode=member.mode & 0o777)
    elif member.issym():
      os.symlink(member.linkname, path)
    elif member.isfile():
      os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
      fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                   member.mode & 0o777)
      with os.fdopen(fd, 'wb') as f:
        shutil.copyfileobj(tar.extractfile(member), f)
      os.chmod(path, member.mode & 0o777)
    else:
      continue
    os.lchown(path, uid, gid)
  print(f'    ~/.ssh: {"would copy" if plan.dry else "copied"} {copied}'
        f' files', flush=True)
  if skipped:
    notes.append(f'~/.ssh files already here, kept: {", ".join(skipped)}')
  if not plan.dry and shutil.which('restorecon'):
    # SELinux: sshd reads authorized_keys only with the ssh_home_t label.
    subprocess.run(['restorecon', '-R', target], check=False)


def PortUser(plan, tar, meta, user):
  name, uid, gid = user['name'], user['uid'], user['gid']
  notes = []
  print(f'  {name} (uid {uid}):', flush=True)
  source = meta['users'].get(name)
  if source is None:
    return 'not in the archive from the source'
  if source['uid'] != uid:
    return f'UID is {source["uid"]} on the source but {uid} in the YAML'

  existing = Lookup(pwd.getpwnam, name)
  if existing and existing.pw_uid != uid:
    return f'{name} exists here with UID {existing.pw_uid}'
  holder = Lookup(pwd.getpwuid, uid)
  if not existing and holder:
    return f'UID {uid} belongs to {holder.pw_name} here'

  primary = Lookup(grp.getgrnam, user['group'])
  if primary and primary.gr_gid != gid:
    return f'group {user["group"]} has GID {primary.gr_gid} here, not {gid}'
  gid_holder = Lookup(grp.getgrgid, gid)
  if not primary and gid_holder:
    return f'GID {gid} belongs to group {gid_holder.gr_name} here'

  if not os.path.exists(user['shell']):
    notes.append(f'shell {user["shell"]} is not installed here')

  if not primary:
    plan.Run(['groupadd', '-g', str(gid), user['group']])
  for group in user['groups']:
    EnsureGroup(plan, group, meta['groups'].get(group), notes)

  home = user['home']
  if existing:
    home = existing.pw_dir
    current = {g.gr_name for g in grp.getgrall() if name in g.gr_mem}
    missing = [g for g in user['groups'] if g not in current]
    if missing:
      plan.Run(['usermod', '-aG', ','.join(missing), name])
    notes.append('already exists: account and password left as they are')
  else:
    command = ['useradd', '-u', str(uid), '-g', str(gid),
               '-c', user['comment'], '-d', home, '-s', user['shell']]
    if user['groups']:
      command += ['-G', ','.join(user['groups'])]
    if os.path.exists(home):
      notes.append(f'{home} already exists; its files are kept')
    command += ['-m', name]
    plan.Run(command)
    password = source['password']
    if not password:
      notes.append('the source has an empty password; left locked here')
    else:
      # chpasswd reads the hash from stdin, so it never shows in ps.
      plan.Run(['chpasswd', '-e'], stdin=f'{name}:{password}\n')

  if user['ssh'] and source['ssh_files']:
    CopySsh(plan, tar, name, home, uid, gid, notes)
  for note in notes:
    print(f'    note: {note}', flush=True)
  return None


def main():
  archive_path, selection, dry = sys.argv[1], sys.argv[2], sys.argv[3] == '1'
  try:
    if os.geteuid() != 0:
      sys.exit('Run as root.')
    users = json.loads(base64.b64decode(selection))
    plan = Plan(dry)
    failed = []
    with tarfile.open(archive_path) as tar:
      meta = json.load(tar.extractfile('meta.json'))
      for user in users:
        try:
          problem = PortUser(plan, tar, meta, user)
        except subprocess.CalledProcessError as error:
          problem = f'{error.cmd[0]} failed with exit status {error.returncode}'
        if problem:
          print(f'    SKIPPED: {problem}', flush=True)
          failed.append(user['name'])
  finally:
    os.remove(archive_path)
  print(f'\n{"Dry run: " if dry else ""}{len(users) - len(failed)} of'
        f' {len(users)} users {"would be " if dry else ""}ported.'
        + (f' Skipped: {", ".join(failed)}.' if failed else ''))
  if failed:
    sys.exit(1)


if __name__ == '__main__':
  main()
