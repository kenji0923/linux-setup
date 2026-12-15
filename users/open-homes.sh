#!/usr/bin/env bash
# Let all users of a machine read the home directories of the given users,
# while secrets stay private. On this machine or on a remote host over ssh;
# sudo prompts for a password there.
#
# What changes, for each user:
#   - The home directory: its group and others may enter and list it (r-x;
#     an ACL on it is kept).
#   - Where people keep their files (work, Documents, ...: every path without
#     a dot file or directory in it): the group and others may read every
#     file and enter every directory, also those that were 600 or 700.
#   - Below dot files and directories (.config, .local, .git, .secret_token),
#     where programs write, others get only what the group has: what the
#     program made owner-only (600, 700: ssh keys, tokens, browser cookies,
#     NSS keys) stays so.
#   - Known places of secrets are closed to others whatever their mode: ~/.ssh,
#     ~/.gnupg, ~/.config/{rclone,gh,restic-backup,containers}, keyrings,
#     browsers, ~/.claude, ~/.codex, ~/.cache, shell histories, vim undo and
#     backup files, ... Files named like secrets (.env, *.key, *.pw,
#     *secret*, *token*, key4.db, Cookies, ...) are never opened and are
#     closed to others, wherever they are. The owner and the group keep their
#     access. See kPrivate and kPrivateNames in open-homes-apply.sh.
#   - Mounts below the home are left alone. Nothing becomes writable.
# New files: the umask (022 by default) lets the group and others read them;
# the script reports users whose startup files set a stricter one. It sets
# HOME_MODE 0755 in /etc/login.defs, so that homes of new users are open too.
# Programs that create files as 600 are not affected by the umask: run the
# script again now and then.
#
# Usage: open-homes.sh [-n] [-u user[,user...]] [[user@]host]
#   -n  Dry run: show what would change (sudo still asks, to read the homes).
#   -u  The users. Default: kshu,FanLabAdmin,jinyue,huaxu
#
# Examples:
#   open-homes.sh -n linux0
#   open-homes.sh linux0
#   open-homes.sh -u kshu,FanLabAdmin,jinyue linux1

set -euo pipefail

Usage() {
  sed -n 's/^# Usage: //p' "$0" >&2
  exit 1
}

users="kshu,FanLabAdmin,jinyue,huaxu"
args=()
while getopts 'nu:' opt; do
  case "${opt}" in
    n) args+=(-n) ;;
    u) users="${OPTARG}" ;;
    *) Usage ;;
  esac
done
shift $((OPTIND - 1))
[[ $# -le 1 ]] || Usage

IFS=, read -r -a list <<< "${users}"
readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
source "${kScriptDir}/../lib/run-payload.sh"
RunPayload "${kScriptDir}/open-homes-apply.sh" root "${1:-}" "${args[@]}" "${list[@]}"
