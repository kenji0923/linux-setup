#!/usr/bin/env bash
# Set up a daily restic backup with vss-restic-backup (the submodule
# backup/vss-restic-backup) on a Windows machine, over ssh as an
# administrator, or on a Linux machine, as root with systemd timers. The
# settings are private: private/backup/defaults.yaml and
# private/backup/<host>.yaml. The repository password (and the rclone
# remote of an rclone: repository) are copied from gen0, which already runs
# backups. For sftp: repositories, such as those on FASRC, the machine gets
# an ssh key of its own; the first run stops at the repository check and
# prints the line to add to authorized_keys on the server. See
# render_backup.py for the settings, apply_backup.py (Windows) and
# apply_backup_linux.py for what is done on the machine.
#
# On Linux, the data with the password goes over ssh's stdin into a file
# that only the login user can read; the root step, run with sudo, reads it
# and deletes it. The password never shows in a command line.
#
# Usage: deploy-backup.sh [-n] [-p] <[user@]host>
#   <host>  The machine, also the name of its settings file. This machine is
#           set up without ssh.
#   -n  Dry run: show what would be done.
#   -p  Print the profile that the settings give, and stop.

set -euo pipefail

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
readonly kRepo="$(cd "${kScriptDir}/.." && pwd)"
readonly kConfigDir="${kRepo}/private/backup"
readonly kRunnerDir="${kScriptDir}/vss-restic-backup"
source "${kRepo}/lib/run-payload.sh"

dry=0
print=0
while getopts "np" option; do
  case "${option}" in
    n) dry=1 ;;
    p) print=1 ;;
    *) exit 1 ;;
  esac
done
shift $((OPTIND - 1))
if [[ $# -ne 1 ]]; then
  echo "Usage: $(basename "$0") [-n] [-p] <host>" >&2
  exit 1
fi
readonly kHost="$1"
readonly kName="${kHost#*@}"

for file in "${kConfigDir}/defaults.yaml" "${kConfigDir}/${kName}.yaml" \
    "${kRunnerDir}/backup.py"; do
  if [[ ! -f "${file}" ]]; then
    echo "No ${file}. Run git submodule update --init?" >&2
    exit 1
  fi
done

# This machine itself is set up without ssh: the host's address, as ssh
# would reach it, is one of this machine's.
target="${kHost}"
address="$(getent ahostsv4 "$(ssh -G "${kHost}" < /dev/null 2> /dev/null |
  awk '$1 == "hostname" { print $2 }')" | awk 'NR == 1 { print $1 }')"
if [[ "${kName}" == localhost ||
      ( -n "${address}" && " $(hostname -I) " == *" ${address} "* ) ]]; then
  target=""
fi
if [[ -n "${target}" ]] && IsWindowsHost "${target}"; then
  system=windows
else
  system=linux
fi
render=(python3 "${kScriptDir}/render_backup.py" "${kConfigDir}/defaults.yaml"
        "${kConfigDir}/${kName}.yaml" "${kName}" "${kRunnerDir}" "${dry}"
        "${system}")
if [[ "${print}" == 1 ]]; then
  "${render[@]}" --print
  exit
fi
data="$("${render[@]}")"
if [[ "${system}" == windows ]]; then
  RunPythonWithData "${kScriptDir}/apply_backup.py" "${target}" "${data}"
  exit
fi

# Linux: the data goes into a file that only the login user can read.
readonly kMakeFile='umask 077; mktemp -p "${XDG_RUNTIME_DIR:-/tmp}" deploy-backup.XXXXXX'
if [[ -n "${target}" ]]; then
  file="$(ssh -T -o ConnectTimeout=10 "${target}" "${kMakeFile}" < /dev/null)"
  printf '%s\n' "${data}" |
    ssh -T -o ConnectTimeout=10 "${target}" "cat > $(printf '%q' "${file}")"
  trap 'ssh -T -o ConnectTimeout=10 "${target}" "rm -f $(printf "%q" "${file}")" < /dev/null' EXIT
else
  file="$(bash -c "${kMakeFile}")"
  printf '%s\n' "${data}" > "${file}"
  trap 'rm -f "${file}"' EXIT
fi
RunPayload "${kScriptDir}/apply_backup_linux.py" root "${target}" "${file}"
