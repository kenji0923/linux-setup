#!/usr/bin/env bash
# Install the custom firewalld services in services/ and enable them
# permanently in the public zone, on this machine or on a remote host over ssh.
# sudo prompts for a password on the machine being changed.
#
# Usage: open-ports.sh              # this machine
#        open-ports.sh [user@]host  # remote host over ssh
#
#   smb       445/tcp        SMB file sharing
#   rdp-full  3389/tcp+udp   Remote Desktop
#   rustdesk  21118/tcp      RustDesk direct IP access

set -euo pipefail

readonly kZone="public"
readonly kServices=(smb rdp-full rustdesk)
readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
readonly kServiceDir="/etc/firewalld/services"

# Prints a self-contained script, to run as root, that writes the service
# files (embedded as base64) and enables the services in the zone.
BuildRootScript() {
  echo 'set -euo pipefail'
  local service
  for service in "${kServices[@]}"; do
    echo "base64 -d > '${kServiceDir}/${service}.xml' <<'END_OF_XML'"
    base64 -w 76 "${kScriptDir}/services/${service}.xml"
    echo 'END_OF_XML'
    echo "chmod 644 '${kServiceDir}/${service}.xml'"
  done
  # Load the new service definitions before referring to them.
  echo 'firewall-cmd --reload'
  for service in "${kServices[@]}"; do
    echo "firewall-cmd --permanent --zone='${kZone}' --add-service='${service}'"
  done
  echo 'firewall-cmd --reload'
  echo "firewall-cmd --zone='${kZone}' --list-services"
}

if [[ $# -gt 1 ]]; then
  echo "Usage: $(basename "$0") [[user@]host]" >&2
  exit 1
fi

root_script="$(BuildRootScript)"

if [[ $# -eq 1 ]]; then
  ssh -t -x -o ConnectTimeout=10 "$1" "sudo bash -c $(printf '%q' "${root_script}")"
elif [[ ${EUID} -eq 0 ]]; then
  bash -c "${root_script}"
else
  sudo bash -c "${root_script}"
fi
