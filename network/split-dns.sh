#!/usr/bin/env bash
# Split DNS for a machine with two networks (NetworkManager): send queries
# for chosen domains to one DNS server, and all other queries to the DNS
# servers as before. On this machine or on a remote host over ssh; sudo
# prompts for a password there.
#
# Why: glibc asks the DNS servers of all connections in one list, in order.
# When the first (say Harvard's) says "no such name" for linux0.localnet, the
# lookup ends there, and the lab DNS server further down the list is never
# asked. NetworkManager's own dnsmasq (dns=dnsmasq) can route by domain.
#
# The DNS server for the domains is either
#   -c connection  the DNS servers of that connection (id, UUID or device):
#                  those from its DHCP lease, or set on it. The domains go
#                  in as routing domains (~domain) in its ipv4.dns-search.
#   -s server      a fixed address, for a connection without DNS servers
#                  (a static address, or the DNS server itself): a dnsmasq
#                  file /etc/NetworkManager/dnsmasq.d/50-split-<domain>.conf
#                  with server=/<domain>/<server>.
# Either way, NetworkManager is switched to dns=dnsmasq if it is not already
# (/etc/NetworkManager/conf.d/90-split-dns.conf); resolv.conf then points to
# 127.0.0.1. NetworkManager is restarted or reloaded; connections stay up.
#
# Usage: split-dns.sh [-n] [-r] -d domain [-d domain ...]
#                     (-c connection | -s server) [-t name ...] [[user@]host]
#   -d  A domain to route; repeat for more.
#   -t  A name to look up afterwards, as a check; repeat for more.
#   -n  Dry run: show what would be changed (no sudo).
#   -r  Remove the routing of the given domains (the DNS mode stays dnsmasq).
#
# Examples (the lab LAN and its DNS server linux0, 192.168.1.5):
#   split-dns.sh -d localnet -c LaserLabLAN -t linux0.localnet linux2
#   split-dns.sh -d localnet -s 192.168.1.5 -t gen0.localnet linux0
#     (linux0 is the DNS server; its LAN connection has a static address.
#      linux0 was set up this way by hand, in 20-localnet.conf.)

set -euo pipefail

Usage() {
  sed -n 's/^# Usage: //p; s/^#   *\(split-dns.sh .*\)/  \1/p' "$0" >&2
  exit 1
}

args=()
as=root
while getopts 'nrd:c:s:t:' opt; do
  case "${opt}" in
    n) args+=(-n); as=user ;;
    r) args+=(-r) ;;
    d|c|s|t) args+=("-${opt}" "${OPTARG}") ;;
    *) Usage ;;
  esac
done
shift $((OPTIND - 1))
[[ $# -le 1 ]] || Usage

readonly kScriptDir="$(cd "$(dirname "$0")" && pwd)"
source "${kScriptDir}/../lib/run-payload.sh"
RunPayload "${kScriptDir}/split-dns-apply.sh" "${as}" "${1:-}" "${args[@]}"
