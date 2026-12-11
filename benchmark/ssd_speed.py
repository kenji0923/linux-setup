#!/usr/bin/env python3
"""Measures the read and write speed of the drive under a directory with fio.

The tests follow CrystalDiskMark: sequential 1 MiB blocks at queue depth 8
and 1, and random 4 KiB blocks at queue depth 32 and 1, each read and write,
with direct I/O so that the page cache does not count. The test file is
removed afterwards. Prints a table and saves the fio JSON output.

Run as root (to install fio and read the drive model), normally through
ssd-speed.sh.

Usage: ssd_speed.py <json> <directory> <size, e.g. 4G> <seconds per test>
"""

import json
import os
import shutil
import subprocess
import sys

kTests = [
    # name, rw, block size, queue depth
    ('SEQ1M Q8T1', 'read', '1M', 8),
    ('SEQ1M Q8T1', 'write', '1M', 8),
    ('SEQ1M Q1T1', 'read', '1M', 1),
    ('SEQ1M Q1T1', 'write', '1M', 1),
    ('RND4K Q32T1', 'randread', '4k', 32),
    ('RND4K Q32T1', 'randwrite', '4k', 32),
    ('RND4K Q1T1', 'randread', '4k', 1),
    ('RND4K Q1T1', 'randwrite', '4k', 1),
]


def EnsureFio():
  # libaio is a separate package; it is the fallback when io_uring is off.
  missing = [package for package in ('fio', 'fio-engine-libaio')
             if subprocess.run(['rpm', '-q', package],
                               capture_output=True).returncode != 0]
  if missing:
    print(f'Installing {" ".join(missing)}...', flush=True)
    subprocess.run(['dnf', 'install', '-y', *missing], check=True)


def Describe(directory):
  """Returns a line naming the file system and drive under directory."""
  source, fstype = subprocess.run(
      ['findmnt', '-n', '-o', 'SOURCE,FSTYPE', '--target', directory],
      check=True, capture_output=True, text=True).stdout.split()[:2]
  disk = subprocess.run(['lsblk', '-n', '-s', '-o', 'NAME,TYPE', source],
                        capture_output=True, text=True).stdout.split('\n')
  disk_name = next((line.split()[0].lstrip('`|-└─├ ') for line in disk
                    if line.split()[1:] == ['disk']), None)
  model = ''
  if disk_name:
    model = subprocess.run(['lsblk', '-d', '-n', '-o', 'MODEL,SIZE,TRAN',
                            f'/dev/{disk_name}'],
                           capture_output=True, text=True).stdout.strip()
  return f'{directory}: {source} ({fstype}) on {disk_name or "?"} {model}'


def Engine():
  """io_uring when the kernel allows it, libaio otherwise.

  RHEL and AlmaLinux set kernel.io_uring_disabled=2, which turns io_uring off
  even for root. 0 allows it for everyone, 1 for root.
  """
  try:
    with open('/proc/sys/kernel/io_uring_disabled') as f:
      disabled = int(f.read())
  except (OSError, ValueError):
    disabled = 0
  engines = subprocess.run(['fio', '--enghelp'], capture_output=True,
                           text=True).stdout
  return 'io_uring' if disabled < 2 and 'io_uring' in engines else 'libaio'


def main():
  json_path, directory, size, seconds = sys.argv[1:5]
  if os.geteuid() != 0:
    sys.exit('Run as root.')
  EnsureFio()
  directory = os.path.abspath(directory)
  print(Describe(directory), flush=True)

  free = shutil.disk_usage(directory).free
  test_file = os.path.join(directory, 'linux-setup-fio.tmp')
  engine = Engine()
  print(f'Test file {test_file}, {size}, {seconds} s per test, {engine}.'
        f' {free / 2**30:.0f} GiB free.', flush=True)

  results = []
  try:
    for name, rw, block, depth in kTests:
      print(f'  {name} {rw} ...', end='', flush=True)
      run = subprocess.run(
          ['fio', '--name=test', f'--filename={test_file}', f'--size={size}',
           f'--rw={rw}', f'--bs={block}', f'--iodepth={depth}',
           '--numjobs=1', '--direct=1', f'--ioengine={engine}',
           '--time_based', f'--runtime={seconds}', '--ramp_time=2',
           '--randrepeat=0', '--refill_buffers', '--group_reporting',
           '--output-format=json'],
          capture_output=True, text=True)
      if run.returncode != 0:
        print(' failed', flush=True)
        sys.exit(f'fio failed:\n{run.stderr.strip() or run.stdout.strip()}')
      output = run.stdout
      job = json.loads(output[output.index('{'):])['jobs'][0]
      side = job['read'] if 'read' in rw else job['write']
      latency = side['clat_ns']['mean'] / 1000
      results.append({'test': name, 'rw': rw, 'block': block,
                      'depth': depth, 'MB/s': side['bw_bytes'] / 1e6,
                      'IOPS': side['iops'], 'latency (us)': latency,
                      'fio': job})
      print(f' {side["bw_bytes"] / 1e6:8.0f} MB/s', flush=True)
  finally:
    if os.path.exists(test_file):
      os.remove(test_file)

  print(f'\n{"":13}{"read MB/s":>11}{"write MB/s":>12}{"read IOPS":>12}'
        f'{"write IOPS":>12}{"read lat":>11}{"write lat":>11}')
  for name in dict.fromkeys(name for name, *_ in kTests):
    read, write = (next(r for r in results
                        if r['test'] == name and r['rw'].endswith(side))
                   for side in ('read', 'write'))
    print(f'{name:13}{read["MB/s"]:11.0f}{write["MB/s"]:12.0f}'
          f'{read["IOPS"]:12.0f}{write["IOPS"]:12.0f}'
          f'{read["latency (us)"]:9.0f}us{write["latency (us)"]:9.0f}us')

  with open(json_path, 'w') as f:
    json.dump({'target': Describe(directory), 'size': size,
               'seconds': seconds, 'engine': engine, 'results': results},
              f, indent=1)
  owner = os.environ.get('SUDO_UID'), os.environ.get('SUDO_GID')
  if all(owner):
    os.chown(json_path, int(owner[0]), int(owner[1]))
  print(f'\nfio results: {json_path}')


if __name__ == '__main__':
  main()
