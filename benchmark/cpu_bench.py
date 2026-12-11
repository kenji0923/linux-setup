#!/usr/bin/env python3
"""Measures CPU speed with the 7-Zip built-in benchmark.

Runs `7zz b` twice: with one thread (single-core speed) and with all threads
(multi-core speed). The rating is in MIPS, the unit of the 7-Zip results
that are published for many CPUs, so the numbers can be compared directly.
Prints a summary and saves it with the full 7-Zip output.

Run as root (to install 7zip from EPEL), normally through cpu-bench.sh.

Usage: cpu_bench.py <txt> <passes>
"""

import os
import re
import shutil
import subprocess
import sys


def Find7Zip():
  for name in ('7zz', '7z', '7za'):
    if shutil.which(name):
      return name
  return None


def Ensure7Zip():
  if Find7Zip():
    return Find7Zip()
  print('Installing 7zip from EPEL...', flush=True)
  subprocess.run(['dnf', 'install', '-y', 'dnf-plugins-core'], check=True)
  subprocess.run(['dnf', 'config-manager', '--set-enabled', 'crb'],
                 check=True)
  subprocess.run(['dnf', 'install', '-y', 'epel-release'], check=True)
  subprocess.run(['dnf', 'install', '-y', '7zip'], check=True)
  program = Find7Zip()
  if not program:
    sys.exit('7zip was installed but no 7zz, 7z or 7za was found.')
  return program


def Bench(program, threads, passes):
  """Runs the benchmark; returns (output, {compress, decompress, total})."""
  command = [program, 'b', str(passes)]
  if threads:
    command.append(f'-mmt{threads}')
  run = subprocess.run(command, capture_output=True, text=True)
  if 'ERROR' in run.stdout + run.stderr:
    # 7-Zip checks every decompressed block; a mismatch means the CPU or
    # memory computed or stored a wrong result.
    print(' DATA ERROR', flush=True)
    sys.exit(f'\nVERDICT: HARDWARE ERROR. {" ".join(command)} reported '
             f'"{(run.stdout + run.stderr).split("ERROR")[0].split()[-1]} '
             f'ERROR": the data came back wrong. The machine is not stable;'
             f' suspect the memory settings (EXPO/XMP) or CPU overclocking'
             f' (PBO, Curve Optimizer) first.')
  if run.returncode != 0:
    sys.exit(f'{" ".join(command)} failed:\n'
             f'{run.stderr.strip() or run.stdout.strip()}')
  output = run.stdout
  # Avr:  [speed] usage R/U rating  |  [speed] usage R/U rating
  # Tot:  usage R/U rating
  # The rating is the last number on each side.
  average = re.search(r'^Avr:([ \d]+)\|([ \d]+)$', output, re.M)
  total = re.search(r'^Tot:([ \d]+)$', output, re.M)
  if not average or not total:
    sys.exit(f'Could not read the 7-Zip result:\n{output}')
  return output, {
      'compress': int(average[1].split()[-1]),
      'decompress': int(average[2].split()[-1]),
      'total': int(total[1].split()[-1])}


def main():
  txt_path, passes = sys.argv[1], int(sys.argv[2])
  if os.geteuid() != 0:
    sys.exit('Run as root.')
  program = Ensure7Zip()
  threads = os.cpu_count()
  cpu = next((line.split(':', 1)[1].strip()
              for line in open('/proc/cpuinfo')
              if line.startswith('model name')), '?')
  load = os.getloadavg()[0]
  header = (f'CPU: {cpu}, {threads} threads, host {os.uname().nodename}\n'
            f'Load average before the test: {load:.1f}')
  print(header, flush=True)
  if load > 1:
    print('Warning: something else is running; the result will be lower.',
          flush=True)

  outputs = []
  results = {}
  for label, count in (('1 thread', 1), (f'{threads} threads', None)):
    print(f'  {label} ...', end='', flush=True)
    output, result = Bench(program, count, passes)
    outputs.append(output)
    results[label] = result
    print(f' {result["total"]} MIPS', flush=True)

  single, multi = results.values()
  lines = [header, '',
           f'{"7-Zip rating (MIPS)":24}{"compress":>10}{"decompress":>12}'
           f'{"total":>10}']
  for label, result in results.items():
    lines.append(f'{label:24}{result["compress"]:10}'
                 f'{result["decompress"]:12}{result["total"]:10}')
  lines += ['', f'Multi-thread / single-thread: '
                f'{multi["total"] / single["total"]:.1f}x']
  summary = '\n'.join(lines)
  print('\n' + summary)

  with open(txt_path, 'w') as f:
    f.write(summary + '\n\n')
    for output in outputs:
      f.write(output + '\n')
  owner = os.environ.get('SUDO_UID'), os.environ.get('SUDO_GID')
  if all(owner):
    os.chown(txt_path, int(owner[0]), int(owner[1]))
  print(f'\nResult and full 7-Zip output: {txt_path}')


if __name__ == '__main__':
  main()
