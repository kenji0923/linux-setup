#!/usr/bin/env bash
# Lay out a lab data disk (such as /mnt/LaserLabData2) so that its top level
# stays tidy: only root can add or remove entries there, and each person
# keeps their files in <disk>/personal/<user>, which they own. On this
# machine or on a remote host over ssh; sudo prompts for a password there.
#
# What changes:
#   - <disk> becomes root:root 0755 (it was often 0777). Entries already at
#     the top stay as they are; their owners keep writing inside them.
#   - <disk>/personal becomes root:root 0755.
#   - For each user: <disk>/personal/<user> is created (owner the user, 0755)
#     if missing. An existing folder there is left alone.
#   - A folder <disk>/<user> that the user owns is moved to
#     <disk>/personal/<user> (a rename on the same disk: instant, nothing is
#     copied, running programs keep their open files) and replaced by the
#     symbolic link <disk>/<user> -> personal/<user>, so that old paths keep
#     working. If both exist, the user is skipped: merge them by hand.
#
# Usage: personal-dirs.sh [-n] [-u user[,user...]] <disk> [[user@]host]
#   -n  Dry run: show what would change.
#   -u  The users. Default: kshu,FanLabAdmin,jinyue,huaxu
#
# Examples:
#   personal-dirs.sh -n /mnt/LaserLabData2
#   personal-dirs.sh /mnt/LaserLabData3 linux2

set -euo pipefail

Usage() {
  sed -n 's/^# Usage: //p' "$0" >&2
  exit 1
}

users="kshu,FanLabAdmin,jinyue,huaxu"
dry=0
while getopts 'nu:' opt; do
  case "${opt}" in
    n) dry=1 ;;
    u) users="${OPTARG}" ;;
    *) Usage ;;
  esac
done
shift $((OPTIND - 1))
[[ $# -ge 1 && $# -le 2 ]] || Usage

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
source "${kScriptDir}/../lib/run-payload.sh"
RunPayload "${kScriptDir}/personal_dirs_apply.py" root "${2:-}" \
  "${dry}" "$1" "${users}"
