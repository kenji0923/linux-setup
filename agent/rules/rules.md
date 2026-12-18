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
- If `gh` is missing, not logged in (`gh auth status`) or cannot see
  FanHarvard, ask the user to make it usable: install the GitHub CLI, run
  `gh auth login` in their own terminal (in Claude Code, `! gh auth
  login`), and get access to the FanHarvard organization if needed.
  Continue after they confirm; never ask for their token. On an account
  that several people share (FanLabAdmin on the Windows PCs), tell them
  that the login then works for everyone on that account and commits and
  pushes as them, and suggest `gh auth logout` when they are done.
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
