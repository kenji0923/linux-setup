#!/usr/bin/env bash
# Add the rules in rules.md, on where AI coding agents put the files they
# make, to the user's global instruction files on this machine or on a
# remote host over ssh: ~/.claude/CLAUDE.md (Claude Code), ~/.codex/AGENTS.md
# (Codex) and, where OpenCode or Copilot CLI is set up,
# ~/.config/opencode/AGENTS.md and ~/.copilot/copilot-instructions.md. The
# rules go between marker lines, so running this again after editing rules.md
# replaces them; the rest of each file is kept. The remote host can run Linux
# or Windows (OpenSSH Server); the files of the ssh login user are changed.
#
# The rules are also copied to ~/.config/<name>/agent-rules.md. A file that is
# a symbolic link (into a dotfiles repository) is written through the link;
# commit or revert the change there.
#
# With -u, on Linux, the files of the users given are changed instead, with
# sudo: for each user, the change is made as that user (see add_rules.py), so
# their password is not needed and their files stay theirs.
#
# Usage: add-rules.sh [-n] [-c name] [-u user[,user...]] [[user@]host]
#   -n  Dry run: show which files would change.
#   -c  Name of the folder in ~/.config. Default: linux-setup
#   -u  Users whose files to change, on Linux, with sudo.

set -euo pipefail

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
source "${kScriptDir}/../../lib/run-payload.sh"

dry=0
users=""
name=linux-setup
while getopts "nc:u:" option; do
  case "${option}" in
    n) dry=1 ;;
    c) name="${OPTARG}" ;;
    u) users="${OPTARG}" ;;
    *) exit 1 ;;
  esac
done
shift $((OPTIND - 1))
if [[ $# -gt 1 || ! "${name}" =~ ^[A-Za-z0-9._-]+$ ]]; then
  echo "Usage: $(basename "$0") [-n] [-c name] [-u user[,user...]] [[user@]host]" >&2
  exit 1
fi
readonly kHost="${1:-}"
readonly kRules="$(base64 -w 0 "${kScriptDir}/rules.md")"

if [[ -n "${users}" ]]; then
  if [[ -n "${kHost}" ]] && IsWindowsHost "${kHost}"; then
    echo "-u is for Linux; on Windows, log in as the user." >&2
    exit 1
  fi
  RunPayload "${kScriptDir}/add_rules.py" root "${kHost}" "${kRules}" \
    "${dry}" "${name}" "${users}"
  exit
fi

if [[ -z "${kHost}" ]]; then
  RunPayload "${kScriptDir}/add_rules.py" user "" "${kRules}" "${dry}" "${name}"
  exit
fi

# cmd prints "Windows_NT $env:OS", PowerShell "%OS% Windows_NT" and a Unix
# shell "%OS% :OS".
os="$(ssh -o ConnectTimeout=10 "${kHost}" 'echo %OS% $env:OS' < /dev/null)"
if [[ "${os}" != *Windows_NT* ]]; then
  RunPayload "${kScriptDir}/add_rules.py" user "${kHost}" "${kRules}" "${dry}" \
    "${name}"
  exit
fi

# Windows: no sudo, so no terminal is needed. The script goes in on stdin as
# base64, because cmd limits the command line to 8191 characters; a short
# bootstrap given with -EncodedCommand reads and runs it. The script is one
# line, read with ReadLine: waiting for the end of the input instead can hang,
# as OpenSSH on Windows does not always pass it on. The bootstrap prints
# errors as plain text; left to PowerShell, they would come out as CLIXML.
readonly kBootstrap='$ProgressPreference = "SilentlyContinue"
$s = [Console]::In.ReadLine()
try {
  & ([ScriptBlock]::Create([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($s))))
} catch {
  [Console]::Error.WriteLine("Error: " + $_.ToString())
  exit 1
}'
{
  printf '$Rules = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String("%s"))\n' "${kRules}"
  printf '$Dry = %s\n' "${dry}"
  printf '$Name = "%s"\n' "${name}"
  cat "${kScriptDir}/add_rules.ps1"
} | { base64 -w 0; echo; } | ssh -T -o ConnectTimeout=10 "${kHost}" \
  "powershell -NoProfile -NonInteractive -EncodedCommand $(printf '%s' "${kBootstrap}" | iconv -t UTF-16LE | base64 -w 0)" |
  tr -d '\r'
