#!/usr/bin/env bash
# Set up a daily restic backup with vss-restic-backup (the submodule
# backup/vss-restic-backup) on a Windows machine, over ssh as an
# administrator. The settings are private: private/backup/defaults.yaml and
# private/backup/<host>.yaml. The repository password and the rclone remote
# are copied from gen0, which already runs backups. See render_backup.py
# for the settings and apply_backup.py for what is done on the machine.
#
# Usage: deploy-backup.sh [-n] [-p] <host>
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

render=(python3 "${kScriptDir}/render_backup.py" "${kConfigDir}/defaults.yaml"
        "${kConfigDir}/${kName}.yaml" "${kName}" "${kRunnerDir}" "${dry}")
if [[ "${print}" == 1 ]]; then
  "${render[@]}" --print
  exit
fi
if ! IsWindowsHost "${kHost}"; then
  echo "${kHost} is not a Windows machine." >&2
  exit 1
fi
data="$("${render[@]}")"
RunPythonWithData "${kScriptDir}/apply_backup.py" "${kHost}" "${data}"
