#!/usr/bin/env python3
"""Writes the regular user accounts of this machine as YAML for port-users.sh.

Lists every account with a UID between UID_MIN and UID_MAX of
/etc/login.defs, all with `port: false`. Set `port: true` for the users to
copy. The YAML holds no secrets: password hashes and ~/.ssh are read from
this machine only when port-users.sh runs.

Run as root (to see whether a password is set and whether ~/.ssh exists),
normally through export-users.sh.

Usage: export_users.py <yaml> <ssh host used to reach this machine, or "">
"""

import datetime
import grp
import json
import os
import pwd
import socket
import sys


def LoginDefs(key, default):
  try:
    with open('/etc/login.defs') as f:
      for line in f:
        fields = line.split()
        if len(fields) >= 2 and fields[0] == key:
          return int(fields[1])
  except (OSError, ValueError):
    pass
  return default


def Quote(text):
  """A YAML double-quoted scalar; JSON strings are valid YAML."""
  return json.dumps(text, ensure_ascii=False)


def PasswordState(name):
  # spwd is gone from Python 3.13, so read /etc/shadow directly.
  with open('/etc/shadow') as f:
    hashed = next((line.split(':')[1] for line in f
                   if line.split(':')[0] == name), None)
  if hashed is None:
    return 'none'
  if not hashed:
    return 'empty'
  if hashed.startswith(('!', '*')):
    return 'locked'
  return 'set'


def main():
  yaml_path, ssh_host = sys.argv[1], sys.argv[2]
  if os.geteuid() != 0:
    sys.exit('Run as root.')
  uid_min = LoginDefs('UID_MIN', 1000)
  uid_max = LoginDefs('UID_MAX', 60000)
  hostname = socket.gethostname().split('.')[0]

  lines = [
      f'# Users of {hostname}, exported'
      f' {datetime.datetime.now():%Y-%m-%d %H:%M}.',
      '# Set port: true for each user to copy, then run',
      '#   ./users/port-users.sh <this file> [[user@]target-host]',
      '# You may also edit groups, shell, comment and ssh before porting.',
      '# The account is created with the same UID and GID on the target;',
      '# the password hash and ~/.ssh are copied when porting, not stored',
      '# here.',
      f'hostname: {Quote(hostname)}',
      '# How the source is reached over ssh ("" = the machine running',
      '# port-users.sh).',
      f'source_host: {Quote(ssh_host)}',
      'users:',
  ]
  for user in sorted(pwd.getpwall(), key=lambda u: u.pw_uid):
    if not uid_min <= user.pw_uid <= uid_max:
      continue
    primary = grp.getgrgid(user.pw_gid).gr_name
    groups = sorted(g.gr_name for g in grp.getgrall()
                    if user.pw_name in g.gr_mem and g.gr_name != primary)
    has_ssh = os.path.isdir(os.path.join(user.pw_dir, '.ssh'))
    login = not user.pw_shell.endswith(('nologin', 'false'))
    lines += [
        f'  - name: {Quote(user.pw_name)}',
        '    port: false' + ('' if login else '  # no login shell'),
        f'    uid: {user.pw_uid}',
        f'    group: {Quote(primary)}',
        f'    gid: {user.pw_gid}',
        f'    groups: [{", ".join(Quote(g) for g in groups)}]',
        f'    comment: {Quote(user.pw_gecos)}',
        f'    home: {Quote(user.pw_dir)}',
        f'    shell: {Quote(user.pw_shell)}',
        f'    password: {PasswordState(user.pw_name)}  # copied as is',
        f'    ssh: {"true" if has_ssh else "false"}'
        + ('  # copy ~/.ssh' if has_ssh else '  # no ~/.ssh'),
    ]

  with open(yaml_path, 'w') as f:
    f.write('\n'.join(lines) + '\n')
  owner = os.environ.get('SUDO_UID'), os.environ.get('SUDO_GID')
  if all(owner):
    os.chown(yaml_path, int(owner[0]), int(owner[1]))


if __name__ == '__main__':
  main()
