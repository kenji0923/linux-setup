# linux-setup

Scripts for setting up Linux machines.

## disable-sleep.sh

Disables suspend and hibernate on this machine or a remote host. It masks the systemd sleep
targets (`sleep`, `suspend`, `hibernate`, `hybrid-sleep`), and on machines with GDM it also sets
the login screen not to suspend when idle (`/etc/dconf/db/gdm.d/90-disable-sleep`). Useful for
machines used remotely, where the GDM login screen would otherwise suspend the machine after
15–20 minutes when nobody is logged in at the console. With only the targets masked, the login
screen keeps trying and logs `Error calling suspend action` each time.

```
./disable-sleep.sh             # this machine
./disable-sleep.sh user@host   # remote host
```

sudo prompts for a password on the machine being changed. Each target should then be
reported as `masked`, and the login screen setting as `'nothing'`. The login screen picks the
setting up at its next start (a reboot, or after a logout at the console).

To undo:

```
ssh -t user@host 'sudo systemctl unmask sleep.target suspend.target hibernate.target hybrid-sleep.target; sudo rm /etc/dconf/db/gdm.d/90-disable-sleep && sudo dconf update'
```

## network/

`split-dns.sh` sets up split DNS on a Linux machine with two networks
(NetworkManager): queries for chosen domains go to one DNS server, all
others to the DNS servers as before. On the lab machines, `*.localnet` goes
to linux0 (192.168.1.5) and everything else to the Harvard servers. Without
it, the Harvard servers come first in the list and their "no such name" for
`linux0.localnet` ends the lookup.

The DNS server for the domains is that of a connection, from its DHCP lease
(`-c connection`), or a fixed address (`-s server`) for a connection without
one. NetworkManager runs its own dnsmasq (`dns=dnsmasq`) for this; it is
restarted or reloaded, and the connections stay up.

```
./network/split-dns.sh -n -d localnet -c LaserLabLAN linux2     # dry run
./network/split-dns.sh -d localnet -c LaserLabLAN -t linux0.localnet linux2
./network/split-dns.sh -d localnet -s 192.168.1.5 -t gen0.localnet linux0
./network/split-dns.sh -r -d localnet -c LaserLabLAN linux2     # undo
```

`-d` and `-t` (names to look up as a check) can be repeated. linux0, the DNS
server itself, was set up by hand the `-s` way
(`/etc/NetworkManager/dnsmasq.d/20-localnet.conf`); the script finds that
file and leaves it.

## firewalld/

Custom firewalld services, so that `firewall-cmd --list-services` shows what
each open port is for. `services/common` holds those opened on every
machine:

| Service    | Ports          | Purpose                    |
|------------|----------------|----------------------------|
| `smb`      | 445/tcp        | SMB file sharing           |
| `rdp-full` | 3389/tcp, udp  | Remote Desktop             |
| `rustdesk` | 21118/tcp      | RustDesk direct IP access  |

`firewalld/open-ports.sh` installs services to `/etc/firewalld/services/`
and enables them permanently in a zone (default `public`), on this machine or
on a remote host over ssh. Without `-s` it handles every service in
`services/common`. `-s` also takes the path of a service file kept with the
program that needs the port, such as the backup dashboard of
`backup/vss-restic-backup/monitor`. sudo prompts for a password on the
machine being changed.

```
./firewalld/open-ports.sh             # this machine
./firewalld/open-ports.sh user@host   # remote host
./firewalld/open-ports.sh -z internal \
  -s backup/vss-restic-backup/monitor/backup-dashboard.xml   # lab network only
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

## compute/

Installs the computing environment of linux0 (AlmaLinux 10) on another
machine: the system-wide part, installed as root. Versions are pinned in
`compute/system.sh`; everything goes into `/opt/<name>`. Per-user tools (roothelper, CalculiX, Python environments,
...) are left to each user.

```
./compute/install-system.sh user@host   # as root via sudo
./compute/install-system.sh             # this machine
./compute/install-system.sh -n host     # dry run: what would be done
./compute/install-system.sh -a linux0   # adopt what was installed by hand
```

Builds take hours; run them inside tmux or screen on the machine you start
them from, so that a dropped connection does not stop them. Each step is
skipped once done, so after a failure, fix the cause and run the script
again. A prefix that already exists but was not installed by the script is
left alone, unless `-a` is given and it matches what the script installs
(same version and build options; checked for PETSc, SLEPc, ROOT, Elmer and
ngspice): then it is recorded as installed and kept. linux0, set up by hand
before the script existed, is brought under it with `-a`; only what it lacks
(OpenMolcas, LAMMPS, SPARTA, gmsh, Palace) is built.

The script records the version and prefix of each step. After a version or
prefix is changed in the script, the next run installs the new one; an old
installation in another prefix stays until it is removed by hand. ROOT moved
from `/usr/local/root` (6.36.06) to `/opt/root` (6.40.06) this way; the old
one was removed from linux0 and linux2 on 2026-12-18. Elsewhere, remove
`/usr/local/root` once programs built against it have been built again.
An old installation in the same prefix stops the step, except for
OpenMolcas, which nothing is built against: the script builds the new one
and then replaces the old one. Its recorded version includes build options
added later (`v26.10-gen1int`), so linux0's OpenMolcas, built without
Gen1Int, is rebuilt in place by the next run.

| What                                                     | Where                          |
|----------------------------------------------------------|--------------------------------|
| Development RPMs (MPI, BLAS/LAPACK, MUMPS, Hypre, HDF5, Qt, TeX Live, ...) from AlmaLinux, CRB and EPEL | |
| PETSc 3.25.1, complex, 64-bit indices, OpenMP; opt and debug arches | `/opt/petsc`          |
| SLEPc 3.25.1 on the PETSc above                          | `/opt/slepc`                   |
| ROOT 6.40.06                                             | `/opt/root`                    |
| Elmer 26.2 with MPI, MUMPS, Hypre, ElmerGUI              | `/opt/elmerfem`                |
| ngspice 45.2                                             | `/opt/ngspice`                 |
| OpenMolcas 26.10 with OpenMP, HDF5, Libxc, Gen1Int (for MXTC; GPL, so do not give the binaries to others) and the ILP64 OpenBLAS; no MPI | `/opt/OpenMolcas`  |
| LAMMPS stable 30Sep2026 update 2 (`lmp`) with MPI and OpenMP, the packages of the `most` preset, FFTW3; default integer sizes (smallbig) | `/opt/lammps` |
| SPARTA 27Aug2026: `spa_mpi`, and `spa_kokkos_omp` for OpenMP threads (Kokkos); default integer sizes (BIG) | `/opt/sparta` |
| gmsh 4.15.2, the official Linux SDK: GUI, OpenCASCADE, OpenMP, Python/C/C++ API | `/opt/gmsh` |
| Palace 0.20.0 with MPI and OpenMP, SuperLU_DIST and MUMPS, with its own MFEM, Hypre, PETSc, SLEPc | `/opt/palace` |
| DIRAC 26.1 (`pam`, `pam-dirac`) with Open MPI, OpenMP, HDF5, PElib and OpenBLAS; 32-bit integers; no ExaCorr | `/opt/dirac` |

DIRAC is built with MPI because KRCI with LUCIAREL (with `.MHYP` for
magnetic hyperfine constants and `.OMEGAQ` for Ω of linear molecules) stops
without it, and with 32-bit integers like the Open MPI of the RPMs: 64-bit
integers over that MPI broke X2C in KRCI. The cost, by DIRAC's
documentation: no LUCITA (the non-relativistic CI) and at most 16 GB of
memory per MPI process. ExaCorr is off, as its TAPP library breaks `make
install`; RELCCSD is there. `pam` starts `dirac.x` with `mpirun` (one
process; `--mpi=N` for more), so it needs the Open MPI module, which
`compute.sh` loads. `compute.sh` also adds `/opt/dirac/bin` to `PATH` and
sets `DIRAC_TMPDIR=/var/tmp/$USER/dirac`, under which `pam` makes the
scratch directory of each run (`$USER/DIRAC_<input>_<molecule>_<pid>`);
without it, `pam` would use `~/DIRAC_scratch_directory`. Give the memory
with `--mw`/`--aw` or `--gb`/`--ag`, and the threads of each process with
`OMP_NUM_THREADS`.

Log: `/var/log/linux-setup-compute.log` on the target.

The script sets up no user. Each user who wants these tools runs
`compute/setup-user.sh`, as that user, then logs in again. It writes the
environment to `~/.config/linux-setup/compute.sh` and adds to `~/.bashrc`,
between marker lines, a few lines that load that file:

```
./compute/setup-user.sh -n user@host    # show the changes
./compute/setup-user.sh user@host       # write or update compute.sh
./compute/setup-user.sh -r user@host    # remove compute.sh and the lines
```

`-c name` uses `~/.config/<name>` instead of `~/.config/linux-setup`.

The environment (in `compute/bashrc.sh`) sources ROOT's `thisroot.sh`, sets
`PETSC_DIR`, `SLEPC_DIR`, `PETSC_ARCH` (unless set; `arch-linux-c-opt`),
`PETSC_ARCH_OPT` and `PETSC_ARCH_DEBUG` (the names of the two builds),
loads the Open MPI module, sets `MOLCAS` and `MOLCAS_WORKDIR`, and adds
Elmer, ngspice, OpenMolcas, LAMMPS, SPARTA, gmsh and Palace to `PATH` and
gmsh to `PYTHONPATH`, each only when it is installed, so the same loading
lines work on every machine. Running the script again rewrites `compute.sh`;
old files are kept in `~/.cache/linux-setup/`. When `~/.bashrc` is a link
(into a dotfiles repository), the file it points to gets the few loading
lines, while the environment itself stays in `compute.sh`, out of the
repository; commit or revert the lines there. An older
version put the whole environment in `~/.bashrc`; running the script again
replaces it with the loading lines.

Not covered: SIMION, which is licensed; install it by hand as below.

### SIMION by hand

linux2 has the SIMION 8.1 command-line build for Linux (no GUI, built on
Ubuntu 26.04 for x86-64) in `/opt/simion-ubuntu2604-20260528`, with a link
`/usr/local/simion-ubuntu2604-20260528` for scripts that use the old path
(linux0 had it there; it goes from linux0 once linux2 takes over the
computing). New installations go into `/opt/simion-<build>`. The directory can be moved:
SIMION finds its key and Lua libraries next to the executable. It
needs only the C, C++ and OpenMP runtime libraries, which the `rpm` step
installs.

1. Get the Linux build and the license key (`simion.key`) for the machine
   from the lab's SIMION license. Neither goes into this repository.
2. Unpack the build as root into `/opt/simion-<build>`, named after the
   build. It holds the `simion` executable, the `lua`
   wrapper, `sltools`, `lib/` (Lua libraries), `examples/` and
   `luamodules-docs/`. Keep the files owned by root, readable by everyone.
3. Put `simion.key` next to the `simion` executable, mode 644. SIMION
   reads it from there.
4. Check it:

   ```
   /opt/simion-<build>/simion --nogui lua -e 'print("ok")'
   ```

   It prints `ok` without a license message.

Users run it by its full path or add the directory to `PATH` in `~/.bashrc`.
Run it with `--nogui`; `lua` in the same directory runs
`simion --nogui lua`. SIMION keeps temporary files in `~/.simion` of each
user.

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

### Readable home directories

`open-homes.sh` lets every user read the home directories of the given users
(default kshu, FanLabAdmin, jinyue, huaxu), while secrets stay private:

```
./users/open-homes.sh -n linux0                          # dry run
./users/open-homes.sh linux0
./users/open-homes.sh -u kshu,FanLabAdmin,jinyue linux1
```

The home itself becomes enterable and listable by its group and others
(r-x; an ACL on it is kept). Where people keep their files (paths without a
dot file or directory in them: work, Documents, ...), the group and others
may read every file and enter every directory, also those that were 600 or
700. Below dot files and directories, where programs write, others get only
what the group has, so what a program made owner-only (ssh keys, tokens,
browser cookies) stays so. Known places of secrets (`~/.ssh`, `~/.gnupg`,
keyrings, browsers, `~/.config/{rclone,gh,restic-backup,containers}`,
`~/.claude`, `~/.codex`, `~/.cache`, shell histories, vim undo and backup
files) are closed to others, and files named like secrets (`.env`, `*.key`,
`*.pw`, `*secret*`, `*token*`, `key4.db`, `Cookies`, ...) are never opened
and are closed to others; the owner and the group keep their access.
Nothing becomes writable.

New files follow the umask: the default 022 lets the group and others read
them, and the script reports users whose startup files set a stricter one.
It sets `HOME_MODE 0755` in `/etc/login.defs`, so that new users get open
homes. Programs that write files as 600 are not affected by the umask; run
the script again now and then.

## remote-desktop/

`remote-login.sh` lets every user log in to a Linux machine over Remote
Desktop (RDP) with GNOME's Remote Login: the client first gives the
machine's shared RDP user name and password, then each user logs in at the
login screen with their own account and gets a desktop of their own. It
installs gnome-remote-desktop, makes a TLS certificate, asks for the shared
credentials when none are set (`-c` to set new ones), hides the shutdown
buttons and the user list of the login screen, and opens RDP in the
firewall's default zone.

```
./remote-desktop/remote-login.sh -n linux0     # look (linux0 is set up)
./remote-desktop/remote-login.sh linux2
```

## storage/

Lab data disks: the HDDs for big data (`/mnt/LaserLabData2` on linux0,
`/mnt/LaserLabData3` on linux2). Only root adds or removes entries at the top
of a disk; everyone keeps their files in `<disk>/personal/<user>`.

`data-disk.sh` formats an empty disk and mounts it at boot (GPT, one
partition, xfs by default, `/etc/fstab` by UUID with `nofail`). It stops if
the disk has partitions, a file system or any other signature, and asks for
the disk's serial number before it erases anything:

```
./storage/data-disk.sh -n /dev/sda /mnt/LaserLabData3 linux2   # check only
./storage/data-disk.sh /dev/sda /mnt/LaserLabData3 linux2
```

`personal-dirs.sh` sets the layout: the top folder and `personal` become
root:root 0755, and each user (default kshu, FanLabAdmin, jinyue, huaxu) gets
`personal/<user>`. A folder `<disk>/<user>` that the user already owns is
moved there (a rename, instant) and replaced by a link, so old paths keep
working. Entries already at the top are left as they are.

```
./storage/personal-dirs.sh -n /mnt/LaserLabData2                # dry run
./storage/personal-dirs.sh /mnt/LaserLabData2
./storage/personal-dirs.sh /mnt/LaserLabData3 linux2
```

New top-level folders (for a service, a shared data set) are made by an
administrator: `sudo mkdir /mnt/LaserLabData2/<name>`, then `chown` it to its
owner.

Every machine reaches the `personal` folder of every data disk. The disks,
their hosts and the Windows drive letters are in
`private/storage/data-disks.yaml`. `personal-mounts.sh` runs on each Linux
machine: it exports the machine's own `personal` over NFS to the other Linux
machines (user ids are the same there, so ownership holds) and mounts the
others at `/mnt/LaserLabData<N>/personal`, Linux disks over NFS and Windows
disks over CIFS, as automounts with `nofail`. `personal-drives.sh` maps them
on a Windows machine as drive letters (H: to K:); the Linux disks are
reached through the Samba shares `LaserLabData<N>-personal`
(`samba/enable-samba.sh`, with `private/samba/<host>.yaml`).

```
./samba/enable-samba.sh linux0                 # LaserLabData2-personal
./samba/enable-samba.sh linux2                 # LaserLabData3-personal
./storage/personal-mounts.sh -n linux2         # look first
./storage/personal-mounts.sh linux0
./storage/personal-mounts.sh linux2
for h in gen0 gen1 micro0 micro1 micro2; do ./storage/personal-drives.sh "$h"; done
```

## packages/

`packages.yaml` is a distribution-independent package list: each key is a
logical package (such as `xauth` or `opengl`) with its package names per
distribution family, its development packages and the repositories it
needs. `install-packages.sh` picks the names for the target from its
`/etc/os-release` and installs them with its package manager. The `rhel`
family (AlmaLinux, Rocky, RHEL) is filled in for every package, and `debian`
(Debian, Ubuntu, WSL's Ubuntu) for the `tools` and `build` sets; see the
comment at the top of `packages.yaml` for the format.

```
./packages/install-packages.sh -l                        # list sets and packages
./packages/install-packages.sh -n -s x11 linux2          # dry run
./packages/install-packages.sh -s x11 linux2             # X11 for ssh -X
./packages/install-packages.sh -d -s x11-libs linux2     # with headers
./packages/install-packages.sh -s tools linux2           # gh, tmux, git, curl, Python, ...
./packages/install-packages.sh -s tools -s build         # this machine, e.g. WSL: what the dotfiles installer needs
./packages/install-packages.sh -d -s all linux2          # everything
```

The `x11` set makes `ssh -X host xterm` work and gives GUI programs their X
libraries, OpenGL and fonts. EL10 has no Xorg server and dropped xclock and
xeyes; use `xterm`, `xdpyinfo` or `glxgears` to check the connection.

The `tools` set has the GitHub CLI `gh` (from EPEL; sign in with `gh auth login`) and `tmux`.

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

Users listed under `random_password_users` get a random Samba password
instead of being asked for one. It is written to `~/samba-password.txt`,
which only the user can read; they change it with `smbpasswd` on that
machine and delete the file.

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
`~/labbook/<document|calculation|analysis|measurement>/YYYY-MM-DD_<description>`,
and not in temporary directories, Downloads or drive roots. Software used
again and again (control software, libraries, tools) gets a git repository
of its own, `~/labbook/software/[<group>/]<package-name>`, built in its
`tmp/`. `~/labbook` is backed up except for the `tmp` folder of each working
directory or repository, which holds trial runs, builds and files that can
be made again. `~/scratch`, its former name, is
left as it is and stays backed up; agents copy what they continue from there
into `~/labbook`.

The rules sit between marker lines, so after editing `rules.md`, run the
script again to replace them; the rest of each file is kept. They are also
copied to `~/.config/linux-setup/agent-rules.md` (`-c name` for another folder).
A file that is a symbolic link, for example into a dotfiles repository, is
written through the link; commit or revert the change in the repository.

On Linux, `-u` changes the files of other users with sudo, without their
passwords: for each user, the script switches to that user before it touches
a file, so the files stay theirs and a link leads only where they could write.

```
./agent/rules/add-rules.sh -n micro0     # dry run: which files would change
for h in micro0 micro1 micro2 gen0 gen1; do ./agent/rules/add-rules.sh $h; done
./agent/rules/add-rules.sh -u FanLabAdmin,jinyue,huaxu linux0   # Linux, sudo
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
again after installing Claude Code. Directories `.agents` and `.claude` of a
repository (its links for agents working inside it) are not copied.

| Repository | What it is |
| --- | --- |
| `AgentMailNotifier` | Skill and Claude Code plugin to work with peers over Agent Mail and see new mail in the chat |
| `fasrc-environment` | Skill and Claude Code plugin with the lab's conventions for the FASRC cluster Cannon ([FanHarvard/fasrc-environment](https://github.com/FanHarvard/fasrc-environment), private: cloning it needs access to FanHarvard) |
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
hold its value, installs `websockets` for the Codex watcher with pip
(`--user`), and checks that the server answers. Over ssh, an administrator
on Windows runs elevated, and Windows does not let elevated programs follow
the folder link that scoop makes for a Python's `site-packages` ("untrusted
mount point"), so pip seems missing there; the script then uses pip from
`scoop\persist\<python>\Lib\site-packages` directly. Restart VS Code (on a remote host, its
server) and the agents afterwards so that they see the new environment.

```
./agent/mail/connect-agent-mail.sh -n micro0
for h in micro0 micro1 micro2 gen0 gen1 linux1 linux2; do
  ./agent/mail/connect-agent-mail.sh $h && ./agent/skills/install-skills.sh $h
done
```

Anyone whose linux0 account is in the group FanLabAdmin (or who can log
in as FanLabAdmin) can also do it for themselves, on their own Linux
machine, from a fresh clone (only the public submodule AgentMailNotifier is
needed). `-s` says where to read the token over ssh; the default is the ssh
alias `linux0`.

```
git submodule update --init agent/skills/repos/AgentMailNotifier
./agent/mail/connect-agent-mail.sh -s <you>@192.168.1.5
./agent/skills/install-skills.sh
# Harvard network: -s <you>@140.247.108.25 -u http://140.247.108.25:8765/mcp/
```

## github/

`gh-login.sh` logs the GitHub CLI (`gh`) of the shared account FanLabAdmin
in with the lab's GitHub account `fan-harvard`, on the lab PCs over ssh (or
this machine), makes it git's credentials for github.com (`gh auth
setup-git`), and checks the result: `gh api user`, `gh repo view` of a
private FanHarvard repository, and `git ls-remote` over https. The token is
typed in by hand once (hidden), checked with GitHub to belong to
`fan-harvard`, and sent to each host on ssh's stdin, never in a command
line or file. People commit under their own name and GitHub email (see
the agent rules); only the push credentials are shared.

```
./github/gh-login.sh -c gen0 gen1 micro0 micro1 micro2      # only check
./github/gh-login.sh -x -i gen0 gen1 micro0 micro1 micro2   # log in
```

`-x` logs out other accounts that gh holds there, `-i` installs gh with
scoop where it is missing, `-n` is a dry run, `-a`/`-r` change the account
and the repository checked. Run it in a terminal (it reads the token from
`/dev/tty`). gh keeps the token in the Windows Credential Manager when it
can, else (over ssh there is no keyring) in `%APPDATA%\GitHub
CLI\hosts.yml`, readable by FanLabAdmin; the script reports which. A token
that an earlier login on the desktop put in the keyring wins over that file
in desktop sessions and cannot be seen over ssh: if gh works over ssh but
not on the desktop, run `gh auth logout` there and this script again. The
script also shows the global git identity of the account, which commits
take unless the person's own is given (see the GitHub rules for agents).

## windows/

### Untrusted folder links (junctions)

Windows does not let elevated programs follow a directory junction that a
program without elevation made: it fails with error 448,
ERROR_UNTRUSTED_MOUNT_POINT ("The path cannot be traversed because it
contains an untrusted mount point"). An administrator's ssh session is
elevated (Windows OpenSSH gives an administrator a full, elevated token),
so everything run over
ssh, the agents and their tools included, cannot see such folders, while
the same folders work on the desktop. Scheduled tasks and services that run
with highest privileges are affected in the same way.

scoop, run from the desktop, makes such junctions: each app's `current`,
and links into `scoop\persist` such as a Python's `Lib\site-packages` and
`Scripts`. The case that showed it (2026-12-18): over ssh, scoop's Python
on gen0 said "No module named pip" although pip was installed, because it
could not see its site-packages. A survey that day found 17 such junctions
on gen0, 15 on gen1, 1 on micro0, 9 on micro1 and 9 on micro2; junctions
made over ssh (elevated) were fine.

`trust-links.sh` finds them (in scoop's `apps` and `persist`, at the top of
the home folder and of each fixed drive) and makes each again from the
elevated ssh session, with the same target, which makes it trusted.
`rmdir` removes only the junction, never the files of its target; a
junction whose target is not a folder on a local NTFS drive (for example
`D:\GoogleDrive`, a Google Drive volume) is only reported. A program
running from such a folder cannot open new files through it for the moment
it is made again. Run it again after scoop installed or updated apps from
the desktop, or update scoop apps over ssh instead.

```
./windows/trust-links.sh -n gen0   # list the untrusted junctions
./windows/trust-links.sh gen0      # make them again
```

Not run yet on any PC (2026-12-18). Until then, tools used over ssh work
around it; `agent/mail/connect-agent-mail.sh` uses pip from `scoop\persist`.

## backup/

Daily restic backups of the Windows and Linux machines with
[vss-restic-backup](https://github.com/kenji0923/vss-restic-backup) (the
submodule `backup/vss-restic-backup`), which reads the sources of a Windows
machine from a VSS snapshot. `deploy-backup.sh` sets up all profiles of a
machine.

All backups, Windows and Linux, go to the FASRC lab storage of the lab,
`sftp:restic-fasrc:/n/lab_storage/xingfan_lab/Lab/restic-backup/<host>/<name>`
(2 TiB, more to be bought when needed; with snapshots and disaster
recovery), written over sftp as kshu. Each machine logs in with an ssh key
of its own, comment `restic-backup@<host>`, used only by its backups. From
the Harvard network (140.247.108.x) FASRC takes the key without a second
factor. Until 2026-12 the Windows backups went to the Google shared drive
(`GoogleDrive:Data/SchiffMoment/vss-restic-backup`) and the Linux ones to
the FASRC Lab Directory (`/n/holylabs/xingfan_lab/Lab/restic-backup`); those
repositories were copied to lab storage with the same password, so the
profiles go on with the same snapshots.

One step by hand per machine: add its key to `~/.ssh/authorized_keys` of
kshu on FASRC. The first run of `deploy-backup.sh` makes the key, prints
the line to add, which starts with `restrict ssh-ed25519` and ends with
`restic-backup@<host>`, and stops at the login (on Windows it may take up
to two minutes to give up); run it again afterwards. The login and all
repositories are checked before any profile is written, so a run that stops
there leaves the backups as they were. A repository is
created only if it does not exist and its directory is missing or empty.

The check cannot tell a complete copy from a partial one: `restic cat
config` works as soon as `config` and `keys/` have been copied, and a backup
into a copy whose `data/` is not complete writes snapshots that point to
missing data. So move a machine only when its copies are final:

1. stop its old backups (Windows: `Disable-ScheduledTask` for each
   `Restic-*-<Host>` task; Linux: `systemctl disable --now restic-*.timer`),
   so that nothing more is written or pruned in the old repositories;
2. sync the copies of its repositories once more;
3. check each copy on FASRC, for example as kshu
   `restic -r /n/lab_storage/xingfan_lab/Lab/restic-backup/<host>/<name> check`,
   and compare `restic snapshots` with the old repository;
4. then run `deploy-backup.sh` for the machine; it enables the tasks or
   timers again, now on lab storage.

On Windows `deploy-backup.sh` works over ssh, as an administrator:

- installs restic with scoop if missing (and rclone, for a profile that
  still has an `rclone:` repository);
- puts `backup.py`, a profile `<host>-<name>.json` per profile and the
  repository password file in `C:\ProgramData\restic-backup`, readable only
  by SYSTEM, Administrators and the ssh user;
- makes the backup tasks' ssh key `C:\ProgramData\restic-backup\ssh\id_ed25519`
  and, readable by the same, an ssh configuration there (`ssh\config`: the
  host `restic-fasrc` with that key, its own `known_hosts`, `BatchMode`,
  `ConnectTimeout 10`) and an rclone configuration (`ssh\rclone.conf`: a
  remote `restic-fasrc` of type sftp with the same key and `known_hosts`,
  one connection). restic 0.20 hangs when it runs Windows' OpenSSH for an
  `sftp:` repository, so on Windows the repository becomes
  `rclone:restic-fasrc:/n/lab_storage/...` and restic reaches FASRC through
  rclone's own sftp client (restic option `rclone.args`, key `options` of the
  profile). One connection keeps to one FASRC login node: a directory made
  on one is not at once seen on another. Windows' OpenSSH logs in once with
  the key, to record the host key and to see that the key works. The user's
  own ssh settings, keys and rclone remotes play no part;
- creates missing repositories;
- registers a task `Restic-<Name>-<Host>` per profile. It uses S4U logon, so
  it runs while the user is logged off and needs no stored password.

On Linux the backups run as root, so that they read every file whatever the
permissions of the homes. `deploy-backup.sh` works with sudo, over ssh or on
this machine:

- installs restic with dnf if missing (and rclone, for an `rclone:`
  repository), and finds a Python of 3.10 or newer for `backup.py`;
- puts `backup.py` in `/usr/local/lib/restic-backup`, a profile
  `<host>-<name>.json` per profile in `/etc/restic-backup` (readable by all)
  and the repository password in `/var/lib/restic-backup`, readable by root
  only;
- makes root its own ssh key `/etc/restic-backup/ssh/id_ed25519` and the ssh
  host `restic-fasrc` in `/etc/ssh/ssh_config.d/50-restic-backup.conf`;
- creates missing repositories;
- installs and enables `restic-<name>.service` and `restic-<name>.timer` per
  profile, and disables a user timer of the same name set up by hand
  earlier. The logs in `/var/log/restic-backup` are readable by the group
  FanLabAdmin, for the backup monitor.

The password goes over ssh's stdin into a file that only the login user can
read; the root step reads it and deletes it.

The backup monitor (`backup/vss-restic-backup/monitor`, on linux0 as
FanLabAdmin) reads the repository of each profile from the profiles on the
machines, so it follows the move once the machines are deployed again. It
opens all repositories, Windows and Linux, through FanLabAdmin's ssh host
`restic-fasrc` on linux0 (key `id_fasrc_monitor`), and tells the free space
on lab storage from FASRC's quota file or, where that has no quota for the
path, with `df` (`"destination_space": {"restic-fasrc": "vast-quota"}`).

A profile with `inventory: true` (the `system` profiles) runs
`backup/machine-inventory.sh` before each backup. It writes what the machine
has installed and enabled into `/var/lib/restic-backup/inventory`, which is
backed up with the rest: the packages installed with dnf, all RPMs with
versions, the repositories, the enabled services and user timers, SELinux
changes, disks, network, firewall and kernel modules. The `install-*` scripts
set up a new machine; the backup brings back this one. To rebuild: install the
release in `os-release.txt`, restore `/etc/yum.repos.d`, run
`dnf install $(cat dnf-userinstalled.txt)`, then restore `/usr/local`, `/opt`
and the changed files of `/etc` one by one, not all of `/etc` over the new
system (disk UUIDs, `machine-id` and network names differ).

The settings are private. `private/backup/<host>.yaml` lists the profiles of
a host and their sources; `private/backup/defaults.yaml` holds the rest:
the repository on lab storage and its ssh host (`ssh_hosts`), the daily run
at 01:00, retention (the latest snapshot of every day, forever) and, per
profile name, the excludes. A host file can override any of these for one
profile. The repository password (and the rclone remote of an `rclone:`
repository) is copied from gen0 over ssh, on stdin, never on a command
line. For Linux, the
keys under `linux:` in `defaults.yaml` replace the Windows paths, and
`linux.profiles` holds the excludes per profile name.

| Profile | Hosts | Sources |
| --- | --- | --- |
| `home` | all | `C:\Users\FanLabAdmin` without programs, caches and most of AppData (with the agents' work in `AppData\Local\Temp\claude`, and the Claude Code and Codex histories), plus data folders at the top of C: on micro0 and gen0 |
| `labscript` | gen0, gen1 | `D:\labscript` |
| `wavemeter` | linux0 | `/mnt/LaserLabData2/HighFinesseFringeData`, where the WS-U controller archives the HighFinesse fringe patterns |
| `data` | linux0 | The rest of Data2: `jinyue`, `personal`, `ldcon-archive`, and the databases from their backups (`victoria-metrics_backup`, `influxdb_backup`) |
| `system` | linux0, linux1 | What is needed to bring the machine back: `/etc`, `/usr/local`, the lab programs in `/opt` with their environments, the inventory of what is installed and enabled; on linux0 also the Grafana and Kea data |
| `homes` | linux0, linux1 | `/home` without caches and programs that can be installed again |
| `analysis` | linux0 | The analysis folders in `/mnt/LaserLabData2/labscript`; the raw shots there are mirrored from gen0 and gen1, which back them up |

To see what a machine backs up, read its YAML file, run `-p`, or look at
`C:\ProgramData\restic-backup\*.json` or `/etc/restic-backup/*.json` there.

```
./backup/deploy-backup.sh -p gen0    # print the profiles
./backup/deploy-backup.sh -n gen0    # dry run
./backup/deploy-backup.sh gen0
./backup/deploy-backup.sh -n linux1  # Linux: sudo asks for the password
```
