#!/usr/bin/env bash
# Measure the sequential and random read/write speed of a drive with fio,
# CrystalDiskMark style, on this machine or on a remote host over ssh.
# Installs fio if needed. sudo prompts for a password on the machine tested.
# The fio results are saved under results/ here. See ssd_speed.py.
#
# Usage: ssd-speed.sh [-d directory] [-s size] [-t seconds] [[user@]host]
#   -d  Directory on the drive to test. Default: /var/tmp on the target.
#   -s  Size of the test file. Default: 4G.
#   -t  Seconds per test (8 tests). Default: 20.

set -euo pipefail

directory="/var/tmp"
size="4G"
seconds=20
while getopts "d:s:t:" option; do
  case "${option}" in
    d) directory="${OPTARG}" ;;
    s) size="${OPTARG}" ;;
    t) seconds="${OPTARG}" ;;
    *) exit 1 ;;
  esac
done
shift $((OPTIND - 1))
if [[ $# -gt 1 ]]; then
  echo "Usage: $(basename "$0") [-d directory] [-s size] [-t seconds]" \
       "[[user@]host]" >&2
  exit 1
fi
readonly kHost="${1:-}"

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
source "${kScriptDir}/../lib/run-payload.sh"

readonly kName="ssd-speed-${kHost:-$(hostname -s)}-$(date +%Y%m%d-%H%M%S).json"
readonly kResults="${kScriptDir}/results"
mkdir -p "${kResults}"

if [[ -z "${kHost}" ]]; then
  RunPayload "${kScriptDir}/ssd_speed.py" root "" \
    "${kResults}/${kName}" "${directory}" "${size}" "${seconds}"
  exit
fi

readonly kRemote="/var/tmp/${kName}"
RunPayload "${kScriptDir}/ssd_speed.py" root "${kHost}" \
  "${kRemote}" "${directory}" "${size}" "${seconds}"
scp -q "${kHost}:${kRemote}" "${kResults}/"
ssh "${kHost}" rm -f "${kRemote}"
echo "Copied to ${kResults}/${kName}"
