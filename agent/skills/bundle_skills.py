#!/usr/bin/env python3
"""Packs the skills and Claude Code plugins in agent/skills/repos for
install-skills.sh. Runs on this machine.

Each directory in repos/ is a git submodule or a plain directory. One with
.claude-plugin/plugin.json is a Claude Code plugin; its skills/<name>/ are
also given to the other agents. One with skills/<name>/SKILL.md, or with a
SKILL.md of its own, provides skills. Anything else, such as a server, is
left out.

Prints one line: base64 of JSON with the archive (tar.gz, base64), the plugin
and skill names and the dry-run flag. The archive holds
  marketplace/.claude-plugin/marketplace.json  a Claude Code marketplace
  marketplace/plugins/<plugin>/                listing the plugins
  skills/<skill>/

Usage: bundle_skills.py <repos-dir> <dry: 0|1>
"""

import base64
import io
import json
import os
import sys
import tarfile

kMarketplace = 'linux-setup'
kSkip = {'.git', '.github', 'tests', '__pycache__', '.agents', '.claude'}


def main():
  repos = sys.argv[1]
  dry = sys.argv[2] == '1'
  plugins = []
  skills = {}
  buffer = io.BytesIO()
  with tarfile.open(fileobj=buffer, mode='w:gz') as tar:

    def Add(source, target):
      def Filter(info):
        inside = info.name[len(target):].split('/')
        return None if kSkip.intersection(inside) else info
      tar.add(source, target, filter=Filter)

    for repo in sorted(os.listdir(repos)):
      path = os.path.join(repos, repo)
      if not os.path.isdir(path) or repo.startswith('.'):
        continue
      if not os.listdir(path):
        print(f'{repo}: empty; run git submodule update --init',
              file=sys.stderr)
        continue
      manifest = os.path.join(path, '.claude-plugin', 'plugin.json')
      if os.path.exists(manifest):
        with open(manifest) as f:
          plugin = json.load(f)
        name = plugin['name']
        Add(path, f'marketplace/plugins/{name}')
        plugins.append({'name': name, 'source': f'./plugins/{name}',
                        'description': plugin.get('description', '')})
      found = []
      if os.path.exists(os.path.join(path, 'SKILL.md')):
        found.append((repo, path))
      skill_root = os.path.join(path, 'skills')
      if os.path.isdir(skill_root):
        for skill in sorted(os.listdir(skill_root)):
          if os.path.exists(os.path.join(skill_root, skill, 'SKILL.md')):
            found.append((skill, os.path.join(skill_root, skill)))
      for skill, skill_path in found:
        if skill in skills:
          sys.exit(f'Skill {skill} is in both {skills[skill]} and {repo}.')
        skills[skill] = repo
        Add(skill_path, f'skills/{skill}')
      if not found and not os.path.exists(manifest):
        print(f'{repo}: no skill or plugin, left out', file=sys.stderr)

    catalog = json.dumps({'name': kMarketplace,
                          'owner': {'name': 'linux-setup'},
                          'plugins': plugins}, indent=2).encode()
    info = tarfile.TarInfo('marketplace/.claude-plugin/marketplace.json')
    info.size = len(catalog)
    info.mode = 0o644
    tar.addfile(info, io.BytesIO(catalog))

  data = {'archive': base64.b64encode(buffer.getvalue()).decode(),
          'marketplace': kMarketplace,
          'plugins': [p['name'] for p in plugins],
          'skills': sorted(skills), 'dry': dry}
  print(base64.b64encode(json.dumps(data).encode()).decode())


main()
