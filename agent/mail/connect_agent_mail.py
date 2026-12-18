"""Connects the login user's coding agents to the lab's Agent Mail server.
Runs on Linux or Windows; connect-agent-mail.sh sends it, with its data
(token, URL, dry-run flag) on stdin (see RunPythonWithData in
lib/run-payload.sh).

- Token and URL: on Windows, the user's environment variables
  HTTP_BEARER_TOKEN and AGENT_MAIL_URL. On Linux, ~/.config/agent-mail/env
  (mode 600), read by a block added to ~/.bashrc.
- Claude Code: mcpServers.agent-mail in ~/.claude.json.
- Codex: [mcp_servers.agent-mail] in ~/.codex/config.toml.
- OpenCode: mcp.agent-mail in ~/.config/opencode/opencode.json.
The configuration files refer to the token by its variable name; only the
environment holds its value. An agent-mail entry that this script did not
write in config.toml, or an opencode.json that is not plain JSON, is left as
it is. Also installs websockets, which the notifier needs for Codex, with
pip --user if pip is there, and checks that the server answers.
"""

import base64
import json
import os
import re
import subprocess
import sys
import urllib.request

kWindows = os.name == 'nt'
kHome = os.path.expanduser('~')
kBegin = '# >>> linux-setup agent-mail >>>'
kEnd = '# <<< linux-setup agent-mail <<<'
kName = 'agent-mail'


def Report(what, path, result, dry):
  if dry and not result.startswith(('unchanged', 'skipped')):
    result = f'would be {result}'
  print(f'{what:12} {path}: {result}')


def WriteFile(path, text, mode=None):
  """Writes text through a temporary file, keeping the mode of the old file.
  """
  if mode is None and os.path.exists(path):
    mode = os.stat(path).st_mode & 0o777
  os.makedirs(os.path.dirname(path), exist_ok=True)
  temporary = path + '.linux-setup.tmp'
  descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
                       mode if mode is not None else 0o644)
  with os.fdopen(descriptor, 'w', encoding='utf-8', newline='\n') as f:
    f.write(text)
  if mode is not None and not kWindows:
    os.chmod(temporary, mode)
  os.replace(temporary, path)


def Read(path):
  if not os.path.exists(path):
    return None
  with open(path, encoding='utf-8') as f:
    return f.read()


def SetBlock(text, block):
  """Puts block between the marker lines in text, replacing an old block."""
  block = f'{kBegin}\n{block.rstrip()}\n{kEnd}\n'
  begin = text.find(kBegin)
  end = text.find(kEnd)
  if begin >= 0 and end > begin:
    rest = text[end + len(kEnd):]
    if rest.startswith('\n'):
      rest = rest[1:]
    return text[:begin] + block + rest
  if text and not text.endswith('\n'):
    text += '\n'
  return text + ('\n' if text else '') + block


def SetEnvironment(token, url, dry):
  if kWindows:
    import ctypes
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment', 0,
                        winreg.KEY_READ | winreg.KEY_WRITE) as key:
      for name, value in (('HTTP_BEARER_TOKEN', token),
                          ('AGENT_MAIL_URL', url)):
        try:
          old = winreg.QueryValueEx(key, name)[0]
        except FileNotFoundError:
          old = None
        result = 'unchanged' if old == value else (
            'set' if old is None else 'updated')
        if result != 'unchanged' and not dry:
          winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        Report('Environment', f'HKCU\\Environment\\{name}', result, dry)
    if not dry:
      # Tell running programs, such as Explorer, to reread the environment.
      ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0,
                                               'Environment', 2, 5000, None)
    return
  path = os.path.join(kHome, '.config', 'agent-mail', 'env')
  text = ('# Agent Mail, written by linux-setup '
          'agent/mail/connect-agent-mail.sh\n'
          f'export HTTP_BEARER_TOKEN={token}\n'
          f'export AGENT_MAIL_URL={url}\n')
  old = Read(path)
  if old == text:
    Report('Environment', path, 'unchanged', dry)
  else:
    if not dry:
      os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
      WriteFile(path, text, 0o600)
    Report('Environment', path, 'created' if old is None else 'updated', dry)
  bashrc = os.path.join(kHome, '.bashrc')
  old = Read(bashrc) or ''
  new = SetBlock(old, '[ -r "$HOME/.config/agent-mail/env" ] && '
                 '. "$HOME/.config/agent-mail/env"')
  if new == old:
    Report('Environment', bashrc, 'unchanged', dry)
  else:
    if not dry:
      WriteFile(bashrc, new)
    Report('Environment', bashrc, 'updated', dry)


def SetJson(what, path, keys, entry, dry, initial=None):
  """Sets the entry at keys in a JSON file, creating the file if missing."""
  text = Read(path)
  if text is None:
    data = dict(initial or {})
  else:
    try:
      data = json.loads(text)
    except ValueError:
      Report(what, path, 'skipped, not plain JSON; add agent-mail by hand',
             dry)
      return
  node = data
  for key in keys[:-1]:
    node = node.setdefault(key, {})
  if node.get(keys[-1]) == entry:
    Report(what, path, 'unchanged', dry)
    return
  result = 'updated' if keys[-1] in node else (
      'created' if text is None else 'added')
  node[keys[-1]] = entry
  if not dry:
    WriteFile(path, json.dumps(data, indent=2, ensure_ascii=False) + '\n')
  Report(what, path, result, dry)


def SetCodex(url, dry):
  path = os.path.join(kHome, '.codex', 'config.toml')
  old = Read(path) or ''
  outside = old
  if kBegin in old and kEnd in old:
    outside = old[:old.find(kBegin)] + old[old.find(kEnd):]
  if re.search(r'^\s*\[mcp_servers\.("?)agent-mail\1\]', outside, re.M):
    Report('Codex', path, 'skipped, agent-mail is already set up there',
           dry)
    return
  new = SetBlock(old, f'[mcp_servers.{kName}]\n'
                 f'url = {json.dumps(url)}\n'
                 'bearer_token_env_var = "HTTP_BEARER_TOKEN"')
  if new == old:
    Report('Codex', path, 'unchanged', dry)
    return
  if not dry:
    WriteFile(path, new)
  Report('Codex', path, 'added' if old else 'created', dry)


def ScoopSitePackages(python):
  """Returns scoop\\persist\\<app>\\Lib\\site-packages of a scoop Python, if
  it holds pip, else None."""
  parts = os.path.normcase(os.path.abspath(python)).split(os.sep)
  if 'scoop' not in parts or 'apps' not in parts:
    return None
  apps = parts.index('apps')
  if apps + 1 >= len(parts) or parts[apps - 1] != 'scoop':
    return None
  root = os.sep.join(python.split(os.sep)[:apps])  # ...\scoop, original case
  path = os.path.join(root, 'persist', python.split(os.sep)[apps + 1], 'Lib',
                      'site-packages')
  return path if os.path.isdir(os.path.join(path, 'pip')) else None


def InstallWebsockets(dry):
  python = sys.executable
  check = subprocess.run([python, '-c', 'import websockets'],
                         capture_output=True)
  if check.returncode == 0:
    Report('websockets', python, 'unchanged', dry)
    return
  env = None
  pip = subprocess.run([python, '-m', 'pip', '--version'],
                       capture_output=True)
  if pip.returncode != 0:
    # A scoop Python keeps site-packages in scoop\persist and links it into
    # the app folder. Over ssh, Windows runs an administrator elevated and
    # does not let elevated programs follow that link (an "untrusted mount
    # point", WinError 448), so pip seems missing. Use the real folder.
    persist = ScoopSitePackages(python)
    if persist:
      env = dict(os.environ, PYTHONPATH=persist)
      pip = subprocess.run([python, '-m', 'pip', '--version'],
                           capture_output=True, env=env)
  if pip.returncode != 0:
    Report('websockets', python, 'skipped, pip is missing; needed only '
           'for Codex', dry)
    return
  if not dry:
    # --user puts it in %APPDATA% (~/.local on Linux), which is no link.
    run = subprocess.run([python, '-m', 'pip', 'install', '--user', '--quiet',
                          'websockets>=14.2,<17'], capture_output=True,
                         text=True, env=env)
    if run.returncode != 0:
      Report('websockets', python, f'pip failed:\n{run.stderr.strip()}', dry)
      return
  Report('websockets', python, 'installed', dry)


def CheckServer(url):
  health = re.sub(r'/mcp/?$', '', url) + '/health/liveness'
  try:
    with urllib.request.urlopen(health, timeout=5) as response:
      status = json.load(response).get('status')
  except (OSError, ValueError) as error:
    status = f'no answer ({error})'
  print(f'{"Server":12} {health}: {status}')


def main():
  data = json.loads(base64.b64decode(sys.stdin.readline()))
  token, url, dry = data['token'], data['url'], data['dry']
  SetEnvironment(token, url, dry)
  SetJson('Claude Code', os.path.join(kHome, '.claude.json'),
          ['mcpServers', kName],
          {'type': 'http', 'url': url,
           'headers': {'Authorization': 'Bearer ${HTTP_BEARER_TOKEN}'}}, dry)
  SetCodex(url, dry)
  SetJson('OpenCode', os.path.join(kHome, '.config', 'opencode',
                                   'opencode.json'),
          ['mcp', kName],
          {'type': 'remote', 'url': url, 'enabled': True,
           'headers': {'Authorization': 'Bearer {env:HTTP_BEARER_TOKEN}'}},
          dry, initial={'$schema': 'https://opencode.ai/config.json'})
  InstallWebsockets(dry)
  CheckServer(url)


main()
