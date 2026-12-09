#!/usr/bin/env python3
"""Listens on ports that firewalld allows but nothing is bound to.

For testing a firewall from another machine, such as with nmap: every port
that the active firewalld zones open (services and ports) gets a temporary
listener, unless a program already uses it. TCP connections receive a short
banner, and UDP datagrams an answer, so that both show as open. Stops on
Ctrl-C. Run as root, both to query firewalld and to bind ports below 1024.

Usage: listen-open-ports.py                  # ports from firewalld
       listen-open-ports.py 445/tcp 3389/udp # these ports instead
"""

import datetime
import errno
import re
import selectors
import socket
import subprocess
import sys

kMaxRangeSize = 100


def RunFirewallCmd(*args):
  return subprocess.run(['firewall-cmd', *args], check=True,
                        capture_output=True, text=True).stdout.split()


def ParsePorts(entries, label, ports):
  """Adds entries such as 445/tcp or 6000-6010/udp to ports[(port, proto)]."""
  for entry in entries:
    match = re.fullmatch(r'(\d+)(?:-(\d+))?/(tcp|udp)', entry)
    if not match:
      print(f'Skipping {entry} ({label}): only tcp and udp are supported')
      continue
    first = int(match.group(1))
    last = int(match.group(2) or first)
    if last - first + 1 > kMaxRangeSize:
      print(f'Skipping {entry} ({label}): range larger than {kMaxRangeSize}')
      continue
    for port in range(first, last + 1):
      ports.setdefault((port, match.group(3)), label)


def GetFirewallPorts():
  """Returns {(port, proto): label} for every active zone."""
  # Zone names start a line, and newer firewalld appends " (default)".
  zones = [line.split()[0] for line in subprocess.run(
      ['firewall-cmd', '--get-active-zones'], check=True, capture_output=True,
      text=True).stdout.splitlines() if line and not line[0].isspace()]
  if not zones:
    zones = RunFirewallCmd('--get-default-zone')
  print('Zones: ' + ', '.join(zones))
  ports = {}
  for zone in zones:
    for service in RunFirewallCmd(f'--zone={zone}', '--list-services'):
      info = subprocess.run(['firewall-cmd', f'--info-service={service}'],
                            check=True, capture_output=True,
                            text=True).stdout
      match = re.search(r'^\s*ports:(.*)$', info, re.MULTILINE)
      if match:
        ParsePorts(match.group(1).split(), f'service {service}', ports)
    ParsePorts(RunFirewallCmd(f'--zone={zone}', '--list-ports'),
               f'port in {zone}', ports)
  return ports


def Bind(port, proto):
  """Binds on all IPv6 and IPv4 addresses, or IPv4 only without IPv6."""
  kind = socket.SOCK_STREAM if proto == 'tcp' else socket.SOCK_DGRAM
  try:
    sock = socket.socket(socket.AF_INET6, kind)
    sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
    address = ('::', port)
  except OSError:
    sock = socket.socket(socket.AF_INET, kind)
    address = ('0.0.0.0', port)
  try:
    sock.bind(address)
  except OSError:
    sock.close()
    raise
  if proto == 'tcp':
    sock.listen()
  sock.setblocking(False)
  return sock


def Log(message):
  print(f'{datetime.datetime.now():%H:%M:%S} {message}', flush=True)


def Peer(address):
  host = address[0].removeprefix('::ffff:')
  return f'{host}:{address[1]}'


def main():
  if len(sys.argv) > 1:
    ports = {}
    ParsePorts(sys.argv[1:], 'command line', ports)
  else:
    ports = GetFirewallPorts()

  selector = selectors.DefaultSelector()
  for (port, proto), label in sorted(ports.items()):
    name = f'{port}/{proto}'
    try:
      sock = Bind(port, proto)
    except OSError as error:
      if error.errno == errno.EADDRINUSE:
        print(f'  in use     {name:12} {label}')
      else:
        print(f'  failed     {name:12} {label}: {error.strerror}')
      continue
    selector.register(sock, selectors.EVENT_READ, (port, proto))
    print(f'  listening  {name:12} {label}')

  if not selector.get_map():
    print('Nothing to listen on.')
    return
  print('Waiting for connections. Press Ctrl-C to stop.', flush=True)

  try:
    while True:
      for key, _ in selector.select():
        port, proto = key.data
        banner = f'linux-setup test listener: {port}/{proto}\n'.encode()
        try:
          if proto == 'tcp':
            conn, address = key.fileobj.accept()
            Log(f'{port}/tcp connection from {Peer(address)}')
            with conn:
              conn.setblocking(True)
              conn.settimeout(1)
              conn.sendall(banner)
          else:
            data, address = key.fileobj.recvfrom(65535)
            Log(f'{port}/udp {len(data)} bytes from {Peer(address)}')
            key.fileobj.sendto(banner, address)
        except OSError as error:
          Log(f'{port}/{proto} error: {error.strerror}')
  except KeyboardInterrupt:
    print('\nStopped.')


if __name__ == '__main__':
  main()
