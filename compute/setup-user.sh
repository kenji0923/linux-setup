#!/usr/bin/env bash
# Set up a user for the computing environment of install-system.sh: add a
# block with ROOT, PETSc, SLEPc, Open MPI, OpenMolcas and the PATH of the
# programs to ~/.bashrc of the login user, on this machine or on a remote
# host over ssh. Running it again replaces the block. See bashrc.sh.
#
# Usage: setup-user.sh [-n | -r] [[user@]host]
#   -n  Show the change to ~/.bashrc without making it.
#   -r  Remove the block.
#
# The user is the one who runs the script, or <user> of user@host. No sudo.

set -euo pipefail

Usage() {
  echo "Usage: $(basename "$0") [-n | -r] [[user@]host]" >&2
  exit 1
}

args=()
while getopts 'nr' opt; do
  case "${opt}" in
    n|r) args+=("-${opt}") ;;
    *) Usage ;;
  esac
done
shift $((OPTIND - 1))
[[ $# -le 1 ]] || Usage

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
source "${kScriptDir}/../lib/run-payload.sh"
RunPayload "${kScriptDir}/bashrc.sh" user "${1:-}" "${args[@]}"
