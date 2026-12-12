#!/usr/bin/env bash
# Install the shared skills and Claude Code plugins kept in agent/skills/repos
# for the login user, on this machine or on a remote host over ssh (Linux or
# Windows). Codex and OpenCode get the skills in ~/.agents/skills; Claude
# Code gets the plugins from a local marketplace named linux-setup, or, for a
# skill without a plugin, nothing yet. See bundle_skills.py for what counts
# as a skill or plugin and install_skills.py for what is done on the target.
#
# To add a skill, put its repository in repos/, for example with
#   git submodule add <url> agent/skills/repos/<name>
# and run this again on each machine.
#
# Usage: install-skills.sh [-n] [[user@]host]
#   -n  Dry run: show what would be done.

set -euo pipefail

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
source "${kScriptDir}/../../lib/run-payload.sh"

dry=0
while getopts "n" option; do
  case "${option}" in
    n) dry=1 ;;
    *) exit 1 ;;
  esac
done
shift $((OPTIND - 1))
if [[ $# -gt 1 ]]; then
  echo "Usage: $(basename "$0") [-n] [[user@]host]" >&2
  exit 1
fi

data="$(python3 "${kScriptDir}/bundle_skills.py" "${kScriptDir}/repos" "${dry}")"
RunPythonWithData "${kScriptDir}/install_skills.py" "${1:-}" "${data}"
