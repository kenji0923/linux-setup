"""Adds the rules in agent/rules.md to the user's global instruction files
of AI coding agents. Runs as the login user on the target; sent by
add-rules.sh, which passes the rules as base64.

The rules go between two marker lines, so running this again replaces them
in place. Everything else in the files is left as it is. The rules are also
written to ~/.config/<name>/agent-rules.md, the copy that a dotfiles
repository can import.

A file that is a symbolic link, as in a dotfiles repository, is written
through the link; whether to commit or revert the change is up to that
repository.

When ~/.claude/CLAUDE.md imports AGENTS.md (a line "@AGENTS.md"), Claude
Code reads ~/.claude/AGENTS.md as well, so the rules go there instead and
are removed from CLAUDE.md; otherwise Claude Code would read them twice.

Given users, it runs as root (Linux) and does this for each of them: it
switches to the user (uid, gid and groups) before touching any file, so the
files it makes belong to the user, and through a symbolic link it can write
only what the user could write.

Usage: add_rules.py <rules-base64> <dry: 0|1> <name> [user,user,...]
"""

import base64
import os
import sys

kBegin = '<!-- linux-setup:file-placement begin -->'
kEnd = '<!-- linux-setup:file-placement end -->'

# (agent, directory under home, file, create the directory if missing)
kTargets = (
    ('Claude Code', '.claude', 'CLAUDE.md', True),
    ('Codex', '.codex', 'AGENTS.md', True),
    ('OpenCode', '.config/opencode', 'AGENTS.md', False),
    ('Copilot CLI', '.copilot', 'copilot-instructions.md', False),
)


def Remove(text):
  """Returns text without the rules between the markers."""
  begin = text.find(kBegin)
  end = text.find(kEnd)
  if begin < 0 or end < begin:
    return text
  rest = text[end + len(kEnd):]
  if rest.startswith('\n'):
    rest = rest[1:]
  head = text[:begin]
  if head.endswith('\n\n'):
    head = head[:-1]
  return head + rest


def ImportsAgents(path):
  """Whether the Claude Code file at path imports AGENTS.md next to it."""
  if not os.path.exists(path):
    return False
  with open(path, encoding='utf-8') as f:
    return any(line.strip() in ('@AGENTS.md', '@./AGENTS.md') for line in f)


def Write(label, path, new, text, what, dry):
  if new == text:
    print(f'{label}: unchanged')
    return
  if not dry:
    with open(path, 'w', encoding='utf-8') as f:
      f.write(new)
  print(f'{label}: {"would be " if dry else ""}{what}')


def Merge(text, rules):
  """Returns text with the rules between the markers, and what was done."""
  block = f'{kBegin}\n{rules.rstrip()}\n{kEnd}\n'
  begin = text.find(kBegin)
  end = text.find(kEnd)
  if begin >= 0 and end > begin:
    rest = text[end + len(kEnd):]
    if rest.startswith('\n'):
      rest = rest[1:]
    return text[:begin] + block + rest, 'updated'
  if not text:
    return block, 'created'
  if not text.endswith('\n'):
    text += '\n'
  return text + '\n' + block, 'added'


def Apply(rules, dry, home, name):
  config = os.path.join(home, '.config', name)
  copy = os.path.join(config, 'agent-rules.md')
  text = ''
  if os.path.exists(copy):
    with open(copy, encoding='utf-8') as f:
      text = f.read()
  if not dry:
    os.makedirs(config, exist_ok=True)
  Write(f'{"copy":12} {copy}', copy, rules.rstrip() + '\n', text,
        'created' if not text else 'updated', dry)
  done = set()
  for agent, directory, name, create in kTargets:
    directory = os.path.join(home, directory)
    path = os.path.join(directory, name)
    if agent == 'Claude Code' and ImportsAgents(path):
      with open(path, encoding='utf-8') as f:
        text = f.read()
      cleared = Remove(text)
      if cleared == text:
        print(f'{agent:12} {path}: imports AGENTS.md, the rules go there')
      else:
        Write(f'{agent:12} {path}', path, cleared, text,
              'cleared (it imports AGENTS.md, the rules go there)', dry)
      path = os.path.join(directory, 'AGENTS.md')
    label = f'{agent:12} {path}'
    if not os.path.isdir(directory):
      if not create:
        print(f'{label}: skipped, {agent} is not set up')
        continue
      if not dry:
        os.makedirs(directory)
    real = os.path.realpath(path)
    if real in done:
      print(f'{label}: same file as above')
      continue
    done.add(real)
    text = ''
    if os.path.exists(path):
      with open(path, encoding='utf-8') as f:
        text = f.read()
    new, what = Merge(text, rules)
    Write(label, path, new, text, what, dry)


def ApplyAs(user, rules, dry, name):
  """Runs Apply() as another user, in a child process. Returns success."""
  import pwd
  try:
    entry = pwd.getpwnam(user)
  except KeyError:
    print(f'{user}: no such user, skipped')
    return False
  if not os.path.isdir(entry.pw_dir):
    print(f'{user}: no home directory {entry.pw_dir}, skipped')
    return False
  print(f'== {user}', flush=True)
  pid = os.fork()
  if pid == 0:
    code = 1
    try:
      os.setgroups(os.getgrouplist(user, entry.pw_gid))
      os.setgid(entry.pw_gid)
      os.setuid(entry.pw_uid)
      os.environ['HOME'] = entry.pw_dir
      os.umask(0o022)
      Apply(rules, dry, entry.pw_dir, name)
      code = 0
    except Exception as error:
      print(f'{user}: failed: {error}')
    finally:
      sys.stdout.flush()
      os._exit(code)
  _, status = os.waitpid(pid, 0)
  return status == 0


def main():
  rules = base64.b64decode(sys.argv[1]).decode()
  dry = sys.argv[2] == '1'
  name = sys.argv[3]
  users = [u for u in (sys.argv[4] if len(sys.argv) > 4 else '').split(',')
           if u]
  if not users:
    Apply(rules, dry, os.path.expanduser('~'), name)
    return
  if os.geteuid() != 0:
    sys.exit('Giving users needs root.')
  results = [ApplyAs(user, rules, dry, name) for user in users]
  if not all(results):
    sys.exit(1)


main()
