#!/usr/bin/env python3
"""Installs logical packages from packages.yaml with the native package manager.

Picks the package names for this machine's distribution from
/etc/os-release (ID, then ID_LIKE), enables the repositories they need, and
installs everything in one transaction. Packages already installed are left
as they are.

Run as root, normally through install-packages.sh, which reads the YAML and
passes the selected entries.

Usage: install_packages.py <entries as base64 JSON> <devel: 0|1> <dry: 0|1>
"""

import base64
import json
import os
import shlex
import shutil
import subprocess
import sys

kManagers = {
    # name: install command
    'dnf': ['dnf', 'install', '-y'],
    'apt-get': ['apt-get', 'install', '-y'],
    'zypper': ['zypper', '--non-interactive', 'install'],
    'pacman': ['pacman', '-S', '--needed', '--noconfirm'],
}


def OsRelease():
  values = {}
  with open('/etc/os-release') as f:
    for line in f:
      key, _, value = line.strip().partition('=')
      values[key] = shlex.split(value)[0] if value else ''
  return values


def Run(command, dry):
  print(f'  {"would run" if dry else "run"}: {shlex.join(command)}',
        flush=True)
  if not dry:
    subprocess.run(command, check=True)


def EnableRepos(repos, dry):
  """Enables crb and epel on the rhel family."""
  if not repos:
    return
  enabled = {line.split()[0] for line in subprocess.run(
      ['dnf', 'repolist', '--enabled'], capture_output=True,
      text=True).stdout.splitlines()[1:] if line.strip()}
  # EPEL needs CRB for many of its packages.
  if ('crb' in repos or 'epel' in repos) and 'crb' not in enabled:
    if subprocess.run(['rpm', '-q', 'dnf-plugins-core'],
                      capture_output=True).returncode != 0:
      Run(['dnf', 'install', '-y', 'dnf-plugins-core'], dry)
    Run(['dnf', 'config-manager', '--set-enabled', 'crb'], dry)
  if 'epel' in repos and 'epel' not in enabled:
    Run(['dnf', 'install', '-y', 'epel-release'], dry)
  unknown = set(repos) - {'crb', 'epel'}
  if unknown:
    sys.exit(f'Unknown repositories: {", ".join(sorted(unknown))}')


def main():
  entries = json.loads(base64.b64decode(sys.argv[1]))
  all_devel, dry = sys.argv[2] == '1', sys.argv[3] == '1'
  if os.geteuid() != 0:
    sys.exit('Run as root.')

  release = OsRelease()
  ids = [release.get('ID', '')] + release.get('ID_LIKE', '').split()
  manager = next((name for name in kManagers if shutil.which(name)), None)
  if not manager:
    sys.exit('No supported package manager (dnf, apt-get, zypper, pacman).')
  print(f'{release.get("PRETTY_NAME", ids[0])}: looking up'
        f' {", ".join(ids)}; installing with {manager}', flush=True)

  packages, repos, missing = [], [], []
  for name, entry in entries.items():
    distro = next((key for key in ids if key in entry), None)
    if not distro:
      missing.append(name)
      continue
    spec = entry[distro]
    chosen = list(spec.get('packages', []))
    if all_devel or entry.get('devel', False):
      chosen += spec.get('devel', [])
    print(f'  {name} ({distro}): {" ".join(chosen)}', flush=True)
    packages += [p for p in chosen if p not in packages]
    repos += [r for r in spec.get('repos', []) if r not in repos]
  if missing:
    print(f'Warning: no packages for {ids[0]} in: {", ".join(missing)}',
          flush=True)
  if not packages:
    sys.exit('Nothing to install.')

  if manager == 'dnf':
    EnableRepos(repos, dry)
  elif repos:
    print(f'Warning: repos {", ".join(repos)} apply to dnf only; ignored.',
          flush=True)
  if manager == 'apt-get':
    Run(['apt-get', 'update'], dry)
  Run(kManagers[manager] + packages, dry)
  print('Dry run: nothing changed.' if dry else 'Done.')


if __name__ == '__main__':
  main()
