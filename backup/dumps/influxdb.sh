#!/usr/bin/env bash
# Makes a consistent copy of InfluxDB 2 for the backup with influx backup,
# which works while the database runs. The copy replaces the previous one in
# <directory>, which restic then backs up. Run by root as ExecStartPre of the
# backup (see apply_backup_linux.py), with the operator token in the
# environment, INFLUX_TOKEN, from the service's EnvironmentFile; it never
# goes on a command line.
#
# To restore: restic restore the directory, then
#   influx restore --full <directory>
#
# Usage: influxdb.sh <directory> [url]
#   url  default http://127.0.0.1:8086, or INFLUX_HOST

set -euo pipefail

readonly kDst="${1:?Usage: influxdb.sh <directory> [url]}"
readonly kUrl="${2:-${INFLUX_HOST:-http://127.0.0.1:8086}}"
[[ "${kDst}" == /?*/?* ]] || { echo "Give an absolute directory: ${kDst}" >&2; exit 1; }
[[ -n "${INFLUX_TOKEN:-}" ]] || { echo "INFLUX_TOKEN is not set" >&2; exit 1; }
command -v influx > /dev/null || { echo "influx not found: dnf install influxdb2-cli" >&2; exit 1; }

# Write the new copy next to the old one, then swap, so that a failed run
# leaves the previous copy in place.
readonly kNew="${kDst}.new"
readonly kOld="${kDst}.old"
rm -rf --one-file-system -- "${kNew}" "${kOld}"
mkdir -p "${kNew}"
influx backup --host "${kUrl}" "${kNew}" > /dev/null
if [[ -d "${kDst}" ]]; then
  mv -- "${kDst}" "${kOld}"
fi
mv -- "${kNew}" "${kDst}"
rm -rf --one-file-system -- "${kOld}"
echo "influx backup into ${kDst}: $(du -sh "${kDst}" | cut -f1)"
