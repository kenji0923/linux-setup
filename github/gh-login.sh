#!/usr/bin/env bash
# Log the GitHub CLI (gh) of the shared lab account in with the lab's GitHub
# account, on this machine or on remote hosts over ssh (Linux or Windows),
# make it git's credentials for github.com, and check that it works: the
# account, gh's view of a private repository of FanHarvard, and git
# ls-remote over https. See gh_login.py for what is done on each target.
#
# The token is typed in by hand, once, and goes to the targets on ssh's
# stdin: it is never in a command line, a file or the output. Before it is
# sent anywhere, this script asks GitHub whose token it is.
#
# Usage: gh-login.sh [-n] [-c] [-x] [-i] [-a account] [-r owner/repo]
#                    [[user@]host ...]
#   -n  Dry run: show what would be done (the token is still checked).
#   -c  Only check; no token is asked for.
#   -x  Log out the other github.com accounts of gh on the targets.
#   -i  Install gh with scoop where it is missing (Windows).
#   -a  The lab account. Default: fan-harvard
#   -r  Private repository to check. Default: FanHarvard/fasrc-environment
#   With no host, this machine; the shared lab PCs are, for example,
#     gen0 gen1 micro0 micro1 micro2   (ssh as FanLabAdmin)

set -euo pipefail

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
source "${kScriptDir}/../lib/run-payload.sh"

dry=0
check_only=0
logout=0
install=0
account=fan-harvard
repo=FanHarvard/fasrc-environment
while getopts "ncxia:r:" option; do
  case "${option}" in
    n) dry=1 ;;
    c) check_only=1 ;;
    x) logout=1 ;;
    i) install=1 ;;
    a) account="${OPTARG}" ;;
    r) repo="${OPTARG}" ;;
    *) exit 1 ;;
  esac
done
shift $((OPTIND - 1))
hosts=("$@")
if [[ ${#hosts[@]} -eq 0 ]]; then
  hosts=("")
fi

token=""
if [[ ${check_only} -eq 0 ]]; then
  if [[ ! -r /dev/tty ]]; then
    echo "The token is typed in on a terminal; run this in one (or use -c)." >&2
    exit 1
  fi
  read -rsp "Token of GitHub account ${account} (input hidden): " token \
    < /dev/tty
  echo > /dev/tty
  token="${token//[[:space:]]/}"
  if [[ -z "${token}" ]]; then
    echo "No token given." >&2
    exit 1
  fi
  # Ask GitHub whose token it is; the token goes in on stdin, not in argv.
  owner="$(printf '%s' "${token}" | python3 -I -c '
import json, sys, urllib.request
request = urllib.request.Request("https://api.github.com/user", headers={
    "Authorization": "token " + sys.stdin.read().strip(),
    "Accept": "application/vnd.github+json"})
try:
  with urllib.request.urlopen(request, timeout=20) as answer:
    print(json.load(answer)["login"])
except Exception as error:
  print("error: " + str(error).splitlines()[0])
')"
  if [[ "${owner}" != "${account}" ]]; then
    echo "This token is not one of ${account} (GitHub says: ${owner})." >&2
    exit 1
  fi
  echo "Token of ${account}: ok"
fi

data="$(TOKEN="${token}" python3 -I -c '
import base64, json, os, sys
print(base64.b64encode(json.dumps({
    "token": os.environ["TOKEN"], "account": sys.argv[1], "repo": sys.argv[2],
    "logout": sys.argv[3] == "1", "install": sys.argv[4] == "1",
    "dry": sys.argv[5] == "1"}).encode()).decode())
' "${account}" "${repo}" "${logout}" "${install}" "${dry}")"
unset token

status=0
for host in "${hosts[@]}"; do
  echo "######## ${host:-this machine}"
  if ! RunPythonWithData "${kScriptDir}/gh_login.py" "${host}" "${data}"; then
    status=1
  fi
done
exit "${status}"
