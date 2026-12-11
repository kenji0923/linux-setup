#!/usr/bin/env python3
"""Loads every CPU core and logs temperature, clock and power to a CSV file.

For checking that the cooling keeps up: the run is idle, then full load with
stress-ng until the temperature settles, then cool-down. At the end it prints
a summary, also written next to the CSV, saying whether the CPU reached its
thermal limit and how much the clock fell under sustained load.

Run as root (to install stress-ng and read the package power), normally
through cpu-thermal.sh.

Usage: cpu_thermal.py <csv> <load minutes> <idle seconds> <cool seconds>
"""

import csv
import glob
import os
import re
import shutil
import signal
import subprocess
import sys
import time

kSampleSeconds = 1.0
kAmdThermalLimit = 95.0  # Tctl at which Ryzen CPUs hold their clock down.


def Read(path):
  with open(path) as f:
    return f.read().strip()


def EnsureStressNg():
  if shutil.which('stress-ng'):
    return
  print('Installing stress-ng from EPEL...', flush=True)
  subprocess.run(['dnf', 'install', '-y', 'dnf-plugins-core'], check=True)
  subprocess.run(['dnf', 'config-manager', '--set-enabled', 'crb'],
                 check=True)
  subprocess.run(['dnf', 'install', '-y', 'epel-release'], check=True)
  subprocess.run(['dnf', 'install', '-y', 'stress-ng'], check=True)


def FindSensors():
  """Returns [(column, path)] for CPU temperatures and fan speeds."""
  if not glob.glob('/sys/class/hwmon/hwmon*/fan*_input'):
    # Fan speeds need a Super I/O driver; try the common one quietly.
    subprocess.run(['modprobe', 'nct6775'], stderr=subprocess.DEVNULL)
  sensors = []
  for hwmon in sorted(glob.glob('/sys/class/hwmon/hwmon*')):
    name = Read(f'{hwmon}/name')
    if name in ('k10temp', 'coretemp', 'zenpower'):
      for path in sorted(glob.glob(f'{hwmon}/temp*_input'),
                         key=lambda p: int(re.search(r'temp(\d+)', p)[1])):
        label_path = path.replace('_input', '_label')
        label = Read(label_path) if os.path.exists(label_path) else (
            os.path.basename(path).removesuffix('_input'))
        sensors.append((f'{label} (C)', path))
    for path in sorted(glob.glob(f'{hwmon}/fan*_input')):
      fan = os.path.basename(path).removesuffix('_input')
      sensors.append((f'{name} {fan} (rpm)', path))
  return sensors


def MainTemperatureColumn(sensors):
  for preferred in ('Tctl (C)', 'Package id 0 (C)', 'Tdie (C)'):
    if any(column == preferred for column, _ in sensors):
      return preferred
  temps = [column for column, _ in sensors if column.endswith('(C)')]
  return temps[0] if temps else None


def ThermalLimit(sensors, column):
  """Returns the temperature at which the CPU throttles."""
  path = dict(sensors)[column]
  crit = path.replace('_input', '_crit')
  if Read(os.path.dirname(path) + '/name') == 'coretemp' and (
      os.path.exists(crit)):
    return int(Read(crit)) / 1000
  return kAmdThermalLimit


class PowerMeter:
  """Package power from the RAPL energy counter, if there is one."""

  def __init__(self):
    paths = [p for p in glob.glob('/sys/class/powercap/intel-rapl:0/energy_uj')
             if os.access(p, os.R_OK)]
    self.path = paths[0] if paths else None
    self.last = None
    if self.path:
      self.range = int(Read(self.path.replace('energy_uj',
                                              'max_energy_range_uj')))

  def Watts(self):
    if not self.path:
      return None
    now = (time.monotonic(), int(Read(self.path)))
    last, self.last = self.last, now
    if last is None:
      return None
    energy = (now[1] - last[1]) % self.range
    return energy / 1e6 / (now[0] - last[0])


class CpuLoad:
  def __init__(self):
    self.last = self.Read()

  @staticmethod
  def Read():
    fields = [int(x) for x in Read('/proc/stat').splitlines()[0].split()[1:]]
    idle = fields[3] + fields[4]
    return sum(fields), idle

  def Percent(self):
    now = self.Read()
    total, idle = now[0] - self.last[0], now[1] - self.last[1]
    self.last = now
    return 100 * (1 - idle / total) if total else 0


def ClockMhz():
  values = [int(Read(p)) / 1000 for p in glob.glob(
      '/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq')]
  if not values:
    return None, None, None
  return sum(values) / len(values), min(values), max(values)


def ThrottleCount():
  """Intel only: the kernel's count of thermal throttling events."""
  paths = glob.glob('/sys/devices/system/cpu/cpu*/thermal_throttle/'
                    '*_throttle_count')
  return sum(int(Read(p)) for p in paths) if paths else None


def Mean(values):
  values = [v for v in values if v is not None]
  return sum(values) / len(values) if values else None


def Format(value, unit, digits=0):
  return '-' if value is None else f'{value:.{digits}f} {unit}'


def Summarize(rows, sensors, temp_column, limit, stress_output):
  load = [r for r in rows if r['phase'] == 'load']
  idle = [r for r in rows if r['phase'] == 'idle']
  cool = [r for r in rows if r['phase'] == 'cool']
  lines = []
  model = re.search(r'model name\s*:\s*(.*)', Read('/proc/cpuinfo'))
  lines.append(f'CPU: {model[1] if model else "unknown"}, '
               f'{os.cpu_count()} threads, host {os.uname().nodename}')
  if not load:
    lines.append('No samples under load.')
    return lines

  minutes = (load[-1]['t'] - load[0]['t']) / 60
  # Early: the first minute under load. Steady: the last quarter, at least
  # the last minute.
  early = [r for r in load if r['t'] - load[0]['t'] <= 60]
  steady_start = load[-1]['t'] - max(60, (load[-1]['t'] - load[0]['t']) / 4)
  steady = [r for r in load if r['t'] >= steady_start]

  def Col(subset, column):
    return [r.get(column) for r in subset]

  lines.append(f'Load: {minutes:.1f} min, stress-ng on all threads')
  lines.append('')
  lines.append(f'{"":28}{"idle":>12}{"first min":>12}{"steady":>12}'
               f'{"max":>12}')
  for column, _ in sensors:
    unit = 'rpm' if column.endswith('(rpm)') else 'C'
    digits = 0 if unit == 'rpm' else 1
    lines.append(
        f'{column:28}{Format(Mean(Col(idle, column)), unit, digits):>12}'
        f'{Format(Mean(Col(early, column)), unit, digits):>12}'
        f'{Format(Mean(Col(steady, column)), unit, digits):>12}'
        f'{Format(max((v for v in Col(load, column) if v is not None), default=None), unit, digits):>12}')
  for column, unit in (('clock avg (MHz)', 'MHz'), ('clock min (MHz)', 'MHz'),
                       ('package (W)', 'W'), ('load (%)', '%')):
    lines.append(
        f'{column:28}{Format(Mean(Col(idle, column)), unit):>12}'
        f'{Format(Mean(Col(early, column)), unit):>12}'
        f'{Format(Mean(Col(steady, column)), unit):>12}'
        f'{Format(max((v for v in Col(load, column) if v is not None), default=None), unit):>12}')

  lines.append('')
  temps = [v for v in Col(load, temp_column) if v is not None]
  if temps:
    peak = max(temps)
    steady_temp = Mean(Col(steady, temp_column))
    first = Mean(Col(early, 'clock avg (MHz)'))
    last = Mean(Col(steady, 'clock avg (MHz)'))
    drop = 100 * (1 - last / first) if first and last else None
    at_limit = sum(1 for v in temps if v >= limit - 1) * kSampleSeconds
    # Time to come within 2 C of the steady temperature.
    settle = next((r['t'] - load[0]['t'] for r in load
                   if r.get(temp_column) is not None
                   and r[temp_column] >= steady_temp - 2), None)
    lines.append(f'{temp_column}: peak {peak:.1f} C, steady {steady_temp:.1f} C,'
                 f' thermal limit {limit:.0f} C')
    if settle is not None:
      lines.append(f'Reached the steady temperature after {settle:.0f} s.')
    if drop is not None:
      lines.append(f'Average clock: {first:.0f} MHz in the first minute, '
                   f'{last:.0f} MHz steady ({-drop:+.1f} %).')
    if cool:
      after = [r[temp_column] for r in cool
               if r['t'] - cool[0]['t'] >= 55 and r.get(temp_column)]
      if after:
        lines.append(f'One minute after the load: {after[0]:.1f} C.')
    throttles = [r['throttle count'] for r in rows
                 if r.get('throttle count') is not None]
    if throttles:
      lines.append(f'Kernel thermal throttle events: '
                   f'{throttles[-1] - throttles[0]}')

    lines.append('')
    if at_limit >= 10:
      lines.append(
          f'VERDICT: THERMAL LIMIT REACHED ({at_limit:.0f} s at or above '
          f'{limit - 1:.0f} C). The CPU held its clock down to stay at the '
          'limit. Check the cooler (fan or pump running, contact, paste). '
          'Note that some boards let AMD CPUs run to 95 C by design; a '
          'large clock drop is the sign of a real problem.')
    elif drop is not None and drop > 10:
      lines.append(
          f'VERDICT: CLOCK FELL BY {drop:.0f} % without reaching the thermal '
          'limit, probably a power or current limit rather than cooling.')
    else:
      lines.append(
          f'VERDICT: OK. Steady at {steady_temp:.1f} C, '
          f'{limit - steady_temp:.0f} C below the thermal limit, '
          'with no thermal throttling.')

  if stress_output:
    lines.append('')
    lines.append('stress-ng:')
    lines.extend('  ' + line for line in stress_output.strip().splitlines()
                 if 'cpu' in line)
  return lines


def main():
  csv_path = sys.argv[1]
  load_seconds = float(sys.argv[2]) * 60
  idle_seconds = float(sys.argv[3])
  cool_seconds = float(sys.argv[4])

  if os.geteuid() != 0:
    sys.exit('Run as root.')
  EnsureStressNg()
  sensors = FindSensors()
  temp_column = MainTemperatureColumn(sensors)
  if temp_column is None:
    print('Warning: no CPU temperature sensor found.')
  limit = ThermalLimit(sensors, temp_column) if temp_column else None
  print('Sensors: ' + ', '.join(column for column, _ in sensors), flush=True)
  if not any(column.endswith('(rpm)') for column, _ in sensors):
    print('No fan speed sensor (the board\'s Super I/O chip has no driver);'
          ' judging the cooler from temperature and clock.', flush=True)

  power = PowerMeter()
  load = CpuLoad()
  columns = (['time', 'elapsed (s)', 'phase']
             + [column for column, _ in sensors]
             + ['clock avg (MHz)', 'clock min (MHz)', 'clock max (MHz)',
                'package (W)', 'load (%)', 'throttle count'])

  phases = [('idle', idle_seconds), ('load', load_seconds),
            ('cool', cool_seconds)]
  total = sum(seconds for _, seconds in phases)
  print(f'Idle {idle_seconds:.0f} s, load {load_seconds / 60:.0f} min, '
        f'cool-down {cool_seconds:.0f} s. Press Ctrl-C to stop early.',
        flush=True)

  rows = []
  stress = None
  stress_output = ''
  start = time.monotonic()
  next_sample = start
  last_print = -10
  phase_index = 0
  phase_end = start + phases[0][1]
  power.Watts()
  try:
    with open(csv_path, 'w', newline='') as f:
      writer = csv.DictWriter(f, fieldnames=columns, extrasaction='ignore')
      writer.writeheader()
      while True:
        now = time.monotonic()
        while now >= phase_end:
          if phases[phase_index][0] == 'load' and stress:
            stress.send_signal(signal.SIGINT)
            stress_output = stress.communicate()[0]
            stress = None
          phase_index += 1
          if phase_index == len(phases):
            raise StopIteration
          phase_end += phases[phase_index][1]
          if phases[phase_index][0] == 'load':
            stress = subprocess.Popen(
                ['stress-ng', '--cpu', '0', '--cpu-method', 'matrixprod',
                 '--metrics-brief', '--timeout',
                 f'{int(phases[phase_index][1]) + 60}s'],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
          print(f'--- {phases[phase_index][0]}', flush=True)

        avg, low, high = ClockMhz()
        row = {'time': time.strftime('%H:%M:%S'),
               't': now, 'elapsed (s)': round(now - start),
               'phase': phases[phase_index][0],
               'clock avg (MHz)': avg and round(avg),
               'clock min (MHz)': low and round(low),
               'clock max (MHz)': high and round(high),
               'package (W)': (w := power.Watts()) and round(w, 1),
               'load (%)': round(load.Percent()),
               'throttle count': ThrottleCount()}
        for column, path in sensors:
          value = int(Read(path))
          row[column] = value / 1000 if column.endswith('(C)') else value
        rows.append(row)
        writer.writerow(row)
        f.flush()

        if row['elapsed (s)'] - last_print >= 10:
          last_print = row['elapsed (s)']
          temp = row.get(temp_column)
          print(f'{row["elapsed (s)"]:5d}/{total:.0f} s  {row["phase"]:4}  '
                f'{Format(temp, "C", 1):>8}  '
                f'{Format(row["clock avg (MHz)"], "MHz"):>9}  '
                f'{Format(row["package (W)"], "W"):>6}  '
                f'load {row["load (%)"]:3d} %', flush=True)

        next_sample += kSampleSeconds
        time.sleep(max(0, next_sample - time.monotonic()))
  except (StopIteration, KeyboardInterrupt):
    pass
  finally:
    if stress:
      stress.send_signal(signal.SIGINT)
      stress_output = stress.communicate()[0]

  summary = Summarize(rows, sensors, temp_column, limit, stress_output)
  summary_path = csv_path.removesuffix('.csv') + '.txt'
  with open(summary_path, 'w') as f:
    f.write('\n'.join(summary) + '\n')
  # Let the user who ran sudo read and remove the results.
  owner = os.environ.get('SUDO_UID'), os.environ.get('SUDO_GID')
  if all(owner):
    for path in (csv_path, summary_path):
      os.chown(path, int(owner[0]), int(owner[1]))
  print('\n' + '\n'.join(summary))
  print(f'\nLog: {csv_path}\nSummary: {summary_path}')


if __name__ == '__main__':
  main()
