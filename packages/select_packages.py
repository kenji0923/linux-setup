#!/usr/bin/env python3
"""Reads packages.yaml, checks it and selects entries for install-packages.sh.

Usage: select_packages.py <yaml> list
       select_packages.py <yaml> select <set, package or all>...
         Prints the selected entries as base64 JSON.
"""

import base64
import json
import sys

try:
  import yaml
except ImportError:
  sys.exit('PyYAML is missing: sudo dnf install python3-pyyaml')

kEntryKeys = {'description', 'sets', 'devel'}
kDistroKeys = {'packages', 'devel', 'repos'}


def Load(path):
  with open(path) as f:
    data = yaml.safe_load(f)
  if not isinstance(data, dict):
    sys.exit(f'{path}: expected a mapping of logical packages.')
  problems = []
  for name, entry in data.items():
    if not isinstance(entry, dict):
      problems.append(f'{name}: must be a mapping')
      continue
    if not isinstance(entry.get('devel', False), bool):
      problems.append(f'{name}: devel must be true or false')
    for key, spec in entry.items():
      if key in kEntryKeys:
        continue
      if not isinstance(spec, dict) or set(spec) - kDistroKeys:
        problems.append(f'{name}.{key}: expected packages, devel, repos')
        continue
      for field, value in spec.items():
        if not (isinstance(value, list)
                and all(isinstance(v, str) for v in value)):
          problems.append(f'{name}.{key}.{field}: must be a list of names')
  if problems:
    sys.exit('\n'.join([f'Problems in {path}:'] + problems))
  return data


def main():
  data = Load(sys.argv[1])
  if sys.argv[2] == 'list':
    sets = {}
    for name, entry in data.items():
      for group in entry.get('sets', []):
        sets.setdefault(group, []).append(name)
    print('Sets:')
    for group, names in sorted(sets.items()):
      print(f'  {group}: {" ".join(names)}')
    print('Packages:')
    for name, entry in data.items():
      distros = [k for k in entry if k not in kEntryKeys]
      print(f'  {name:16} {entry.get("description", "")}'
            f' [{", ".join(distros)}]')
    return

  selected = {}
  for wanted in sys.argv[3:]:
    names = [n for n, e in data.items()
             if wanted == 'all' or n == wanted
             or wanted in e.get('sets', [])]
    if not names:
      sys.exit(f'No set or package named {wanted}. See -l.')
    for name in names:
      selected[name] = data[name]
  print(base64.b64encode(json.dumps(selected).encode()).decode())


if __name__ == '__main__':
  main()
