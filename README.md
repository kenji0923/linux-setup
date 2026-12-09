# linux-setup

Scripts for setting up Linux machines.

## disable-sleep.sh

Disables suspend and hibernate on this machine or a remote host by masking the systemd sleep
targets (`sleep`, `suspend`, `hibernate`, `hybrid-sleep`). Useful for machines
used remotely, where the GDM login screen would otherwise suspend the machine
after 15 minutes when nobody is logged in at the console.

```
./disable-sleep.sh             # this machine
./disable-sleep.sh user@host   # remote host
```

sudo prompts for a password on the machine being changed. Each target should then be
reported as `masked`.

To undo:

```
ssh -t user@host sudo systemctl unmask sleep.target suspend.target hibernate.target hybrid-sleep.target
```

## firewalld/

Custom firewalld services, so that `firewall-cmd --list-services` shows what
each open port is for:

| Service    | Ports          | Purpose                    |
|------------|----------------|----------------------------|
| `smb`      | 445/tcp        | SMB file sharing           |
| `rdp-full` | 3389/tcp, udp  | Remote Desktop             |
| `rustdesk` | 21118/tcp      | RustDesk direct IP access  |

`firewalld/open-ports.sh` installs them to `/etc/firewalld/services/` and
enables them permanently in the `public` zone, on this machine or on a remote
host over ssh. sudo prompts for a password on the machine being changed.

```
./firewalld/open-ports.sh             # this machine
./firewalld/open-ports.sh user@host   # remote host
```

To close a port again:

```
sudo firewall-cmd --permanent --zone=public --remove-service=rustdesk
sudo firewall-cmd --reload
```

### Testing the open ports

A port that the firewall opens but no program uses looks closed from outside
(`Connection refused`). To test the firewall anyway,
`firewalld/listen-open-ports.sh` listens on every such port of the active
zones until Ctrl-C: TCP connections get a short banner, and UDP datagrams an
answer, so that a scanner reports both as open. Ports already in use are left
alone.

```
./firewalld/listen-open-ports.sh             # this machine
./firewalld/listen-open-ports.sh user@host   # remote host
```

Then scan from another machine, for example:

```
nmap -Pn -p T:445,3389,21118,U:3389 -sS -sU host
```
