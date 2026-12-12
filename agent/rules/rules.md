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
- Do not write into raw data directories, such as `D:\labscript\Experiments`,
  other than through the software that records the data.
- When you finish, tell the user the full path of the working directory.
