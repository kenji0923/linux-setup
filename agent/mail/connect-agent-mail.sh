#!/usr/bin/env bash
# Connect the login user's coding agents (Claude Code, Codex, OpenCode) to
# the lab's Agent Mail server on LaserLabLinux0, on this machine or on a
# remote host over ssh (Linux or Windows). Stores the shared token in the
# user's environment and registers the server as the MCP server agent-mail.
# See connect_agent_mail.py for the files it changes. The notifier skill and
# plugin come from agent/skills/install-skills.sh.
#
# The token is read from the server's agent-mail.env, directly when this
# machine is the server and the file is readable, otherwise over ssh from
# linux0 (see -s). It goes to the target on stdin, never on a command line.
#
# Usage: connect-agent-mail.sh [-n] [-u url] [-s [user@]server] [[user@]host]
#   -n  Dry run: show what would be done.
#   -u  The MCP URL. Default: the lab address http://192.168.1.5:8765/mcp/.
#       Clients on the campus subnet use http://140.247.108.25:8765/mcp/.
#   -s  Where to read the token over ssh, as an account that can read it
#       (FanLabAdmin or a member of its group). Default: linux0, as in the
#       ssh config. On a machine without that alias, for example
#       -s <you>@192.168.1.5 (campus: <you>@140.247.108.25).

set -euo pipefail

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
source "${kScriptDir}/../../lib/run-payload.sh"
readonly kTokenFile=/home/FanLabAdmin/.config/containers/systemd/agent-mail.env

dry=0
url=http://192.168.1.5:8765/mcp/
server=linux0
while getopts "nu:s:" option; do
  case "${option}" in
    n) dry=1 ;;
    u) url="${OPTARG}" ;;
    s) server="${OPTARG}" ;;
    *) exit 1 ;;
  esac
done
shift $((OPTIND - 1))
if [[ $# -gt 1 ]]; then
  echo "Usage: $(basename "$0") [-n] [-u url] [-s [user@]server] [[user@]host]" >&2
  exit 1
fi

if [[ -r "${kTokenFile}" ]]; then
  line="$(grep -m1 '^HTTP_BEARER_TOKEN=' "${kTokenFile}" || true)"
else
  line="$(ssh -o ConnectTimeout=10 "${server}" \
    "grep -m1 '^HTTP_BEARER_TOKEN=' ${kTokenFile}" < /dev/null || true)"
fi
if [[ ! "${line}" =~ ^HTTP_BEARER_TOKEN=[[:xdigit:]]{64}$ ]]; then
  echo "Could not read the token from ${kTokenFile}." >&2
  exit 1
fi

# The token goes to Python on stdin, so it shows in no command line.
data="$(printf '%s' "${line#*=}" | python3 -c '
import base64, json, sys
print(base64.b64encode(json.dumps({"token": sys.stdin.read(),
    "url": sys.argv[1], "dry": sys.argv[2] == "1"}).encode()).decode())
' "${url}" "${dry}")"
unset line
RunPythonWithData "${kScriptDir}/connect_agent_mail.py" "${1:-}" "${data}"
