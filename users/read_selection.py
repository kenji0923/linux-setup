#!/usr/bin/env python3
"""Reads a YAML file from export-users.sh and checks the users to port.

Prints three lines: the ssh host of the source ("" for this machine), the
hostname of the source, and the users with port: true as JSON.

Usage: read_selection.py <yaml>
"""

import json
import sys

try:
  import yaml
except ImportError:
  sys.exit('PyYAML is missing: sudo dnf install python3-pyyaml')

kFields = {'name': str, 'uid': int, 'group': str, 'gid': int, 'groups': list,
           'comment': str, 'home': str, 'shell': str, 'ssh': bool}


def main():
  with open(sys.argv[1]) as f:
    data = yaml.safe_load(f)
  if not isinstance(data, dict) or 'hostname' not in data:
    sys.exit(f'{sys.argv[1]} is not a file from export-users.sh.')
  problems = []
  selected = []
  for index, user in enumerate(data.get('users') or []):
    label = user.get('name', f'user #{index + 1}')
    if user.get('port') is not True:
      continue
    for field, kind in kFields.items():
      value = user.get(field)
      if value is None and kind is str:
        value = user[field] = ''
      if not isinstance(value, kind) or (kind is int and isinstance(value,
                                                                     bool)):
        problems.append(f'{label}: {field} must be a {kind.__name__}')
    if isinstance(user.get('groups'), list):
      user['groups'] = [str(group) for group in user['groups']]
    selected.append({field: user.get(field) for field in kFields})
  if not selected:
    problems.append('no user has port: true')
  if problems:
    sys.exit('\n'.join(['Problems in ' + sys.argv[1] + ':'] + problems))
  print(data.get('source_host') or '')
  print(data['hostname'])
  print(json.dumps(selected))


if __name__ == '__main__':
  main()
