#!/usr/bin/env bash
# Write the user accounts of this machine, or of a remote host over ssh, to a
# YAML file in which to choose the users that port-users.sh copies to another
# machine. sudo prompts for a password on the machine read. The YAML holds no
# password hashes or keys. See export_users.py.
#
# Usage: export-users.sh [-o file] [[user@]host]
#   -o  Output file. Default: users/users-<host>.yaml here (git ignores it).

set -euo pipefail

output=""
while getopts "o:" option; do
  case "${option}" in
    o) output="${OPTARG}" ;;
    *) exit 1 ;;
  esac
done
shift $((OPTIND - 1))
if [[ $# -gt 1 ]]; then
  echo "Usage: $(basename "$0") [-o file] [[user@]host]" >&2
  exit 1
fi
readonly kHost="${1:-}"

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
source "${kScriptDir}/../lib/run-payload.sh"

if [[ -z "${output}" ]]; then
  output="${kScriptDir}/users-${kHost:-$(hostname -s)}.yaml"
fi
output="$(realpath -m "${output}")"

if [[ -z "${kHost}" ]]; then
  RunPayload "${kScriptDir}/export_users.py" root "" "${output}" ""
else
  readonly kRemote="/var/tmp/linux-setup-users-$$.yaml"
  RunPayload "${kScriptDir}/export_users.py" root "${kHost}" \
    "${kRemote}" "${kHost}"
  ssh -x -o ConnectTimeout=10 "${kHost}" "cat ${kRemote}; rm -f ${kRemote}" \
    > "${output}"
fi
echo "Wrote ${output}"
echo "Set port: true for the users to copy, then run:"
echo "  ${kScriptDir}/port-users.sh ${output} [[user@]target-host]"
