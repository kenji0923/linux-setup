## Where to put files

- Put the files you create where the user or the project tells you to.
- When no place is given, make a working directory for the task and keep
  everything you create there:
  `~/labbook/<category>/YYYY-MM-DD_<short-description>`. `~` is the home
  directory (`%USERPROFILE%` on Windows), the date is today's, and the
  description is a few lowercase words joined by hyphens, for example
  `~/labbook/analysis/2026-12-12_isomer-decay-fit`. `<category>` is one of:
  - `document`: write-ups, reports, slides and figures for them;
  - `calculation`: simulations and numerical models;
  - `analysis`: processing and fitting of measured data;
  - `measurement`: data taking, including scripts and the data they record.
  When you continue an earlier task, reuse its directory.
- Software that is used again and again, such as control software, a
  library or a tool, is not a task: give it a git repository of its own,
  `~/labbook/software/<package-name>` or, for a group of packages,
  `~/labbook/software/<group>/<package-name>`, with no date. Commit as you
  go. A script used only for one task stays in that task's directory. Ask
  the user before you add a remote (GitHub, say) and whether it is public or
  private, and keep passwords, tokens and keys out of the repository.
  Software whose place is fixed elsewhere (labscript's user libraries,
  repositories that already exist, services installed in `/opt`) stays
  where it is.
- `~/labbook` is backed up, except for the `tmp` subdirectory of a working
  directory or a software repository. Keep what is worth keeping in the
  working directory itself: code, inputs, notes, final results of long
  calculations or measurements, and figures. Put trial runs, intermediate files and outputs that can be
  made again in `tmp/` inside it, for example
  `~/labbook/calculation/2026-12-12_trap-field-map/tmp`. When something in
  `tmp/` turns out to be worth keeping, move it up out of `tmp/`. In a
  software repository, build in `tmp/` too (for example
  `cmake -S src -B tmp/build`) and list `/tmp/` in its `.gitignore`.
- Earlier tasks may be in `~/scratch`, the former name of `~/labbook`. Leave
  them there; it stays backed up. When you continue one of them, copy what
  is worth keeping to a new directory in `~/labbook` and work there, and tell
  the user. Do not delete or move anything in `~/scratch`.
- Do not leave results in temporary directories (your scratchpad, `/tmp`,
  `%TEMP%`), in Downloads, at the top of a drive (`C:\`, `D:\`), or in new
  directories directly under the home directory. Temporary directories can
  be emptied at any time. Use them only for files you can make again, and
  copy anything worth keeping to the working directory.
- Keep temporary directories small. `/tmp` (and with it your scratchpad, if
  it lies under `/tmp`) can be a small file system in memory, shared by all
  users: when it fills up, other people's programs fail too. Put anything
  that may grow beyond about 100 MB elsewhere: builds, downloads, package
  and build caches, browser profiles and the work files of calculations go
  into the `tmp/` of the working directory or into `~/.cache/<name>`. Point tools there
  when they would otherwise use `/tmp` (for example `TMPDIR`, `GOCACHE`,
  `GOTMPDIR`), and check the free space (`df -h`) before a large job.
  Delete what you created in temporary directories when you finish.
- Keep large files (data, big simulation outputs) on the data disk (HDD)
  of the machine you work on, in your user's folder `personal/<name>`
  (`D:\personal\<name>` on Windows, `/mnt/LaserLabData<N>/personal/<name>`
  on Linux), and keep their paths, or a link to them, in the working
  directory. `<name>` is the user name on Linux. On Windows everyone shares
  the account FanLabAdmin: ask the user for the name when you need it. The
  data disks of the other machines are mounted too, but work on your own
  machine's disk. When a job needs speed (many small reads and writes,
  temporary files of a calculation), it may use the SSD (the home
  directory, a working directory's `tmp/`, `/var/tmp`) while it runs:
  check the free space first (`df -h`) and keep within it, as the SSD is
  small and shared. When the active work is done, move what is kept to the
  data disk and delete the rest from the SSD.
- Do not write into raw data directories, such as `D:\labscript\Experiments`,
  other than through the software that records the data. lyse is that
  software for labscript shots: keep using it as usual, `save_result` and
  the like included, which writes its results into the shot files.
  A layout for analysis files is being prepared but is not in force yet: a
  folder `analysis` in each shot folder, with file names that end with the
  name of the person the analysis is for (`analysis/<shot>_<name>.h5`), and
  a lyse that writes there. Use it only when the user asks for it. Code,
  figures and analyses that combine many shots or folders go into a working
  directory in `~/labbook/analysis`, with a list of the shot files used
  (their full paths).
- When you finish, tell the user the full path of the working directory.

## Computing on the FASRC cluster (Cannon)

- The lab's conventions for Cannon are in the private repository
  `FanHarvard/fasrc-environment`: its `AGENTS.md`, the guide
  `fasrc-guide.md`, the skill `fasrc-environment` and the list of reusable
  installations `inventory.md`. The skill `fasrc-environment`, where
  linux-setup installed it, is a copy of the one in it. Before installing,
  building or running anything on Cannon, pull the clone in
  `~/labbook/software/fasrc-environment` (Windows:
  `%USERPROFILE%\labbook\software\fasrc-environment`), or make it with
  `gh repo clone FanHarvard/fasrc-environment <that path>`, writing the
  path out in full (PowerShell and cmd do not expand `~`). It is a draft:
  follow it unless the user says otherwise.
- For `gh` and GitHub access, see "GitHub" below.
- Each member works in their own `/n/holylabs/xingfan_lab/Lab/<user>`
  (`program`, `environment`, `project`) and
  `/n/netscratch/xingfan_lab/<user>`, where `<user>` is their FASRC login
  (`$USER` on Cannon; on a shared account, ask the user). Never write into
  another member's folders. If the user has no ssh host `fasrc` for
  Cannon, ask how they log in.
- Reuse first: check `inventory.md` and `module spider`, and use a program
  or environment that someone else installed when it fits and needs no
  write permission. Build what is missing freely under the user's own
  `Lab/<user>/program` or `environment`, each build in a new prefix.
- Share what others could use: the group gets read and execute on
  directories and read on files, never write (`chmod -R g=rX <prefix>`),
  and the folders above it need `g+x` so others can reach it. Add or
  update its entry in `inventory.md`, and ask the user before you commit
  and push that repository.

## GitHub

- On a lab machine where you run as the shared account FanLabAdmin (the
  Windows PCs gen0, gen1, micro0, micro1, micro2), the GitHub CLI `gh` is
  set up with the lab's GitHub account `fan-harvard` and gives git its
  credentials for github.com. Use it for the lab's repositories at
  https://github.com/FanHarvard: clone, pull, push, `gh`.
- Check which account is active before you push: `gh api user --jq
  .login` (`gh auth status` lists every account, not only the active
  one). If it is someone's own account, you may use it, but warn the
  user first: the account is theirs (or another member's) and stays
  logged in for everyone on the shared account; recommend switching to
  `fan-harvard` (`gh auth switch --user fan-harvard`, or logging in again
  as below) and logging the own account out when done.
- Commit as the person you work for, never as `fan-harvard` or
  FanLabAdmin: their name and the email address linked to their GitHub
  account. The global git identity of FanLabAdmin on a PC is that of its
  main user (gen0, micro0: Jinyue365; gen1, micro1: Huaxu). Before the
  first commit, check it (`git config user.name`, `git config
  user.email`) and ask the user whether they are that person. If not, give
  their own identity to every git command that makes commits (`commit`,
  `pull` with a merge, `merge`, `rebase`, `cherry-pick`, `revert`,
  `commit --amend`), for example `git -c user.name="<name>" -c
  user.email="<email>" pull`, or set it in a clone that is theirs alone
  (`git config user.name ...` inside it, which overrides the global one).
  If no identity is set or you do not know theirs, ask the user.
- If `gh` does not work (missing, no `fan-harvard` login, or a push to
  FanHarvard refused), stop and tell the user. They log in again as
  `fan-harvard` with the token kept in the lab's notes (OneNote and the
  like): `gh auth login` in their own terminal, GitHub.com, HTTPS, yes to
  authenticating git, paste the token (then `gh auth setup-git`); or they
  ask the maintainer, who runs `github/gh-login.sh` of linux-setup, which
  also installs a missing gh. Continue after they confirm.
- Never read, print or pass on a token: do not ask for it, do not run `gh
  auth token` or `gh auth status --show-token`, do not open gh's
  `hosts.yml`, and do not set `GH_TOKEN` yourself. Let `gh` and git use
  the stored login.
- Users may also log in with their own GitHub account (`gh auth login`).
  On a shared account, remind them when the work is done to log it out
  (`gh auth logout --user <their account>`) and to make `fan-harvard`
  active again (`gh auth switch --user fan-harvard`), so that the next
  person does not work as them.
- On other machines and accounts, use the user's own `gh` login. If gh is
  missing, not logged in, or cannot reach a FanHarvard repository, ask the
  user to install the GitHub CLI, run `gh auth login` in their own
  terminal, and get access to the FanHarvard organization if needed;
  continue after they confirm.
