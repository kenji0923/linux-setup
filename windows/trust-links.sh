#!/usr/bin/env bash
# Make the folder links (junctions) of a Windows machine trusted, so that
# elevated programs can follow them. See trust_links.ps1 for why and what.
#
# Windows does not let elevated programs follow a junction that a program
# without elevation made ("untrusted mount point", error 448). An
# administrator's ssh session is elevated, so over ssh, and for the agents
# and tools run in it, such folders seem missing or fail, while they work on
# the desktop. scoop, run from the desktop, makes such junctions (its apps'
# current, a Python's site-packages and Scripts, ...). The fix is to make
# each again, with the same target, from an elevated session.
#
# Run it again after scoop installed or updated apps from the desktop, or
# update scoop apps over ssh (elevated) instead.
#
# Usage: trust-links.sh [-n] [[user@]host]
#   -n  Dry run: list the untrusted junctions and their targets.
#   The host must run Windows. Without a host, this machine, when it is
#   Windows (Git Bash, run elevated); on Linux there is nothing to do.

set -euo pipefail

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
source "${kScriptDir}/../lib/run-payload.sh"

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
readonly kHost="${1:-}"
if [[ -z "${kHost}" ]]; then
  case "$(uname -s)" in
    MINGW*|MSYS*|CYGWIN*) ;;
    *) echo "Untrusted junctions are a Windows matter; give a Windows host." >&2
       exit 1 ;;
  esac
elif ! ssh -o ConnectTimeout=10 "${kHost}" exit < /dev/null; then
  echo "Cannot reach ${kHost}." >&2
  exit 1
elif ! IsWindowsHost "${kHost}"; then
  echo "${kHost} is not Windows; there is nothing to do." >&2
  exit 1
fi

# The script goes in on stdin as one line of base64 (cmd limits the command
# line to 8191 characters); a short bootstrap given with -EncodedCommand reads
# and runs it, as in agent/rules/add-rules.sh. powershell.exe is used, as it
# lives in System32 and is reached through no junction.
readonly kBootstrap='$ProgressPreference = "SilentlyContinue"
$s = [Console]::In.ReadLine()
try {
  & ([ScriptBlock]::Create([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($s))))
} catch {
  [Console]::Error.WriteLine("Error: " + $_.ToString())
  exit 1
}'
{
  printf '$Dry = %s\n' "${dry}"
  cat "${kScriptDir}/trust_links.ps1"
} | { base64 -w 0; echo; } | {
  readonly encoded="$(printf '%s' "${kBootstrap}" | iconv -t UTF-16LE | base64 -w 0)"
  if [[ -n "${kHost}" ]]; then
    ssh -T -o ConnectTimeout=10 "${kHost}" \
      "powershell -NoProfile -NonInteractive -EncodedCommand ${encoded}"
  else
    powershell.exe -NoProfile -NonInteractive -EncodedCommand "${encoded}"
  fi
} | tr -d '\r'
