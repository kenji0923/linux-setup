#!/usr/bin/env bash
# Disable suspend/hibernate on a remote Linux host by masking the systemd
# sleep targets. sudo on the remote host will prompt for a password.
#
# Usage: disable-sleep.sh [user@]host
# Undo:  ssh -t [user@]host sudo systemctl unmask sleep.target suspend.target \
#            hibernate.target hybrid-sleep.target

set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "Usage: $(basename "$0") [user@]host" >&2
  exit 1
fi

readonly kTarget="$1"
readonly kUnits="sleep.target suspend.target hibernate.target hybrid-sleep.target"

ssh -t -x -o ConnectTimeout=10 -o ServerAliveInterval=5 -o ServerAliveCountMax=3 "${kTarget}" "sudo systemctl mask ${kUnits} && systemctl is-enabled ${kUnits}; true"
