## Where to put files

- Put the files you create where the user or the project tells you to.
- When no place is given, make a working directory for the task and keep
  everything you create there:
  `~/scratch/<category>/YYYY-MM-DD_<short-description>`. `~` is the home
  directory (`%USERPROFILE%` on Windows), the date is today's, and the
  description is a few lowercase words joined by hyphens, for example
  `~/scratch/analysis/2026-12-12_isomer-decay-fit`. `<category>` is one of:
  - `document`: write-ups, reports, slides and figures for them;
  - `calculation`: simulations and numerical models;
  - `analysis`: processing and fitting of measured data;
  - `measurement`: data taking, including scripts and the data they record.
  When you continue an earlier task, reuse its directory.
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
  into the working directory or into `~/.cache/<name>`. Point tools there
  when they would otherwise use `/tmp` (for example `TMPDIR`, `GOCACHE`,
  `GOTMPDIR`), and check the free space (`df -h`) before a large job.
  Delete what you created in temporary directories when you finish.
- Do not write into raw data directories, such as `D:\labscript\Experiments`,
  other than through the software that records the data.
- When you finish, tell the user the full path of the working directory.
