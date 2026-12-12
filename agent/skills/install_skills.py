"""Installs the skills and Claude Code plugins packed by bundle_skills.py.
Runs as the login user on Linux or Windows; install-skills.sh sends it, with
its data on stdin (see RunPythonWithData in lib/run-payload.sh).

- The archive is unpacked to ~/.local/share/linux-setup/agent-skills, or on
  Windows %LOCALAPPDATA%\\linux-setup\\agent-skills, replacing what an
  earlier run put there.
- Each skill goes to ~/.agents/skills/<skill>, where Codex and OpenCode find
  it: a symbolic link on Linux, a copy on Windows. A skill of the same name
  that this script did not install is left alone.
- The marketplace is registered with Claude Code and its plugins installed,
  if the claude command is found (also the one inside the VS Code
  extension). Plugins read their files in place, so later runs update them.
"""

import base64
import glob
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile

kMarker = '.installed-by-linux-setup'
kWindows = os.name == 'nt'
kHome = os.path.expanduser('~')


def DataDir():
  if kWindows:
    return os.path.join(os.environ['LOCALAPPDATA'], 'linux-setup',
                        'agent-skills')
  return os.path.join(kHome, '.local', 'share', 'linux-setup', 'agent-skills')


def Unpack(archive, target):
  new = target + '.new'
  old = target + '.old'
  for path in (new, old):
    shutil.rmtree(path, ignore_errors=True)
  os.makedirs(new)
  with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
    try:
      tar.extractall(new, filter='data')
    except TypeError:  # Python without extraction filters; our own archive
      tar.extractall(new)
  if os.path.exists(target):
    os.rename(target, old)
  os.rename(new, target)
  shutil.rmtree(old, ignore_errors=True)


def IsOurs(path, source):
  if os.path.islink(path):
    return os.path.realpath(path) == os.path.realpath(source)
  return os.path.exists(os.path.join(path, kMarker))


def InstallSkill(skill, data_dir, dry):
  source = os.path.join(data_dir, 'skills', skill)
  target = os.path.join(kHome, '.agents', 'skills', skill)
  label = f'skill {skill:24} {target}'
  exists = os.path.lexists(target)
  if exists and not IsOurs(target, source):
    print(f'{label}: skipped, another skill of this name is there')
    return
  if dry:
    print(f'{label}: would be {"updated" if exists else "installed"}')
    return
  os.makedirs(os.path.dirname(target), exist_ok=True)
  if kWindows:
    if exists:
      shutil.rmtree(target)
    shutil.copytree(source, target)
    open(os.path.join(target, kMarker), 'w').close()
  elif not exists:
    os.symlink(source, target)
  print(f'{label}: {"updated" if exists else "installed"}')


def FindClaude():
  """Returns the first claude command that runs: the one on PATH, then the
  usual install places, then the newest one in a VS Code extension. A
  command on PATH can be broken, for example a shim left by an unfinished
  update."""
  candidates = [shutil.which('claude'),
                os.path.join(kHome, '.local', 'bin', 'claude'),
                os.path.join(kHome, '.claude', 'local', 'claude')]
  for vscode in ('.vscode', '.vscode-server'):
    candidates += sorted(
        glob.glob(os.path.join(kHome, vscode, 'extensions',
                               'anthropic.claude-code-*', 'resources',
                               'native-binary', 'claude*')),
        key=os.path.getmtime, reverse=True)
  for path in candidates:
    if not path or not os.path.isfile(path):
      continue
    try:
      run = subprocess.run([path, '--version'], stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
      continue
    if run.returncode == 0:
      return path
  return None


def Claude(claude, *args):
  run = subprocess.run([claude, *args], cwd=kHome, stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, timeout=300)
  if run.returncode != 0:
    raise RuntimeError(f'claude {" ".join(args)} failed:\n'
                       f'{run.stdout}{run.stderr}'.rstrip())
  return run.stdout


def InstallPlugins(marketplace, plugins, data_dir, dry):
  if not plugins:
    return
  claude = FindClaude()
  if not claude:
    print(f'Claude Code: not found; run this again after installing it to '
          f'add the plugins {", ".join(plugins)}')
    return
  if dry:
    print(f'Claude Code: would add the marketplace {marketplace} and install '
          f'{", ".join(plugins)} ({claude})')
    return
  source = os.path.join(data_dir, 'marketplace')
  if marketplace in Claude(claude, 'plugin', 'marketplace', 'list'):
    Claude(claude, 'plugin', 'marketplace', 'update', marketplace)
  else:
    Claude(claude, 'plugin', 'marketplace', 'add', source)
  installed = Claude(claude, 'plugin', 'list')
  for plugin in plugins:
    name = f'{plugin}@{marketplace}'
    if name in installed:
      print(f'plugin {name}: updated')
    else:
      Claude(claude, 'plugin', 'install', name, '--scope', 'user')
      print(f'plugin {name}: installed')


def main():
  data = json.loads(base64.b64decode(sys.stdin.readline()))
  dry = data['dry']
  data_dir = DataDir()
  if dry:
    print(f'{data_dir}: would be replaced with the new files')
  else:
    Unpack(base64.b64decode(data['archive']), data_dir)
    print(f'{data_dir}: unpacked')
  for skill in data['skills']:
    InstallSkill(skill, data_dir, dry)
  try:
    InstallPlugins(data['marketplace'], data['plugins'], data_dir, dry)
  except (RuntimeError, subprocess.TimeoutExpired) as error:
    sys.exit(f'Claude Code: {error}')


main()
