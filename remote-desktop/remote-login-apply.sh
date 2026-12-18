# Run as root by remote-login.sh. argv: <dry 0|1> <new credentials 0|1>
set -euo pipefail
dry="$1"
renew="$2"
readonly kHome=/var/lib/gnome-remote-desktop
readonly kCertDir="${kHome}/.local/share/gnome-remote-desktop/certificates"
readonly kCert="${kCertDir}/rdp-tls.crt"
readonly kKey="${kCertDir}/rdp-tls.key"

Do() {
  if [[ "${dry}" == 1 ]]; then
    echo "  would run: $*"
  else
    echo "  run: $*"
    "$@"
  fi
}
Say() { echo "== $*"; }

Say "packages"
for p in gnome-remote-desktop openssl; do
  if rpm -q "${p}" >/dev/null 2>&1; then echo "  ${p} is installed"; else Do dnf -y -q install "${p}"; fi
done

Say "TLS certificate"
if [[ -f "${kCert}" && -f "${kKey}" ]]; then
  echo "  ${kCert} exists"
else
  Do install -d -o gnome-remote-desktop -g gnome-remote-desktop -m 0700 "${kCertDir}"
  Do openssl req -new -x509 -nodes -newkey rsa:4096 -days 3650 \
    -subj "/CN=$(hostname -s)" -keyout "${kKey}" -out "${kCert}"
  Do chown gnome-remote-desktop:gnome-remote-desktop "${kKey}" "${kCert}"
  Do chmod 0600 "${kKey}"
  Do restorecon -R "${kHome}"
fi

status() { grdctl --system status 2>/dev/null || true; }
Say "RDP settings"
Do grdctl --system rdp set-tls-cert "${kCert}"
Do grdctl --system rdp set-tls-key "${kKey}"
if [[ "${renew}" == 1 ]] || ! status | grep -q 'Username: (hidden)'; then
  if [[ "${dry}" == 1 ]]; then
    echo "  would ask for the shared RDP user name and password"
  else
    echo "  The shared RDP credentials: everyone types these first, then logs"
    echo "  in with their own Linux account. Not shown, not logged."
    grdctl --system rdp set-credentials
  fi
else
  echo "  credentials are set (kept; -c sets new ones)"
fi
Do grdctl --system rdp enable
Do systemctl enable --now gnome-remote-desktop
[[ "${dry}" == 1 ]] || systemctl restart gnome-remote-desktop

Say "login screen"
# Whoever has the shared credentials reaches the login screen. Do not let
# them shut the machine down from there, and do not list the user names.
readonly kGdmConf=/etc/dconf/db/gdm.d/00-linux-setup-remote-login
readonly kGdmText='# Written by linux-setup remote-desktop/remote-login.sh
[org/gnome/login-screen]
disable-restart-buttons=true
disable-user-list=true'
if [[ -f "${kGdmConf}" && "$(cat "${kGdmConf}")" == "${kGdmText}" ]]; then
  echo "  ${kGdmConf} is in place"
elif [[ "${dry}" == 1 ]]; then
  echo "  would write ${kGdmConf} (no shutdown or restart button, no user list) and run dconf update"
else
  printf '%s\n' "${kGdmText}" > "${kGdmConf}"
  dconf update
  echo "  wrote ${kGdmConf}; dconf update"
fi

Say "firewall"
if systemctl is-active --quiet firewalld; then
  zone="$(firewall-cmd --get-default-zone)"
  if firewall-cmd --zone="${zone}" --query-service=rdp-full >/dev/null 2>&1 ||
     firewall-cmd --zone="${zone}" --query-service=rdp >/dev/null 2>&1; then
    echo "  RDP is open in zone ${zone}"
  else
    service=rdp
    firewall-cmd --get-services | tr ' ' '\n' | grep -qx rdp-full && service=rdp-full
    Do firewall-cmd --permanent --zone="${zone}" --add-service="${service}"
    Do firewall-cmd --reload
  fi
else
  echo "  firewalld is not running"
fi

if [[ "${dry}" == 0 ]]; then
  Say "status"
  status | grep -v -i 'password\|username'
  ss -ltn | grep -q ':3389 ' && echo "  listening on 3389" || echo "  NOT listening on 3389"
fi
