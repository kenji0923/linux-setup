#!/usr/bin/env bash
# Disable suspend/hibernate on this machine or on a remote host over ssh.
# sudo prompts for a password on the machine being changed.
#
#  1. Masks the systemd sleep targets, so nothing can suspend the machine.
#  2. If GDM is installed, sets its login screen not to suspend when idle
#     (/etc/dconf/db/gdm.d/90-disable-sleep). Otherwise the login screen keeps
#     asking every 15-20 minutes, which fails against the masked targets and
#     logs "Error calling suspend action" each time.
#
# Usage: disable-sleep.sh              # this machine
#        disable-sleep.sh [user@]host  # remote host over ssh
# Undo:  sudo systemctl unmask sleep.target suspend.target hibernate.target \
#            hybrid-sleep.target
#        sudo rm /etc/dconf/db/gdm.d/90-disable-sleep && sudo dconf update

set -euo pipefail

if [[ $# -gt 1 ]]; then
  echo "Usage: $(basename "$0") [[user@]host]" >&2
  exit 1
fi

# Runs as root on the machine being changed.
read -r -d '' kScript <<'EOF' || true
set -euo pipefail
units="sleep.target suspend.target hibernate.target hybrid-sleep.target"
systemctl mask ${units}
for unit in ${units}; do echo "${unit}: $(systemctl is-enabled "${unit}" || true)"; done
if [[ -d /etc/dconf/db ]] && command -v dconf >/dev/null && rpm -q gdm >/dev/null 2>&1; then
  install -d -m 755 /etc/dconf/db/gdm.d
  cat > /etc/dconf/db/gdm.d/90-disable-sleep <<'KEYFILE'
# Written by linux-setup disable-sleep.sh: the login screen does not suspend.
[org/gnome/settings-daemon/plugins/power]
sleep-inactive-ac-type='nothing'
sleep-inactive-battery-type='nothing'
KEYFILE
  chmod 644 /etc/dconf/db/gdm.d/90-disable-sleep
  dconf update
  # Read through the GDM profile with an empty user database, as the login screen sees it.
  empty="$(mktemp -d)"
  echo "GDM login screen: sleep-inactive-ac-type=$(XDG_CONFIG_HOME="${empty}" DCONF_PROFILE=gdm \
    dconf read /org/gnome/settings-daemon/plugins/power/sleep-inactive-ac-type)"
  rmdir "${empty}" 2>/dev/null || true
  echo "The login screen uses it from its next start (after a reboot or a logout)."
else
  echo "GDM not installed: no login screen setting needed."
fi
EOF

readonly kEncoded="$(printf '%s' "${kScript}" | base64 -w0)"
readonly kCommand="sudo bash -c \"\$(echo ${kEncoded} | base64 -d)\""

if [[ $# -eq 1 ]]; then
  ssh -t -x -o ConnectTimeout=10 -o ServerAliveInterval=5 \
    -o ServerAliveCountMax=3 "$1" "${kCommand}"
else
  bash -c "${kCommand}"
fi
