#!/usr/bin/env python3
"""Turns a Samba YAML file into the plan that apply_samba.py carries out.

The YAML format (see samba/example.yaml):

  hostname: LaserLabLinux0     # the target's short hostname, checked
  global:                      # optional: [global] parameters, as is
    workgroup: SAMBA
  homes: true                  # share each user's home as \\\\host\\<user>;
                               # or a mapping with options: {...}
  groups:                      # Unix groups to create, with members to add
    sambausers: [kshu]
  users: [kshu]                # Samba accounts; the password is asked for
                               # each one that has none yet
  random_password_users: [bob] # Samba accounts that get a random password
                               # instead, written to ~/samba-password.txt
                               # (only the user can read it); they change
                               # it with smbpasswd
  selinux:
    booleans: {samba_export_all_rw: true}
  shares:
    Data:
      path: /mnt/data          # required
      comment: Data
      users: ["@sambausers"]   # valid users; omit for every Samba user
      writable: true           # default false (read only)
      browseable: true         # default true
      selinux_label: true      # label the path samba_share_t (default true)
      options: {...}           # any other smb.conf parameters, as is

Anything smb.conf can say goes into `global:` or a share's `options:`.

Usage: render_samba.py <yaml> <file|plan>
  file  Print the smb.conf only.
  plan  Print the whole plan as base64 JSON.
"""

import base64
import json
import os
import sys

try:
  import yaml
except ImportError:
  sys.exit('PyYAML is missing: sudo dnf install python3-pyyaml')

kGlobalDefaults = {
    'security': 'user',
    'passdb backend': 'tdbsam',
    # No printer sharing.
    'load printers': 'no',
    'printing': 'bsd',
    'printcap name': '/dev/null',
    'disable spoolss': 'yes',
}
kShareKeys = {'path', 'comment', 'users', 'writable', 'browseable',
              'selinux_label', 'options'}
kTopKeys = {'hostname', 'global', 'homes', 'groups', 'users',
            'random_password_users', 'selinux',
            'shares'}


def Value(value):
  if isinstance(value, bool):
    return 'yes' if value else 'no'
  if isinstance(value, list):
    return ' '.join(str(v) for v in value)
  return str(value)


def Section(name, parameters):
  lines = [f'[{name}]']
  lines += [f'\t{key} = {Value(value)}' for key, value in parameters.items()]
  return '\n'.join(lines)


def Fail(path, message):
  sys.exit(f'{path}: {message}')


def Render(path):
  with open(path) as f:
    data = yaml.safe_load(f)
  if not isinstance(data, dict):
    Fail(path, 'expected a mapping')
  unknown = set(data) - kTopKeys
  if unknown:
    Fail(path, f'unknown keys: {", ".join(sorted(unknown))}')
  if not data.get('hostname'):
    Fail(path, 'hostname is required')

  sections = []
  parameters = dict(kGlobalDefaults)
  parameters.update(data.get('global') or {})
  sections.append(Section('global', parameters))

  homes = data.get('homes', False)
  if homes:
    parameters = {'comment': 'Home Directories', 'valid users': '%S',
                  'browseable': 'no', 'read only': 'no'}
    if isinstance(homes, dict):
      parameters.update(homes.get('options') or {})
    sections.append(Section('homes', parameters))

  labels = []
  for name, share in (data.get('shares') or {}).items():
    if not isinstance(share, dict) or not share.get('path'):
      Fail(path, f'share {name}: path is required')
    unknown = set(share) - kShareKeys
    if unknown:
      Fail(path, f'share {name}: unknown keys {", ".join(sorted(unknown))};'
                 ' put smb.conf parameters under options')
    parameters = {'path': share['path']}
    if share.get('comment'):
      parameters['comment'] = share['comment']
    if share.get('users'):
      parameters['valid users'] = share['users']
    parameters['read only'] = not share.get('writable', False)
    parameters['browseable'] = share.get('browseable', True)
    parameters.update(share.get('options') or {})
    sections.append(Section(name, parameters))
    if share.get('selinux_label', True):
      labels.append(share['path'])

  booleans = dict((data.get('selinux') or {}).get('booleans') or {})
  if homes:
    booleans.setdefault('samba_enable_home_dirs', True)

  header = (f'# Written by linux-setup samba/enable-samba.sh from'
            f' {os.path.basename(path)}.\n'
            '# Edit the YAML in the private repository, not this file.\n\n')
  smb_conf = header + '\n\n'.join(sections) + '\n'
  groups = data.get('groups') or {}
  for group, members in groups.items():
    if not isinstance(members, list):
      Fail(path, f'groups.{group}: expected a list of users')
  return {
      'hostname': data['hostname'],
      'smb_conf': smb_conf,
      'groups': groups,
      'users': [str(u) for u in data.get('users') or []],
      'random_users': [str(u) for u in data.get('random_password_users')
                       or []],
      'booleans': {k: bool(v) for k, v in booleans.items()},
      'labels': labels,
  }


def main():
  plan = Render(sys.argv[1])
  if sys.argv[2] == 'file':
    sys.stdout.write(plan['smb_conf'])
  else:
    print(base64.b64encode(json.dumps(plan).encode()).decode())


if __name__ == '__main__':
  main()
