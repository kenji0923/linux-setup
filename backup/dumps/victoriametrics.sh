#!/usr/bin/env bash
# Makes a consistent copy of VictoriaMetrics for the backup: a snapshot of
# the running database, copied with vmbackup into a directory that restic
# then backs up. vmbackup copies only what changed since the last run. Run
# by root as ExecStartPre of the backup (see apply_backup_linux.py).
#
# To restore: restic restore the directory, stop VictoriaMetrics, then
#   vmrestore-prod -src=fs://<directory> -storageDataPath=<storage path>
#
# Usage: victoriametrics.sh <directory> [url] [storage path] [vmbackup]
#   url           default http://127.0.0.1:8428
#   storage path  -storageDataPath of VictoriaMetrics, default
#                 /var/lib/victoria-metrics
#   vmbackup      default vmbackup-prod, or vmbackup, on PATH

set -euo pipefail

readonly kDst="${1:?Usage: victoriametrics.sh <directory> [url] [storage path] [vmbackup]}"
readonly kUrl="${2:-http://127.0.0.1:8428}"
readonly kStorage="${3:-/var/lib/victoria-metrics}"
vmbackup="${4:-$(command -v vmbackup-prod || command -v vmbackup || true)}"
[[ -n "${vmbackup}" ]] || { echo "vmbackup not found" >&2; exit 1; }
[[ "${kDst}" == /?* ]] || { echo "Give an absolute directory: ${kDst}" >&2; exit 1; }

curl -fsS --max-time 30 "${kUrl}/health" > /dev/null
name="$(curl -fsS --max-time 300 "${kUrl}/snapshot/create" |
  python3 -c 'import json, sys; print(json.load(sys.stdin)["snapshot"])')"
echo "VictoriaMetrics snapshot ${name}"
trap 'curl -fsS --max-time 300 --get --data-urlencode "snapshot=${name}" \
  "${kUrl}/snapshot/delete" > /dev/null && echo "Deleted snapshot ${name}"' EXIT

mkdir -p "${kDst}"
"${vmbackup}" -storageDataPath="${kStorage}" -snapshotName="${name}" \
  -dst="fs://${kDst}" -loggerLevel=WARN
echo "vmbackup into ${kDst} done"
