"""Logs the GitHub CLI (gh) of the login user in with a lab account, makes it
the credentials of git for github.com, and checks that it works. Runs on the
target, Linux or Windows; gh-login.sh sends it, with its data on stdin (see
RunPythonWithData in lib/run-payload.sh), so the token never shows in a
command line.

Data (base64 of JSON):
  token     The token to log in with, or "" to only check.
  account   The account the token must belong to.
  repo      A private repository (owner/name) that the account must reach.
  logout    Log out the other accounts of github.com in gh.
  install   Install gh with scoop (Windows) if it is missing.
  dry       Only show what would be done.

Prints one line per step. Never prints the token.
"""

import base64
import glob
import json
import os
import re
import shutil
import subprocess
import sys

kHost = 'github.com'
kWindows = os.name == 'nt'


def Report(step, text):
  text = ' | '.join(line.strip() for line in text.splitlines() if line.strip())
  print(f'{step:<10} {text}', flush=True)


def FindGh():
  candidates = [shutil.which('gh')]
  if kWindows:
    home = os.path.expanduser('~')
    candidates += [os.path.join(home, 'scoop', 'shims', 'gh.exe'),
                   os.path.join(os.environ.get('ProgramFiles', ''),
                                'GitHub CLI', 'gh.exe')]
    candidates += glob.glob(os.path.join(
        os.environ.get('LOCALAPPDATA', ''), 'Microsoft', 'WinGet',
        'Packages', 'GitHub.cli*', '**', 'gh.exe'), recursive=True)
  for candidate in candidates:
    if candidate and os.path.exists(candidate):
      return candidate
  return None


def Environment():
  # A token in the environment would win over the stored login.
  env = dict(os.environ)
  for name in ('GH_TOKEN', 'GITHUB_TOKEN', 'GH_ENTERPRISE_TOKEN',
               'GITHUB_ENTERPRISE_TOKEN'):
    env.pop(name, None)
  env['GH_PROMPT_DISABLED'] = '1'
  env['GIT_TERMINAL_PROMPT'] = '0'
  return env


def Run(args, stdin=None, timeout=120):
  try:
    run = subprocess.run(args, input=stdin, capture_output=True, text=True,
                         encoding='utf-8', errors='replace',
                         env=Environment(), timeout=timeout)
  except subprocess.TimeoutExpired:
    return 124, f'timed out after {timeout} s'
  except OSError as error:
    return 127, str(error)
  return run.returncode, (run.stdout + run.stderr).strip()


def Accounts(gh):
  """Returns [(account, active)] that gh knows for github.com."""
  _, out = Run([gh, 'auth', 'status', '--hostname', kHost])
  accounts = []
  active = None
  for line in out.splitlines():
    # "Logged in to", "Failed to log in to", "Timeout trying to log in to"
    match = re.search(r'github\.com account (\S+)', line)
    if match:
      accounts.append([match.group(1), False, 'Logged in' in line])
    elif 'Active account: true' in line and accounts:
      accounts[-1][1] = True
  return accounts


def Same(a, b):
  return a.casefold() == b.casefold()


def Install():
  scoop = shutil.which('scoop') or shutil.which('scoop.cmd')
  if not kWindows or not scoop:
    return False
  code, out = Run([scoop, 'install', 'gh'], timeout=900)
  Report('install', 'gh installed with scoop' if code == 0
         else f'scoop install gh failed: {out[-300:]}')
  return code == 0


def main():
  data = json.loads(base64.b64decode(sys.stdin.readline()))
  token, account, repo = data['token'], data['account'], data['repo']
  dry = data['dry']
  would = 'would be ' if dry else ''

  gh = FindGh()
  if not gh:
    if data['install'] and not dry and Install():
      gh = FindGh()
    if not gh:
      Report('gh', 'not found' + ('; would be installed with scoop'
                                  if data['install'] and dry else
                                  '; install it (Windows: scoop install gh, '
                                  'or run with -i)'))
      return 1
  code, out = Run([gh, '--version'])
  Report('gh', f'{gh} ({out.splitlines()[0] if out else "?"})')

  if token:
    if dry:
      Report('login', f'{account}: would be logged in, active, https')
    else:
      code, out = Run([gh, 'auth', 'login', '--hostname', kHost,
                       '--git-protocol', 'https', '--with-token'],
                      stdin=token + '\n')
      if code != 0:
        Report('login', f'failed: {out[-300:]}')
        return 1
      Report('login', f'{account}: logged in')
      if 'insecure' in out.lower() or 'plain' in out.lower():
        Report('storage', 'no keyring in this session (ssh): gh stores the '
               'token in plain text, readable by this account')
    if not dry:
      code, out = Run([gh, 'auth', 'setup-git', '--hostname', kHost])
      Report('git', 'credentials for github.com from gh' if code == 0
             else f'FAIL gh auth setup-git: {out[-300:]}')
      setup_failed = code != 0
    else:
      Report('git', 'would take credentials for github.com from gh')
      setup_failed = False
  else:
    setup_failed = False

  failed = setup_failed
  accounts = Accounts(gh)
  ours = [a for a in accounts if Same(a[0], account)]
  if ours and not dry and not ours[0][1]:
    code, out = Run([gh, 'auth', 'switch', '--hostname', kHost, '--user',
                     ours[0][0]])
    Report('switch', f'{account}: made active' if code == 0
           else f'FAIL gh auth switch: {out[-200:]}')
    failed |= code != 0
  others = [a for a in accounts if not Same(a[0], account)]
  for other, active, ok in others:
    state = ('active, ' if active else '') + ('ok' if ok else 'broken')
    if data['logout'] and ours and ours[0][2]:
      if not dry:
        code, out = Run([gh, 'auth', 'logout', '--hostname', kHost, '--user',
                         other])
        Report('logout', f'{other} ({state}): ' + (
            'logged out' if code == 0 else f'FAIL {out[-200:]}'))
      else:
        Report('logout', f'{other} ({state}): would be logged out')
    elif data['logout']:
      Report('other', f'{other} ({state}) kept: {account} is not logged in '
             'and working here, so nothing is logged out')
    else:
      Report('other', f'{other} ({state}) is also logged in (-x logs it out)')
  if (data['logout'] and ours and ours[0][2] and not dry
      and any(active for _, active, _ in others)):
    Run([gh, 'auth', 'switch', '--hostname', kHost, '--user', ours[0][0]])

  # Checks.
  code, out = Run([gh, 'api', 'user', '--jq', '.login'])
  if code == 0 and Same(out.strip(), account):
    Report('check', f'gh api user: {account}')
  else:
    Report('check', f'FAIL gh is not {account} '
           f'({out.strip()[:200] if out else "no answer"})')
    failed = True
  code, out = Run([gh, 'repo', 'view', repo, '--json', 'visibility', '--jq',
                   '.visibility'])
  if code == 0:
    Report('check', f'gh repo view {repo}: {out.strip().lower()}')
  else:
    Report('check', f'FAIL gh cannot see {repo}: {out[-200:]}')
    failed = True
  git = shutil.which('git')
  if git:
    code, out = Run([git, 'ls-remote', f'https://{kHost}/{repo}', 'HEAD'])
    if code == 0 and out:
      Report('check', f'git ls-remote https://{kHost}/{repo}: ok')
    else:
      Report('check', f'FAIL git cannot read {repo}: {out[-200:]}')
      failed = True
  else:
    Report('check', 'git not found; skipped')
  name = Run([git, 'config', '--global', 'user.name'])[1] if git else ''
  email = Run([git, 'config', '--global', 'user.email'])[1] if git else ''
  Report('identity', f'global git identity: {name or "-"} <{email or "-"}>'
         + (' (used for commits without -c user.name/user.email)'
            if name or email else ''))
  code, out = Run([gh, 'auth', 'status', '--hostname', kHost])
  for line in out.splitlines():
    if re.search(rf'account {re.escape(account)}\b', line, re.I):
      where = re.search(r'\(([^)]*)\)\s*$', line)
      if where:
        Report('storage', 'Windows Credential Manager / keyring'
               if where.group(1) == 'keyring' else
               f'{where.group(1)} (plain text, readable by this account)')
  return 1 if failed else 0


sys.exit(main())
