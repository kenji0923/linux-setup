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

## benchmark/

The scripts run on this machine or on a remote host over ssh, install what
they need (stress-ng and 7zip from EPEL, fio), and save their results under
`benchmark/results/` here, which git ignores.

### cpu-thermal.sh: does the cooler keep up?

Loads every CPU thread with stress-ng until the temperature settles, logging
CPU temperatures, clock and package power every second: 60 s idle, 20 min of
load, 120 s cool-down.

```
./benchmark/cpu-thermal.sh linux2            # defaults
./benchmark/cpu-thermal.sh -m 30 linux2      # 30 minutes of load
```

The summary compares idle, the first minute of load and the steady state (the
last quarter of the load), and gives a verdict: OK, thermal limit reached
(95 C Tctl on AMD Ryzen: the CPU held its clock down), or a clock drop without
reaching the limit (a power limit rather than cooling). The CSV can be
plotted to see the curves. Fan speeds are logged only where the kernel has a
driver for the board's Super I/O chip, which the AlmaLinux kernel lacks for
the boards of linux0 and linux2.

### ssd-speed.sh: drive speed

Measures with fio in the manner of CrystalDiskMark: sequential 1 MiB at queue
depth 8 and 1, random 4 KiB at queue depth 32 and 1, read and write, with
direct I/O. Writes and then removes a test file in the given directory.

```
./benchmark/ssd-speed.sh linux2                       # /var/tmp, 4G
./benchmark/ssd-speed.sh -d /mnt/data -s 8G linux2    # another drive
```

### cpu-bench.sh: CPU speed

Runs the 7-Zip built-in benchmark (`7z b`) with one thread and with all
threads, and prints the ratings in MIPS. 7-Zip ratings are published for many
CPUs, so the numbers can be compared with other machines. Installs 7zip from
EPEL if needed. Close other heavy jobs first.

7-Zip checks every block it decompresses. If one comes back wrong ("Decoding
ERROR"), the script stops with a hardware error: the CPU or memory is not
stable, most often because of a memory overclock (EXPO/XMP) or CPU tuning
(PBO, Curve Optimizer). Run it several times to check stability; an unstable
machine may pass a single run.

```
./benchmark/cpu-bench.sh linux2          # 10 passes per run
./benchmark/cpu-bench.sh -p 20 linux2    # more passes, steadier numbers
```


## users/

Copies user accounts to another machine in two steps: export the accounts to
a YAML file, choose the users in it, then port them.

```
./users/export-users.sh linux0                    # writes users/users-linux0.yaml
# edit the file: set port: true for the users to copy
./users/port-users.sh -n users/users-linux0.yaml linux2   # dry run
./users/port-users.sh users/users-linux0.yaml linux2
```

Each user gets the same UID and GID as on the source, its supplementary
groups (missing ones are created, with the source GID where it is free), the
password hash and `~/.ssh`. The rest of the home directory is not copied.
A user whose name or UID belongs to a different account on the target is
skipped. A user that already exists with the same UID keeps its account and
password; it only gets missing groups, missing `~/.ssh` files and missing
keys in `authorized_keys`. Nothing on the target is overwritten.

The YAML holds no secrets, and git ignores it. Password hashes and keys are
read from the source only while porting, travel as mode 600 files and are
deleted afterwards. sudo prompts on both machines. Without a host, each
script works on this machine.

## packages/

`packages.yaml` is a distribution-independent package list: each key is a
logical package (such as `xauth` or `opengl`) with its package names per
distribution family, its development packages and the repositories it
needs. `install-packages.sh` picks the names for the target from its
`/etc/os-release` and installs them with its package manager. Only the
`rhel` family (AlmaLinux, Rocky, RHEL) is filled in so far; see the comment
at the top of `packages.yaml` for the format.

```
./packages/install-packages.sh -l                        # list sets and packages
./packages/install-packages.sh -n -s x11 linux2          # dry run
./packages/install-packages.sh -s x11 linux2             # X11 for ssh -X
./packages/install-packages.sh -d -s x11-libs linux2     # with headers
./packages/install-packages.sh -d -s all linux2          # everything
```

The `x11` set makes `ssh -X host xterm` work and gives GUI programs their X
libraries, OpenGL and fonts. EL10 has no Xorg server and dropped xclock and
xeyes; use `xterm`, `xdpyinfo` or `glxgears` to check the connection.

## samba/

`enable-samba.sh` installs Samba, writes `/etc/samba/smb.conf` from a YAML
file, sets SELinux booleans and labels, opens 445/tcp with the firewalld
service `smb`, asks for the Samba password of each listed user who has none
yet, and enables `smb`. The old `smb.conf` is kept as a backup, and the new
one is checked with `testparm` first.

The YAML files are private: they live in the submodule `private/`
(kenji0923/linux-setup-private) as `private/samba/<host>.yaml`. See
`samba/example.yaml` for the format; any smb.conf parameter can go under
`global:` or a share's `options:`.

```
git submodule update --init                # fetch private/ (needs access)
./samba/enable-samba.sh -p linux0          # print the smb.conf it would write
./samba/enable-samba.sh -n linux0          # dry run
./samba/enable-samba.sh linux0
```

## agent/

Shared setup for AI coding agents (Claude Code, Codex, OpenCode) on Linux and
Windows hosts. Each script changes the files of the ssh login user; on Windows
that is the account you log in as with OpenSSH Server.

### rules/: where agents put their files

`add-rules.sh` adds the rules in `agent/rules/rules.md` to the global
instruction files of AI coding agents: `~/.claude/CLAUDE.md` (Claude Code),
`~/.codex/AGENTS.md` (Codex) and, where they are set up,
`~/.config/opencode/AGENTS.md` (OpenCode) and
`~/.copilot/copilot-instructions.md` (Copilot CLI). The agents read them
also when they run in VS Code connected over Remote-SSH, since the extensions
run on the remote host; the files must therefore be on the host the code
runs on. The rules ask the agents to keep what they make in the place the
user names, or else in
`~/scratch/<document|calculation|analysis|measurement>/YYYY-MM-DD_<description>`,
and not in temporary directories, Downloads or drive roots.

The rules sit between marker lines, so after editing `rules.md`, run the
script again to replace them; the rest of each file is kept. A file that is a
symbolic link, for example into a dotfiles repository, is written through the
link.

```
./agent/rules/add-rules.sh -n micro0     # dry run: which files would change
for h in micro0 micro1 micro2 gen0 gen1; do ./agent/rules/add-rules.sh $h; done
```

### skills/: shared skills and plugins

Skills live in `agent/skills/repos/`, mostly as git submodules; run
`git submodule update --init` after cloning. `install-skills.sh` installs
them: each skill goes to `~/.agents/skills/<skill>` for Codex and OpenCode,
and each repository with `.claude-plugin/plugin.json` becomes a Claude Code
plugin in a local marketplace named `linux-setup`. The files are kept in
`~/.local/share/linux-setup/agent-skills` (Windows:
`%LOCALAPPDATA%\linux-setup\agent-skills`). Claude Code needs its `claude`
command, on PATH or inside the VS Code extension; without it, run the script
again after installing Claude Code.

| Repository | What it is |
| --- | --- |
| `AgentMailNotifier` | Skill and Claude Code plugin to work with peers over Agent Mail and see new mail in the chat |
| `mcp_agent_mail_rust` | The Agent Mail server, pinned to the version running on linux0 (v0.3.41); not installed by the script |

```
git submodule add <url> agent/skills/repos/<name>   # add a skill
./agent/skills/install-skills.sh -n micro0          # dry run
./agent/skills/install-skills.sh micro0
```

### mail/: connect to Agent Mail

`connect-agent-mail.sh` connects the agents to the Agent Mail server on
linux0. It reads the shared token from the server's `agent-mail.env` and
stores it in the user's environment: on Windows the user variables
`HTTP_BEARER_TOKEN` and `AGENT_MAIL_URL`, on Linux `~/.config/agent-mail/env`
(mode 600), read from `~/.bashrc`. The token goes to the host on stdin, never
on a command line. It then registers the MCP server `agent-mail` in
`~/.claude.json`, `~/.codex/config.toml` and
`~/.config/opencode/opencode.json`, which name the token variable but do not
hold its value, installs `websockets` for the Codex watcher with pip, and
checks that the server answers. Restart VS Code (on a remote host, its
server) and the agents afterwards so that they see the new environment.

```
./agent/mail/connect-agent-mail.sh -n micro0
for h in micro0 micro1 micro2 gen0 gen1 linux1 linux2; do
  ./agent/mail/connect-agent-mail.sh $h && ./agent/skills/install-skills.sh $h
done
```
