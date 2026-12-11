#!/usr/bin/env bash
# Measure CPU speed with the 7-Zip benchmark, single-thread and all threads,
# on this machine or on a remote host over ssh. Installs 7zip from EPEL if
# needed. sudo prompts for a password on the machine tested. The result is
# saved under results/ here. See cpu_bench.py.
#
# Usage: cpu-bench.sh [-p passes] [[user@]host]
#   -p  Benchmark passes per run. Default: 10.

set -euo pipefail

passes=10
while getopts "p:" option; do
  case "${option}" in
    p) passes="${OPTARG}" ;;
    *) exit 1 ;;
  esac
done
shift $((OPTIND - 1))
if [[ $# -gt 1 ]]; then
  echo "Usage: $(basename "$0") [-p passes] [[user@]host]" >&2
  exit 1
fi
readonly kHost="${1:-}"

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
source "${kScriptDir}/../lib/run-payload.sh"

readonly kName="cpu-bench-${kHost:-$(hostname -s)}-$(date +%Y%m%d-%H%M%S).txt"
readonly kResults="${kScriptDir}/results"
mkdir -p "${kResults}"

if [[ -z "${kHost}" ]]; then
  RunPayload "${kScriptDir}/cpu_bench.py" root "" \
    "${kResults}/${kName}" "${passes}"
  exit
fi

readonly kRemote="/var/tmp/${kName}"
RunPayload "${kScriptDir}/cpu_bench.py" root "${kHost}" \
  "${kRemote}" "${passes}"
scp -q "${kHost}:${kRemote}" "${kResults}/"
ssh "${kHost}" rm -f "${kRemote}"
echo "Copied to ${kResults}/${kName}"
