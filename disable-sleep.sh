#!/usr/bin/env bash
# Disable suspend/hibernate by masking the systemd sleep targets, on this
# machine or on a remote host over ssh. sudo prompts for a password on the
# machine being changed.
#
# Usage: disable-sleep.sh              # this machine
#        disable-sleep.sh [user@]host  # remote host over ssh
# Undo:  sudo systemctl unmask sleep.target suspend.target hibernate.target \
#            hybrid-sleep.target

set -euo pipefail

if [[ $# -gt 1 ]]; then
  echo "Usage: $(basename "$0") [[user@]host]" >&2
  exit 1
fi

readonly kUnits="sleep.target suspend.target hibernate.target hybrid-sleep.target"
readonly kCommand="sudo systemctl mask ${kUnits} && systemctl is-enabled ${kUnits}; true"

if [[ $# -eq 1 ]]; then
  ssh -t -x -o ConnectTimeout=10 -o ServerAliveInterval=5 \
    -o ServerAliveCountMax=3 "$1" "${kCommand}"
else
  bash -c "${kCommand}"
fi
