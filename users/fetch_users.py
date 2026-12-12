#!/usr/bin/env python3
"""Packs what port-users.sh needs from the source machine into an archive.

For each named user: the password hash from /etc/shadow and the files of
~/.ssh, with their modes. Also the GIDs of the groups the users belong to.
The archive holds secrets: it is written with mode 600 and owned by the
user who ran sudo, so that it can be copied away and deleted.

Run as root, normally through port-users.sh.

Usage: fetch_users.py <archive> <expected hostname> <user>...
"""

import grp
import io
import json
import os
import pwd
import socket
import stat
import sys
import tarfile


def ShadowHashes():
  hashes = {}
  with open('/etc/shadow') as f:
    for line in f:
      fields = line.rstrip('\n').split(':')
      if len(fields) > 1:
        hashes[fields[0]] = fields[1]
  return hashes


def main():
  archive_path, expected_host, names = sys.argv[1], sys.argv[2], sys.argv[3:]
  if os.geteuid() != 0:
    sys.exit('Run as root.')
  hostname = socket.gethostname().split('.')[0]
  if hostname != expected_host:
    sys.exit(f'This is {hostname}, but the YAML was exported on'
             f' {expected_host}.')

  hashes = ShadowHashes()
  meta = {'users': {}, 'groups': {g.gr_name: g.gr_gid
                                  for g in grp.getgrall()}}
  old_umask = os.umask(0o077)
  with tarfile.open(archive_path, 'w:gz') as tar:
    for name in names:
      try:
        user = pwd.getpwnam(name)
      except KeyError:
        sys.exit(f'User {name} does not exist on {hostname}.')
      meta['users'][name] = {'uid': user.pw_uid,
                             'password': hashes.get(name, '!')}
      ssh_dir = os.path.join(user.pw_dir, '.ssh')
      files = 0
      if os.path.isdir(ssh_dir):
        for root, dirs, filenames in os.walk(ssh_dir):
          for entry in sorted(dirs + filenames):
            path = os.path.join(root, entry)
            mode = os.lstat(path).st_mode
            # Skip sockets and the like, such as ControlMaster sockets.
            if not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)
                    or stat.S_ISLNK(mode)):
              continue
            arcname = os.path.join('ssh', name,
                                   os.path.relpath(path, ssh_dir))
            tar.add(path, arcname=arcname, recursive=False)
            files += not stat.S_ISDIR(mode)
      meta['users'][name]['ssh_files'] = files
      print(f'  {name}: uid {user.pw_uid}, {files} files in ~/.ssh',
            flush=True)
    data = json.dumps(meta).encode()
    info = tarfile.TarInfo('meta.json')
    info.size = len(data)
    info.mode = 0o600
    tar.addfile(info, io.BytesIO(data))
  os.umask(old_umask)
  os.chmod(archive_path, 0o600)
  owner = os.environ.get('SUDO_UID'), os.environ.get('SUDO_GID')
  if all(owner):
    os.chown(archive_path, int(owner[0]), int(owner[1]))


if __name__ == '__main__':
  main()
