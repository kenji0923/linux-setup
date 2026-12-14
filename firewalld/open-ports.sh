#!/usr/bin/env bash
# Install custom firewalld services and enable them permanently in a zone,
# on this machine or on a remote host over ssh. sudo prompts for a password
# on the machine being changed.
#
# Usage: open-ports.sh [-z zone] [-s service]... [[user@]host]
#   -z  zone, default public
#   -s  service to install and enable (repeatable): the name of a file in
#       services/common, or the path of a service file elsewhere, such as one
#       that comes with the program that needs the port. The file name
#       without .xml becomes the service name. Default: every service in
#       services/common.
#
# Services opened on every machine (services/common):
#   smb       445/tcp        SMB file sharing
#   rdp-full  3389/tcp+udp   Remote Desktop
#   rustdesk  21118/tcp      RustDesk direct IP access
#
# Example, a port for one machine and the lab network only:
#   open-ports.sh -z internal \
#     -s backup/vss-restic-backup/monitor/backup-dashboard.xml

set -euo pipefail

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
readonly kServiceDir="/etc/firewalld/services"
zone="public"
files=()
while getopts "z:s:" option; do
  case "${option}" in
    z) zone="${OPTARG}" ;;
    s) if [[ "${OPTARG}" == */* || "${OPTARG}" == *.xml ]]; then
         files+=("${OPTARG}")
       else
         files+=("${kScriptDir}/services/common/${OPTARG}.xml")
       fi ;;
    *) exit 1 ;;
  esac
done
shift $((OPTIND - 1))
[[ ${#files[@]} -gt 0 ]] || files=("${kScriptDir}"/services/common/*.xml)
for file in "${files[@]}"; do
  if [[ ! -f "${file}" ]]; then
    echo "No service file ${file}" >&2
    exit 1
  fi
done
readonly zone files

# Prints a self-contained script, to run as root, that writes the service
# files (embedded as base64) and enables the services in the zone.
BuildRootScript() {
  echo 'set -euo pipefail'
  local file service
  for file in "${files[@]}"; do
    service="$(basename "${file}" .xml)"
    echo "base64 -d > '${kServiceDir}/${service}.xml' <<'END_OF_XML'"
    base64 -w 76 "${file}"
    echo 'END_OF_XML'
    echo "chmod 644 '${kServiceDir}/${service}.xml'"
  done
  # Load the new service definitions before referring to them.
  echo 'firewall-cmd --reload'
  for file in "${files[@]}"; do
    service="$(basename "${file}" .xml)"
    echo "firewall-cmd --permanent --zone='${zone}' --add-service='${service}'"
  done
  echo 'firewall-cmd --reload'
  echo "firewall-cmd --zone='${zone}' --list-services"
}

if [[ $# -gt 1 ]]; then
  echo "Usage: $(basename "$0") [-z zone] [-s service]... [[user@]host]" >&2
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
