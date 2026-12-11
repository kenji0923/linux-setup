#!/usr/bin/env bash
# Load every CPU core until the temperature settles and log temperature,
# clock and package power, to check that the cooler keeps up. Runs on this
# machine or on a remote host over ssh; installs stress-ng if needed. sudo
# prompts for a password on the machine tested. The CSV log and a summary
# are saved under results/ here. See cpu_thermal.py.
#
# Usage: cpu-thermal.sh [-m load_minutes] [-i idle_seconds] [-c cool_seconds]
#                       [[user@]host]
#   Defaults: 20 minutes of load, 60 s idle before, 120 s cool-down after.

set -euo pipefail

load_minutes=20
idle_seconds=60
cool_seconds=120
while getopts "m:i:c:" option; do
  case "${option}" in
    m) load_minutes="${OPTARG}" ;;
    i) idle_seconds="${OPTARG}" ;;
    c) cool_seconds="${OPTARG}" ;;
    *) exit 1 ;;
  esac
done
shift $((OPTIND - 1))
if [[ $# -gt 1 ]]; then
  echo "Usage: $(basename "$0") [-m load_minutes] [-i idle_seconds]" \
       "[-c cool_seconds] [[user@]host]" >&2
  exit 1
fi
readonly kHost="${1:-}"

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
source "${kScriptDir}/../lib/run-payload.sh"

readonly kName="cpu-thermal-${kHost:-$(hostname -s)}-$(date +%Y%m%d-%H%M%S)"
readonly kResults="${kScriptDir}/results"
mkdir -p "${kResults}"

if [[ -z "${kHost}" ]]; then
  RunPayload "${kScriptDir}/cpu_thermal.py" root "" \
    "${kResults}/${kName}.csv" "${load_minutes}" "${idle_seconds}" \
    "${cool_seconds}"
  exit
fi

# On a remote host, log to /var/tmp and fetch the results afterwards, also
# after Ctrl-C.
readonly kRemote="/var/tmp/${kName}"
status=0
RunPayload "${kScriptDir}/cpu_thermal.py" root "${kHost}" \
  "${kRemote}.csv" "${load_minutes}" "${idle_seconds}" "${cool_seconds}" ||
  status=$?
if scp -q "${kHost}:${kRemote}.csv" "${kHost}:${kRemote}.txt" "${kResults}/"; then
  ssh "${kHost}" rm -f "${kRemote}.csv" "${kRemote}.txt"
  echo "Copied to ${kResults}/${kName}.csv and .txt"
fi
exit "${status}"
