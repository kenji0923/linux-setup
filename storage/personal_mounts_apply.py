"""Run as root by personal-mounts.sh: export this machine's personal folder
to the other Linux machines over NFS, and mount the personal folders of the
other data disks (NFS for Linux disks, CIFS for Windows disks).

argv: <dry 0|1> <spec as base64 JSON>, the spec being
private/storage/data-disks.yaml.
"""

import base64
import getpass
import json
import os
import pwd
import re
import shutil
import socket
import subprocess
import sys

kMarker = '# laserlab-personal'
kExports = '/etc/exports.d/laserlab-personal.exports'
kMountOptions = '_netdev,nofail,x-systemd.automount,x-systemd.mount-timeout=30'

gDry = sys.argv[1] == '1'
gSpec = json.loads(base64.b64decode(sys.argv[2]))
gChanged = []


def Say(text):
  print(text, flush=True)


def Run(*args, check=True):
  return subprocess.run(args, check=check, text=True,
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def LocalAddresses():
  out = Run('ip', '-o', 'addr', 'show').stdout
  return set(re.findall(r'inet6? ([0-9a-f.:]+)/', out))


def Resolve(host):
  try:
    return socket.gethostbyname(host)
  except OSError:
    return None


def EnsurePackages(names):
  missing = [n for n in names if Run('rpm', '-q', n, check=False).returncode]
  if not missing:
    return
  Say(f'install {" ".join(missing)}')
  if not gDry:
    Run('dnf', '-y', '-q', 'install', *missing)


def WriteFile(path, text, mode=0o644):
  old = open(path).read() if os.path.exists(path) else None
  if old == text:
    return False
  Say(f'{"would write" if gDry else "write"} {path}')
  if not gDry:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if old is not None:
      shutil.copy2(path, path + '.bak')
    with open(path, 'w') as f:
      f.write(text)
    os.chmod(path, mode)
  return True


def Export(disk, others):
  """Export <mount>/personal of a local Linux disk to the other hosts."""
  path = disk['mount'] + '/personal'
  if not os.path.isdir(path):
    Say(f'skip export: {path} does not exist (run personal-dirs.sh first)')
    return
  clients = ' '.join(f'{ip}(rw,sync,root_squash,no_subtree_check)'
                     for ip in others)
  EnsurePackages(['nfs-utils'])
  if WriteFile(kExports, f'{kMarker}: managed by storage/personal-mounts.sh\n'
               f'{path} {clients}\n'):
    gChanged.append('exports')
  if gDry:
    Say(f'would enable nfs-server and allow nfs from {", ".join(others)}')
    return
  Run('systemctl', 'enable', '--now', 'nfs-server')
  Run('exportfs', '-ra')
  if Run('systemctl', 'is-active', 'firewalld', check=False).returncode == 0:
    zones = Run('firewall-cmd', '--get-zones').stdout.split()
    for ip in others:
      rule = (f'rule family="ipv4" source address="{ip}" '
              'service name="nfs" accept')
      # The zone of the interface that the client's packets come in on,
      # e.g. internal for the LAN; the default zone may be another.
      dev = re.search(r' dev (\S+)', Run('ip', 'route', 'get', ip).stdout)
      zone = Run('firewall-cmd', f'--get-zone-of-interface={dev.group(1)}',
                 check=False).stdout.strip() if dev else ''
      if not zone or zone not in zones:
        zone = Run('firewall-cmd', '--get-default-zone').stdout.strip()
      for z in zones:
        has = Run('firewall-cmd', '--permanent', f'--zone={z}',
                  '--query-rich-rule', rule, check=False).returncode == 0
        if z == zone and not has:
          Run('firewall-cmd', '--permanent', f'--zone={z}',
              '--add-rich-rule', rule)
          Say(f'firewall: allow nfs from {ip} (zone {z})')
        elif z != zone and has:
          Run('firewall-cmd', '--permanent', f'--zone={z}',
              '--remove-rich-rule', rule)
          Say(f'firewall: removed the nfs rule for {ip} from zone {z}')
    Run('firewall-cmd', '--reload')
  Say(f'export {path} to {", ".join(others)}')


gAsked = False


def Credentials():
  global gAsked
  path = gSpec['cifs_credentials']
  if os.path.exists(path) or gAsked:
    return path
  gAsked = True
  if gDry:
    Say(f'would ask for the password of {gSpec["account"]} and write {path}')
    return path
  password = getpass.getpass(
      f'Windows password of {gSpec["account"]} (for {path}): ')
  fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
  with os.fdopen(fd, 'w') as f:
    f.write(f'username={gSpec["account"]}\npassword={password}\n')
  Say(f'write {path} (0600)')
  return path


def MountLine(disk):
  point = disk['mount'] + '/personal'
  if disk['os'] == 'linux':
    return point, (f'{disk["host"]}:{point} {point} nfs4 '
                   f'rw,{kMountOptions} 0 0')
  user = pwd.getpwnam(gSpec['account'])
  return point, (f'//{disk["host"]}/{disk["share"]}/personal {point} cifs '
                 f'rw,credentials={Credentials()},uid={user.pw_uid},'
                 f'gid={user.pw_gid},dir_mode=0777,file_mode=0666,'
                 f'{kMountOptions} 0 0')


def UpdateFstab(entries):
  """entries: {mount point: fstab line}. Each of our lines follows a marker
  line; they are replaced. A line of someone else for the same mount point
  is left alone, and that mount is skipped."""
  lines = open('/etc/fstab').read().splitlines()
  kept = []
  skip_next = False
  for line in lines:
    if skip_next:
      skip_next = False
      continue
    if line == kMarker:
      skip_next = True
      continue
    kept.append(line)
  for line in kept:
    fields = line.split()
    if line.lstrip().startswith('#') or len(fields) < 2:
      continue
    point = fields[1].rstrip('/')
    if point in entries:
      Say(f'skip {point}: /etc/fstab has a line for it already (not ours)')
      del entries[point]
  for line in entries.values():
    kept += [kMarker, line]
  return WriteFile('/etc/fstab', '\n'.join(kept) + '\n')


def Main():
  local = LocalAddresses()
  hosts = {h: Resolve(h) for h in gSpec['linux_hosts']}
  me = [h for h, ip in hosts.items() if ip in local]
  if not me:
    sys.exit('This machine is not one of linux_hosts in data-disks.yaml')
  others = [ip for h, ip in hosts.items() if h not in me and ip]

  entries = {}
  needs = set()
  for name, disk in gSpec['disks'].items():
    ip = Resolve(disk['host'])
    if ip in local:
      if disk['os'] == 'linux':
        Export(disk, others)
      continue
    point, line = MountLine(disk)
    needs.add('nfs-utils' if disk['os'] == 'linux' else 'cifs-utils')
    entries[point] = line
    if not os.path.isdir(point):
      Say(f'{"would create" if gDry else "create"} {point}')
      if not gDry:
        os.makedirs(point)
  EnsurePackages(sorted(needs))
  if UpdateFstab(entries):
    gChanged.append('fstab')
  if gDry:
    for line in entries.values():
      Say(f'  {line}')
    Say('Dry run: nothing changed.')
    return
  Run('systemctl', 'daemon-reload')
  for point in entries:
    unit = Run('systemd-escape', '--path', '--suffix=automount',
               point).stdout.strip()
    Run('systemctl', 'restart', unit, check=False)
    ok = Run('timeout', '30', 'ls', point, check=False).returncode == 0
    Say(f'{point}: {"ok" if ok else "NOT reachable (server down, or not exported yet?)"}')


Main()
