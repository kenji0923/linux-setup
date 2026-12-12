#!/usr/bin/env bash
# Copy the user accounts chosen in a YAML file from export-users.sh to this
# machine or to a remote host over ssh: same UID and GID, groups, password
# hash and ~/.ssh. The source is the machine the YAML was exported from.
# sudo prompts for a password on the source and on the target. Nothing that
# already exists on the target is overwritten. See fetch_users.py and
# apply_users.py.
#
# Usage: port-users.sh [-n] file.yaml [[user@]target-host]
#   -n  Dry run: check for clashes and show what would be done.

set -euo pipefail

dry=0
while getopts "n" option; do
  case "${option}" in
    n) dry=1 ;;
    *) exit 1 ;;
  esac
done
shift $((OPTIND - 1))
if [[ $# -lt 1 || $# -gt 2 ]]; then
  echo "Usage: $(basename "$0") [-n] file.yaml [[user@]target-host]" >&2
  exit 1
fi
readonly kYaml="$1"
readonly kTarget="${2:-}"

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
source "${kScriptDir}/../lib/run-payload.sh"

mapfile -t selection < <(python3 -I "${kScriptDir}/read_selection.py" \
                                    "${kYaml}")
[[ ${#selection[@]} -eq 3 ]] || exit 1
readonly kSource="${selection[0]}" kSourceName="${selection[1]}"
readonly kUsers="${selection[2]}"
mapfile -t names < <(python3 -I -c \
  'import json, sys; print("\n".join(u["name"] for u in json.loads(sys.argv[1])))' \
  "${kUsers}")

if [[ -z "${kSource}" && "$(hostname -s)" != "${kSourceName}" ]]; then
  echo "The YAML was exported on ${kSourceName}, not here." \
       "Export it again with that host as the argument." >&2
  exit 1
fi
if [[ "${kSource}" == "${kTarget}" ]] ||
   [[ -z "${kTarget}" && "$(hostname -s)" == "${kSourceName}" ]]; then
  echo "The target is the source machine ${kSourceName}." >&2
  exit 1
fi

# The archive holds password hashes and private keys: keep it in a private
# directory here and in mode 600 files on the remote side, and delete it.
readonly kLocalDir="$(mktemp -d)"
readonly kArchive="${kLocalDir}/users.tar.gz"
readonly kRemote="/var/tmp/linux-setup-users-$$.tar.gz"
Cleanup() {
  rm -rf "${kLocalDir}"
  if [[ -n "${kSource}" ]]; then
    ssh -x -o ConnectTimeout=10 "${kSource}" rm -f "${kRemote}" || true
  fi
  if [[ -n "${kTarget}" ]]; then
    ssh -x -o ConnectTimeout=10 "${kTarget}" rm -f "${kRemote}" || true
  fi
}
trap Cleanup EXIT

echo "== Reading ${names[*]} on ${kSource:-${kSourceName} (here)}"
if [[ -z "${kSource}" ]]; then
  RunPayload "${kScriptDir}/fetch_users.py" root "" \
    "${kArchive}" "${kSourceName}" "${names[@]}"
else
  RunPayload "${kScriptDir}/fetch_users.py" root "${kSource}" \
    "${kRemote}" "${kSourceName}" "${names[@]}"
  ssh -x -o ConnectTimeout=10 "${kSource}" \
    "cat ${kRemote}; rm -f ${kRemote}" > "${kArchive}"
fi

echo "== $([[ ${dry} -eq 1 ]] && echo "Dry run on" || echo "Creating on")" \
     "${kTarget:-$(hostname -s) (here)}"
readonly kSelection="$(printf '%s' "${kUsers}" | base64 -w 0)"
if [[ -z "${kTarget}" ]]; then
  RunPayload "${kScriptDir}/apply_users.py" root "" \
    "${kArchive}" "${kSelection}" "${dry}"
else
  ssh -x -o ConnectTimeout=10 "${kTarget}" "umask 077; cat > ${kRemote}" \
    < "${kArchive}"
  RunPayload "${kScriptDir}/apply_users.py" root "${kTarget}" \
    "${kRemote}" "${kSelection}" "${dry}"
fi
