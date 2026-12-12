#!/usr/bin/env bash
# Install logical packages from packages.yaml on this machine or on a remote
# host over ssh, with that machine's package manager and package names.
# sudo prompts for a password on the target. See packages.yaml for the format.
#
# Usage: install-packages.sh [-n] [-d] [-f file] -s set|package [-s ...]
#                            [[user@]host]
#        install-packages.sh [-f file] -l
#   -s  A set (such as x11), a logical package, or all. Repeat for more.
#   -d  Also install the development packages of everything selected.
#   -n  Dry run: show the commands without running them.
#   -f  Package list. Default: packages.yaml next to this script.
#   -l  List the sets and packages.

set -euo pipefail

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
source "${kScriptDir}/../lib/run-payload.sh"

file="${kScriptDir}/packages.yaml"
selection=()
devel=0
dry=0
list=0
while getopts "s:dnf:l" option; do
  case "${option}" in
    s) selection+=("${OPTARG}") ;;
    d) devel=1 ;;
    n) dry=1 ;;
    f) file="${OPTARG}" ;;
    l) list=1 ;;
    *) exit 1 ;;
  esac
done
shift $((OPTIND - 1))

if [[ ${list} -eq 1 ]]; then
  exec python3 -I "${kScriptDir}/select_packages.py" "${file}" list
fi
if [[ ${#selection[@]} -eq 0 || $# -gt 1 ]]; then
  echo "Usage: $(basename "$0") [-n] [-d] [-f file] -s set|package" \
       "[-s ...] [[user@]host]" >&2
  echo "       $(basename "$0") -l" >&2
  exit 1
fi
readonly kHost="${1:-}"

entries="$(python3 -I "${kScriptDir}/select_packages.py" "${file}" select \
           "${selection[@]}")"
RunPayload "${kScriptDir}/install_packages.py" root "${kHost}" \
  "${entries}" "${devel}" "${dry}"
