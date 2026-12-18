#!/usr/bin/env bash
# Let every user log in to a Linux machine over Remote Desktop (RDP) with
# GNOME's Remote Login, on this machine or on a remote host over ssh; sudo
# prompts for a password there.
#
# GNOME Remote Desktop runs as a system service on port 3389. A client
# (Windows' Remote Desktop Connection, Remmina, ...) first gives the shared
# RDP user name and password of the machine, then sees the login screen,
# where each user logs in with their own Linux account and gets a desktop
# of their own. A user who is logged in at the machine's screen cannot log
# in remotely at the same time.
#
# What it does: installs gnome-remote-desktop, makes a self-signed TLS
# certificate (10 years) if there is none, sets the shared credentials when
# none are set (asked for on the terminal; never shown or logged), hides
# the shutdown and restart buttons and the user list of the login screen
# (anyone with the shared credentials sees it), enables
# RDP and the service, and opens RDP (rdp-full, as firewalld/open-ports.sh
# does, or rdp) in firewalld's default zone unless it is open already.
#
# Usage: remote-login.sh [-n] [-c] [[user@]host]
#   -n  Dry run: show what would change.
#   -c  Set new shared credentials even if some are set.
#
# Example:
#   remote-login.sh -n linux2
#   remote-login.sh linux2

set -euo pipefail

Usage() {
  sed -n 's/^# Usage: //p' "$0" >&2
  exit 1
}

dry=0
renew=0
while getopts 'nc' opt; do
  case "${opt}" in
    n) dry=1 ;;
    c) renew=1 ;;
    *) Usage ;;
  esac
done
shift $((OPTIND - 1))
[[ $# -le 1 ]] || Usage

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
source "${kScriptDir}/../lib/run-payload.sh"
RunPayload "${kScriptDir}/remote-login-apply.sh" root "${1:-}" "${dry}" "${renew}"
