#!/usr/bin/env bash
# For testing the firewall: listen on every port that firewalld opens but no
# program uses, on this machine or on a remote host over ssh, until Ctrl-C.
# See listen-open-ports.py. sudo prompts for a password on the machine tested.
#
# Usage: listen-open-ports.sh              # this machine
#        listen-open-ports.sh [user@]host  # remote host over ssh

set -euo pipefail

if [[ $# -gt 1 ]]; then
  echo "Usage: $(basename "$0") [[user@]host]" >&2
  exit 1
fi

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
# The program is sent as base64 so that the remote host needs no copy of it.
readonly kCommand="sudo python3 -I -c \"\$(echo $(base64 -w 0 "${kScriptDir}/listen-open-ports.py") | base64 -d)\""

if [[ $# -eq 1 ]]; then
  ssh -t -x -o ConnectTimeout=10 "$1" "${kCommand}"
else
  bash -c "${kCommand}"
fi
