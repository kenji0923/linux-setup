#!/usr/bin/env bash
# Map the personal folders of the lab's data disks as drive letters on a
# Windows machine, over ssh, for the account you log in as (FanLabAdmin).
# The disks and letters are in private/storage/data-disks.yaml: H: Data0,
# I: Data1, J: Data2, K: Data3. The machine's own disk is mapped too, so
# that the letters are the same everywhere.
#
# The mappings are persistent and are made in the desktop session of the
# user who is signed in (through a one-time scheduled task); with nobody
# signed in, nothing is done. A letter that is a local drive, or remembered
# for another path, is left alone. The machine's own disk is mapped through
# \\localhost.
#
# Windows needs saved credentials for the other machines: with -p, the
# password of FanLabAdmin is asked for once (not shown) and saved in the
# Windows Credential Manager for each host, the same password for the
# Windows machines and for Samba on the Linux machines. The Samba account
# on Linux may write only in personal/FanLabAdmin.
#
# Usage: personal-drives.sh [-n] [-p] [user@]host...
#   -n  Dry run: show what would be mapped.
#   -p  Ask for the password of FanLabAdmin and save it for the hosts.
#
# Example:
#   personal-drives.sh -n gen0
#   personal-drives.sh -p gen0 gen1 micro0 micro1 micro2

set -euo pipefail

Usage() {
  sed -n 's/^# Usage: //p' "$0" >&2
  exit 1
}

dry=0
ask=0
while getopts 'np' opt; do
  case "${opt}" in
    n) dry=1 ;;
    p) ask=1 ;;
    *) Usage ;;
  esac
done
shift $((OPTIND - 1))
[[ $# -ge 1 ]] || Usage
password_b64=''
if [[ "${ask}" == 1 ]]; then
  read -r -s -p 'Password of FanLabAdmin (Windows and Samba): ' password
  echo
  password_b64="$(printf '%s' "${password}" | base64 -w 0)"
  unset password
fi

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
readonly kSpec="${kScriptDir}/../private/storage/data-disks.yaml"
[[ -f "${kSpec}" ]] || { echo "Missing ${kSpec} (git submodule update --init)" >&2; exit 1; }
# "H|host|\share\personal|label" for each disk.
drives="$(python3 - "${kSpec}" <<'PYEOF'
import sys, yaml
spec = yaml.safe_load(open(sys.argv[1]))
out = []
for name, disk in spec['disks'].items():
  if disk['os'] == 'windows':
    path = f'\\{disk["share"]}\\personal'
  else:
    path = f'\\{disk["samba_share"]}'
  out.append(f'"{disk["drive"]}|{disk["host"]}|{path}|LaserLab{name}-personal"')
print(', '.join(out))
PYEOF
)"

# Sent on stdin as one base64 line; see agent/rules/add-rules.sh.
readonly kBootstrap='$ProgressPreference = "SilentlyContinue"
$s = [Console]::In.ReadLine()
try {
  & ([ScriptBlock]::Create([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($s))))
} catch {
  [Console]::Error.WriteLine("Error: " + $_.ToString())
  exit 1
}'
# The password travels inside the script on stdin, never on a command line.
for host in "$@"; do
  echo "== ${host}"
  {
    printf '$Dry = %s\n' "${dry}"
    printf '$Drives = @(%s)\n' "${drives}"
    printf '$Password = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String("%s"))\n' "${password_b64}"
    cat "${kScriptDir}/personal_drives.ps1"
  } | { base64 -w 0; echo; } | ssh -T -o ConnectTimeout=10 "${host}" \
    "powershell -NoProfile -NonInteractive -EncodedCommand $(printf '%s' "${kBootstrap}" | iconv -t UTF-16LE | base64 -w 0)" |
    tr -d '\r' || echo "  failed on ${host}"
done
