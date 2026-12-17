#!/usr/bin/env bash
# Writes what a Linux machine has installed and enabled into a directory, so
# that the backup holds what is needed to rebuild the machine: the packages,
# the services, the user timers, the disks. Run by root as ExecStartPre of
# the system backup (see apply_backup_linux.py), before restic reads the
# directory. The files are replaced on each run; restic keeps the history.
#
# To rebuild from it: install the same release (os-release), restore the
# repositories (/etc/yum.repos.d from the backup), then
#   dnf install $(cat dnf-userinstalled.txt)
# and bring back the files of /etc that were changed, one by one, rather
# than all of /etc over the new system.
#
# Usage: machine-inventory.sh <directory>

set -uo pipefail

readonly kDir="${1:?Usage: machine-inventory.sh <directory>}"
mkdir -p "${kDir}"
chmod 755 "${kDir}"

# Write <file> from a command; a failed command leaves a note, not a stop.
Save() {
  local -r file="$1"
  shift
  if ! "$@" > "${kDir}/${file}.new" 2>&1; then
    echo "(failed: $*)" >> "${kDir}/${file}.new"
  fi
  mv "${kDir}/${file}.new" "${kDir}/${file}"
}

UserUnits() {
  local wants
  for wants in /home/*/.config/systemd/user/*.wants/*; do
    [[ -e "${wants}" || -L "${wants}" ]] && echo "${wants}"
  done
  echo "# lingering users (run their timers while logged out):"
  ls /var/lib/systemd/linger 2>/dev/null
}

Save README.txt printf '%s\n' \
  "What this machine had installed and enabled, written by" \
  "linux-setup backup/machine-inventory.sh before each backup." \
  "Rebuild: same release, /etc/yum.repos.d, dnf install \$(cat dnf-userinstalled.txt)," \
  "then the changed files of /etc one by one."
Save os-release.txt cat /etc/os-release
Save uname.txt uname -a
Save dnf-userinstalled.txt dnf repoquery --userinstalled --qf '%{name}' -q
Save rpm-all.txt bash -c "rpm -qa --qf '%{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}\t%{INSTALLTIME:date}\n' | sort"
Save dnf-repolist.txt dnf repolist --all -q
Save dnf-modules.txt dnf module list --enabled -q
Save flatpak.txt bash -c 'command -v flatpak > /dev/null && flatpak list --columns=application,branch,origin || echo "(no flatpak)"'
Save systemd-enabled.txt systemctl list-unit-files --state=enabled --no-pager
Save systemd-timers.txt systemctl list-timers --all --no-pager
Save systemd-user-enabled.txt UserUnits
Save selinux-local.txt bash -c 'command -v semanage > /dev/null && semanage export || echo "(no semanage)"'
Save disks.txt bash -c 'lsblk -o NAME,SIZE,TYPE,FSTYPE,UUID,LABEL,MOUNTPOINTS; echo; findmnt --real; echo; df -h'
Save network.txt bash -c 'ip -brief address; echo; ip route; echo; nmcli -t connection show 2>/dev/null'
Save firewall.txt bash -c 'command -v firewall-cmd > /dev/null && firewall-cmd --list-all-zones || echo "(no firewalld)"'
Save python.txt bash -c 'for p in /usr/bin/python3*; do [[ -x "$p" && "$p" != *-config ]] && echo "$p: $("$p" --version 2>&1)"; done'
Save kernel-modules.txt bash -c 'lsmod; echo; ls /usr/lib/modules/*/extra /usr/lib/modules/*/updates 2>/dev/null'
exit 0
