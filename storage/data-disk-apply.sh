# Root payload of data-disk.sh: dry device mountpoint fstype
set -euo pipefail

dry="$1"
device="$2"
mountpoint="${3%/}"
fstype="$4"

Fail() {
  echo "$*; nothing changed." >&2
  exit 1
}

[[ -b "${device}" ]] || Fail "${device} is not a block device"
[[ "$(lsblk -dno TYPE "${device}")" == disk ]] || Fail "${device} is not a whole disk"
[[ "${mountpoint}" == /* ]] || Fail "${mountpoint} is not an absolute path"
children="$(lsblk -nro NAME "${device}" | tail -n +2)"
[[ -z "${children}" ]] || Fail "${device} has partitions (${children//$'\n'/ })"
signatures="$(wipefs -n "${device}" 2>/dev/null | tail -n +2)"
[[ -z "${signatures}" ]] || Fail "${device} is not empty: ${signatures}"
[[ -z "$(blkid -p "${device}" 2>/dev/null)" ]] || Fail "${device} has a signature"
[[ -z "$(lsblk -no MOUNTPOINTS "${device}" | tr -d '[:space:]')" ]] || Fail "${device} is mounted"
if mountpoint -q "${mountpoint}"; then
  Fail "${mountpoint} is already a mount point"
fi
if [[ -d "${mountpoint}" && -n "$(ls -A "${mountpoint}")" ]]; then
  Fail "${mountpoint} is not empty"
fi
if command grep -qE "^[^#]*[[:space:]]${mountpoint}/?[[:space:]]" /etc/fstab; then
  Fail "${mountpoint} is already in /etc/fstab"
fi

label="${mountpoint##*/}"
label="${label#LaserLab}"
label="${label:0:12}"
serial="$(lsblk -dno SERIAL "${device}" | tr -d ' ')"
echo "Disk: ${device}, $(lsblk -dno SIZE,MODEL "${device}"), serial ${serial}"
echo "Plan: GPT, one partition, ${fstype} labelled ${label}, mounted at" \
     "${mountpoint} by UUID (nofail)."
if [[ "${dry}" == 1 ]]; then
  echo "Dry run: the disk is empty and can be formatted."
  exit 0
fi

read -r -p "Everything on ${device} will be erased. Type its serial to go on: " \
  answer < /dev/tty
[[ -n "${serial}" && "${answer}" == "${serial}" ]] || Fail "Serial did not match"

printf 'label: gpt\n,,L\n' | sfdisk -q "${device}"
udevadm settle
part="$(lsblk -nrpo NAME "${device}" | sed -n 2p)"
[[ -b "${part}" ]] || Fail "no partition appeared on ${device}"
if [[ "${fstype}" == xfs ]]; then
  mkfs.xfs -q -L "${label}" "${part}"
else
  mkfs.ext4 -q -L "${label}" "${part}"
fi
udevadm settle
uuid="$(blkid -s UUID -o value "${part}")"
[[ -n "${uuid}" ]] || Fail "no UUID on ${part}"

cp -p /etc/fstab "/etc/fstab.before-${label}"
printf 'UUID=%s\t%s\t%s\tdefaults,nofail,x-systemd.device-timeout=30s\t0 2\n' \
  "${uuid}" "${mountpoint}" "${fstype}" >> /etc/fstab
mkdir -p "${mountpoint}"
systemctl daemon-reload
mount "${mountpoint}"
chown root:root "${mountpoint}"
chmod 0755 "${mountpoint}"
restorecon -R "${mountpoint}" 2>/dev/null || true
findmnt "${mountpoint}"
echo "Done. Old fstab: /etc/fstab.before-${label}"
