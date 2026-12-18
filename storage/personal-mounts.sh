#!/usr/bin/env bash
# Share the personal folders of the lab's data disks among the Linux
# machines, on this machine or on a remote host over ssh; sudo prompts for a
# password there. The disks are listed in private/storage/data-disks.yaml.
#
# On a Linux machine with a data disk of its own, <mount>/personal is
# exported over NFS to the other Linux machines (read-write; user ids are
# the same everywhere, so each user keeps their folder) and nfs is let
# through the firewall for them only. The personal folders of the other
# disks are mounted at the same paths, /mnt/LaserLabData<N>/personal: Linux
# disks over NFS, Windows disks over CIFS as the Windows account (files
# there belong to it and every user may write, as on Windows). The mounts
# are automounts with nofail: a machine that is down does not stop booting,
# and its folder is mounted when it is first used. The Windows password is
# asked for once and kept in a root-only credentials file.
#
# Run it on every Linux machine of the list, the machines with a disk
# first. personal-drives.sh does the same for Windows.
#
# Usage: personal-mounts.sh [-n] [[user@]host]
#   -n  Dry run: show what would change.
#
# Example:
#   personal-mounts.sh -n linux2
#   personal-mounts.sh linux2

set -euo pipefail

Usage() {
  sed -n 's/^# Usage: //p' "$0" >&2
  exit 1
}

dry=0
while getopts 'n' opt; do
  case "${opt}" in
    n) dry=1 ;;
    *) Usage ;;
  esac
done
shift $((OPTIND - 1))
[[ $# -le 1 ]] || Usage

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
readonly kSpec="${kScriptDir}/../private/storage/data-disks.yaml"
[[ -f "${kSpec}" ]] || { echo "Missing ${kSpec} (git submodule update --init)" >&2; exit 1; }
spec="$(python3 -c 'import sys,json,yaml,base64;print(base64.b64encode(json.dumps(yaml.safe_load(open(sys.argv[1]))).encode()).decode())' "${kSpec}")"

source "${kScriptDir}/../lib/run-payload.sh"
RunPayload "${kScriptDir}/personal_mounts_apply.py" root "${1:-}" "${dry}" "${spec}"
