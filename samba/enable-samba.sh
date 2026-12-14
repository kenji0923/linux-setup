#!/usr/bin/env bash
# Set up and enable Samba file sharing on this machine or on a remote host
# over ssh, from a YAML file kept in the private repository (the submodule
# private/). sudo prompts for a password on the target, and smbpasswd for the
# Samba password of each listed user who has none yet. See render_samba.py
# for the YAML format and apply_samba.py for what is done.
#
# Usage: enable-samba.sh [-n] [-c file.yaml] [[user@]host]
#   -c  The YAML. Default: private/samba/<host>.yaml, or for this machine the
#       file there whose hostname is this machine's.
#   -n  Dry run: show what would be done.
#   -p  Print the smb.conf the YAML gives, and stop.

set -euo pipefail

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
readonly kRepo="$(cd "${kScriptDir}/.." && pwd)"
readonly kConfigDir="${kRepo}/private/samba"
source "${kRepo}/lib/run-payload.sh"

config=""
dry=0
print=0
while getopts "c:np" option; do
  case "${option}" in
    c) config="${OPTARG}" ;;
    n) dry=1 ;;
    p) print=1 ;;
    *) exit 1 ;;
  esac
done
shift $((OPTIND - 1))
if [[ $# -gt 1 ]]; then
  echo "Usage: $(basename "$0") [-n] [-p] [-c file.yaml] [[user@]host]" >&2
  exit 1
fi
readonly kHost="${1:-}"

if [[ -z "${config}" ]]; then
  if [[ ! -d "${kConfigDir}" ]]; then
    echo "No ${kConfigDir}. Fetch the private submodule:" \
         "git submodule update --init" >&2
    exit 1
  fi
  if [[ -n "${kHost}" ]]; then
    config="${kConfigDir}/${kHost#*@}.yaml"
  else
    config="$(grep -l -x "hostname: *\"\?$(hostname -s)\"\?" \
                "${kConfigDir}"/*.yaml 2>/dev/null | head -1 || true)"
    if [[ -z "${config}" ]]; then
      echo "No YAML in ${kConfigDir} has hostname: $(hostname -s)." >&2
      exit 1
    fi
  fi
fi
if [[ ! -f "${config}" ]]; then
  echo "No ${config}." >&2
  exit 1
fi

if [[ ${print} -eq 1 ]]; then
  exec python3 -I "${kScriptDir}/render_samba.py" "${config}" file
fi
echo "Using ${config}"
plan="$(python3 -I "${kScriptDir}/render_samba.py" "${config}" plan)"
smb_xml="$(base64 -w 0 "${kRepo}/firewalld/services/common/smb.xml")"
RunPayload "${kScriptDir}/apply_samba.py" root "${kHost}" \
  "${plan}" "${smb_xml}" "${dry}"
