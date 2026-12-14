#!/usr/bin/env bash
# Runs on the machine being changed, as root (as the login user with -n).
# Sent there by split-dns.sh; see that script for what it does.
#
# Usage: split-dns-apply.sh [-n] [-r] -d domain [-d domain ...]
#                           (-c connection | -s server) [-t name ...]

set -euo pipefail

readonly kModeConf=/etc/NetworkManager/conf.d/90-split-dns.conf
readonly kServerDir=/etc/NetworkManager/dnsmasq.d

dry=0
remove=0
connection=""
server=""
domains=()
tests=()

Usage() {
  echo "Usage: split-dns-apply.sh [-n] [-r] -d domain [-d ...] (-c connection | -s server) [-t name ...]" >&2
  exit 1
}

# Usage: Run <command> [arg...]: runs it, or only prints it with -n.
Run() {
  if (( dry )); then
    echo "would run: $*"
  else
    "$@"
  fi
}

# Usage: WriteFile <path> <content>: writes it, or only prints it with -n.
WriteFile() {
  if (( dry )); then
    printf 'would write %s:\n%s\n' "$1" "$2" | sed '2,$s/^/  /'
  else
    printf '%s\n' "$2" > "$1"
    chmod 644 "$1"
    echo "wrote $1"
  fi
}

# Prints the DNS mode of NetworkManager (dns= in its merged configuration).
DnsMode() {
  NetworkManager --print-config 2>/dev/null |
    sed -n 's/^dns=\(.*\)/\1/p' | tail -n 1
}

# Usage: FindConnection <connection id, UUID or device>  ->  UUID
FindConnection() {
  local uuid device
  while IFS=: read -r uuid device; do
    if [[ "${device}" == "$1" ]]; then
      echo "${uuid}"
      return
    fi
  done < <(nmcli -t -f UUID,DEVICE connection show --active)
  nmcli -g connection.uuid connection show "$1" 2>/dev/null
}

main() {
  local opt
  while getopts 'nrd:c:s:t:' opt; do
    case "${opt}" in
      n) dry=1 ;;
      r) remove=1 ;;
      d) domains+=("${OPTARG#.}") ;;
      c) connection="${OPTARG}" ;;
      s) server="${OPTARG}" ;;
      t) tests+=("${OPTARG}") ;;
      *) Usage ;;
    esac
  done
  shift $((OPTIND - 1))
  [[ $# -eq 0 && ${#domains[@]} -gt 0 ]] || Usage
  if [[ -n "${connection}" && -n "${server}" ]] || [[ -z "${connection}" && -z "${server}" ]]; then
    echo "Give either -c connection or -s server." >&2
    exit 1
  fi
  if (( ! dry )) && [[ ${EUID} -ne 0 ]]; then
    echo "Run as root." >&2
    exit 1
  fi

  # 1. NetworkManager runs its own dnsmasq, which can route by domain.
  local -r mode="$(DnsMode)"
  if (( ! remove )); then
    if [[ "${mode}" == dnsmasq ]]; then
      echo "NetworkManager already uses dnsmasq (dns=dnsmasq)."
    else
      echo "NetworkManager DNS mode: ${mode:-default}; switching to dnsmasq."
      rpm -q dnsmasq > /dev/null || Run dnf install -y dnsmasq
      WriteFile "${kModeConf}" "# Written by linux-setup network/split-dns.sh: NetworkManager runs its own
# dnsmasq, which sends each domain to the DNS server chosen for it.
[main]
dns=dnsmasq"
    fi
  fi

  local domain
  local changed=0
  [[ "${mode}" != dnsmasq && ${remove} -eq 0 ]] && changed=1
  if [[ -n "${connection}" ]]; then
    # 2a. Routing domains (~domain) on the connection: its DNS servers, from
    # DHCP or set on it, answer for those domains.
    local uuid
    uuid="$(FindConnection "${connection}")"
    if [[ -z "${uuid}" ]]; then
      echo "No connection or active device named ${connection}." >&2
      exit 1
    fi
    local -r id="$(nmcli -g connection.id connection show "${uuid}")"
    local -r servers="$(nmcli -g IP4.DNS connection show "${uuid}" | tr '|' ' ')"
    echo "Connection ${id}: DNS servers ${servers:-none}"
    if [[ -z "${servers}" ]]; then
      echo "Warning: ${id} has no DNS server now (not connected, or none from" \
           "DHCP). Use -s server instead, or check the connection." >&2
    fi
    local search=()
    local entry
    while IFS= read -r entry; do
      [[ -n "${entry}" ]] && search+=("${entry}")
    done < <(nmcli -g ipv4.dns-search connection show "${uuid}" | tr ',' '\n')
    local new=()
    for entry in "${search[@]}"; do
      local keep=1
      for domain in "${domains[@]}"; do
        [[ "${entry}" == "~${domain}" ]] && keep=0
      done
      (( keep )) && new+=("${entry}")
    done
    if (( ! remove )); then
      for domain in "${domains[@]}"; do
        new+=("~${domain}")
      done
    fi
    local -r joined="$(IFS=,; echo "${new[*]}")"
    echo "ipv4.dns-search of ${id}: '$(IFS=,; echo "${search[*]}")' -> '${joined}'"
    Run nmcli connection modify "${uuid}" ipv4.dns-search "${joined}"
    changed=1
    local -r device="$(nmcli -g GENERAL.DEVICES connection show "${uuid}")"
    if [[ -n "${device}" ]]; then
      # Apply to the running connection without taking it down.
      Run nmcli device reapply "${device}" ||
        echo "Reapply failed; the change takes effect at the next reconnect."
    fi
  else
    # 2b. A fixed server for the domains: dnsmasq server=/domain/address.
    # rebind-domain-ok lets private addresses through for these names.
    for domain in "${domains[@]}"; do
      local file="${kServerDir}/50-split-${domain}.conf"
      if (( remove )); then
        if [[ -e "${file}" ]]; then
          Run rm -f -- "${file}"
          changed=1
        else
          echo "${file}: not there"
        fi
      else
        local other
        other="$(grep -l -s -- "^server=/${domain}/" "${kServerDir}"/*.conf |
          grep -v -x -- "${file}" | head -n 1)" || true
        if [[ -n "${other}" ]]; then
          echo "${domain}: already routed by ${other}" \
               "($(grep -h -- "^server=/${domain}/" "${other}" | head -n 1)); skipping"
          continue
        fi
        Run install -d -m 755 "${kServerDir}"
        WriteFile "${file}" "# Written by linux-setup network/split-dns.sh
server=/${domain}/${server}
rebind-domain-ok=/${domain}/"
        changed=1
      fi
    done
  fi

  # 3. Restart NetworkManager for a new mode or dnsmasq file; reload is
  # enough for routing domains. Connections stay up.
  if (( ! changed )); then
    echo "Nothing to change."
  elif [[ "${mode}" != dnsmasq && ${remove} -eq 0 ]] || [[ -n "${server}" ]]; then
    Run systemctl restart NetworkManager
  else
    Run nmcli general reload dns-rc
  fi

  if (( dry )); then
    return
  fi
  sleep 2
  echo "/etc/resolv.conf: $(grep '^nameserver' /etc/resolv.conf | tr '\n' ' ')"
  local name address failed=0 try
  for name in "${tests[@]}"; do
    address=""
    for try in 1 2 3 4 5 6 7 8 9 10; do
      address="$(getent hosts "${name}" | awk '{print $1; exit}')" && [[ -n "${address}" ]] && break
      sleep 1
    done
    if [[ -n "${address}" ]]; then
      echo "${name}: ${address}"
    else
      echo "${name}: does not resolve" >&2
      failed=1
    fi
  done
  if (( remove )); then
    echo "Removed. NetworkManager still runs dnsmasq; to undo that too, remove" \
         "${kModeConf} (if this script wrote it) and restart NetworkManager."
  fi
  return "${failed}"
}

main "$@"
