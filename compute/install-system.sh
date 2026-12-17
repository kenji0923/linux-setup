#!/usr/bin/env bash
# Install the system-wide computing environment (RPMs, PETSc, SLEPc, ROOT,
# Elmer, ngspice, OpenMolcas, LAMMPS, SPARTA, gmsh, Palace, DIRAC), as on
# linux0, on this machine or on a remote host over ssh.
# See system.sh. sudo prompts for a password on the target.
#
# Usage: install-system.sh [-a] [-n] [[user@]host]
#   -a  Adopt prefixes installed by hand that match what the script installs
#       (PETSc, SLEPc, ROOT, Elmer, ngspice), so that only the rest is
#       built. Use it to bring a machine set up by hand, such as linux0,
#       under this script.
#   -n  Dry run: show what would be installed or adopted; change nothing.
#       Runs without sudo.
#
# Moving linux0 to this script:
#   install-system.sh -a -n linux0   # look first
#   install-system.sh -a linux0      # adopt, then build what is missing

set -euo pipefail

Usage() {
  echo "Usage: $(basename "$0") [-a] [-n] [[user@]host]" >&2
  exit 1
}

args=()
as=root
while getopts 'an' opt; do
  case "${opt}" in
    a) args+=(-a) ;;
    n) args+=(-n); as=user ;;
    *) Usage ;;
  esac
done
shift $((OPTIND - 1))
[[ $# -le 1 ]] || Usage

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
source "${kScriptDir}/../lib/run-payload.sh"
RunPayload "${kScriptDir}/system.sh" "${as}" "${1:-}" "${args[@]}"
