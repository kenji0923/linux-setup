#!/usr/bin/env bash
# Format an empty hard disk as a lab data disk and mount it at boot. On this
# machine or on a remote host over ssh; sudo prompts for a password there.
#
# The disk must be empty: no partitions, no file system or other signature,
# not mounted. Otherwise the script stops and changes nothing. Before it
# erases anything it shows the disk (model, size, serial) and asks you to
# type its serial number.
#
# What it does: one GPT partition over the whole disk, a file system on it
# (xfs by default, labelled with the last word of the mount point, e.g.
# Data3), an /etc/fstab line by UUID with nofail (the machine still boots if
# the disk fails), the mount, and the top folder root:root 0755. Then run
# personal-dirs.sh on it.
#
# Usage: data-disk.sh [-n] [-t xfs|ext4] <device> <mount point> [[user@]host]
#   -n  Dry run: check the disk and show what would happen.
#   -t  File system. Default: xfs
#
# Example:
#   data-disk.sh -n /dev/sda /mnt/LaserLabData3 linux2
#   data-disk.sh /dev/sda /mnt/LaserLabData3 linux2

set -euo pipefail

Usage() {
  sed -n 's/^# Usage: //p' "$0" >&2
  exit 1
}

dry=0
fstype=xfs
while getopts 'nt:' opt; do
  case "${opt}" in
    n) dry=1 ;;
    t) fstype="${OPTARG}" ;;
    *) Usage ;;
  esac
done
shift $((OPTIND - 1))
[[ $# -ge 2 && $# -le 3 ]] || Usage
[[ "${fstype}" == xfs || "${fstype}" == ext4 ]] || Usage

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
source "${kScriptDir}/../lib/run-payload.sh"
RunPayload "${kScriptDir}/data-disk-apply.sh" root "${3:-}" \
  "${dry}" "$1" "$2" "${fstype}"
