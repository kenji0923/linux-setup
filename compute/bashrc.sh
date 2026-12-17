#!/usr/bin/env bash
# Sets up the computing environment of system.sh for the user who runs it:
# writes it to ~/.config/<name>/compute.sh and makes ~/.bashrc load that file
# with a few lines between marker lines. Run it through setup-user.sh.
# Running it again rewrites compute.sh, so a new version takes the place of
# the old one; ~/.bashrc stays as it is once it loads the file.
#
# Usage: bashrc.sh [-n | -r] [-c name]
#   -n  Show the changes without making them.
#   -r  Remove compute.sh and the lines in ~/.bashrc.
#   -c  Name of the folder in ~/.config. Default: linux-setup
#
# compute.sh sets up only what is installed on the machine, so the same
# lines in ~/.bashrc work on every machine. When ~/.bashrc is a symbolic link
# (into a dotfiles repository), the file it points to gets the lines; commit
# or revert that in the repository. An older version put the whole environment
# in ~/.bashrc between the same marker lines; a new run replaces it with the
# loading lines. Old files are kept in ~/.cache/linux-setup/.

set -euo pipefail

readonly kBegin='# >>> linux-setup compute >>>'
readonly kEnd='# <<< linux-setup compute <<<'

# compute.sh. Keep it valid for sh-like shells that source ~/.bashrc several
# times: it adds nothing to PATH twice.
read -r -d '' kEnvironment <<'EOF' || true
# The computing environment of linux-setup (compute/install-system.sh),
# loaded from ~/.bashrc. Written by compute/setup-user.sh: change it there,
# as a new run of that script replaces this file.

# ROOT: PATH, LD_LIBRARY_PATH and PYTHONPATH for root, PyROOT and cling.
# /usr/local/root is where ROOT was before 6.40.06.
if [ -f /opt/root/bin/thisroot.sh ]; then
  . /opt/root/bin/thisroot.sh
elif [ -f /usr/local/root/bin/thisroot.sh ]; then
  . /usr/local/root/bin/thisroot.sh
fi

# PETSc and SLEPc, for builds that use them. PETSC_ARCH chooses the build:
# arch-linux-c-opt, or arch-linux-c-debug for debugging.
# PETSC_ARCH_OPT and PETSC_ARCH_DEBUG name the two, for scripts and
# Makefiles that pick one (make PETSC_ARCH=$PETSC_ARCH_DEBUG).
if [ -d /opt/petsc ]; then
  export PETSC_DIR=/opt/petsc
  export PETSC_ARCH_OPT=arch-linux-c-opt
  export PETSC_ARCH_DEBUG=arch-linux-c-debug
  export PETSC_ARCH="${PETSC_ARCH:-${PETSC_ARCH_OPT}}"
fi
if [ -d /opt/slepc ]; then
  export SLEPC_DIR=/opt/slepc
fi

# Open MPI: mpirun and mpicc, for the MPI programs below and MPI builds
if [ -d /usr/lib64/openmpi/bin ]; then
  if type module >/dev/null 2>&1; then
    module load mpi/openmpi-x86_64
  else
    case ":${PATH}:" in
      *:/usr/lib64/openmpi/bin:*) ;;
      *) export PATH="/usr/lib64/openmpi/bin:${PATH}"
         export LD_LIBRARY_PATH="/usr/lib64/openmpi/lib${LD_LIBRARY_PATH:+:${LD_LIBRARY_PATH}}"
         export MPI_HOME=/usr/lib64/openmpi ;;
    esac
  fi
fi

# OpenMolcas: the pymolcas driver finds the installation by MOLCAS and puts
# the scratch files of a run under MOLCAS_WORKDIR, which can grow large: keep
# it on a disk, not in /tmp. OMP_NUM_THREADS sets the threads.
if [ -d /opt/OpenMolcas ]; then
  export MOLCAS=/opt/OpenMolcas
  export MOLCAS_WORKDIR="/var/tmp/${USER}/molcas"
fi

# DIRAC: pam (or pam-dirac) runs a calculation with mpirun (Open MPI above;
# --mpi=N for N processes) in a scratch directory
# ${DIRAC_TMPDIR}/${USER}/DIRAC_<input>_<molecule>_<pid>, removed afterwards
# unless --keep_scratch; without DIRAC_TMPDIR, under ~/DIRAC_scratch_directory.
# Keep it on a disk, not in /tmp or the home directory. --mw/--aw (or --gb,
# --ag) set the memory, OMP_NUM_THREADS the threads of each process.
if [ -d /opt/dirac ]; then
  export DIRAC_TMPDIR="/var/tmp/${USER}/dirac"
fi

# Programs:
#   Elmer      ElmerSolver, ElmerSolver_mpi, ElmerGrid, ElmerGUI
#   ngspice    ngspice
#   OpenMolcas pymolcas
#   DIRAC      pam (pam-dirac); processes: pam --mpi=N
#   LAMMPS     lmp; threads: lmp -sf omp -pk omp N
#   SPARTA     spa_mpi, spa_kokkos_omp; threads: spa_kokkos_omp -k on t N -sf kk
#   gmsh       gmsh, and "import gmsh" in Python
#   Palace     palace -np N config.json (starts mpirun itself); threads per
#              rank: OMP_NUM_THREADS
# With threads and MPI, give each rank N cores: mpirun --map-by slot:PE=N.
# Otherwise the threads of a rank share one core. Do not set OMP_PROC_BIND
# with "mpirun --bind-to none": SPARTA ran 50 times slower.
for _linux_setup_dir in /opt/dirac/bin /opt/palace/bin /opt/gmsh/bin \
    /opt/sparta/bin /opt/lammps/bin /opt/OpenMolcas /opt/ngspice/bin \
    /opt/elmerfem/bin; do
  if [ -d "${_linux_setup_dir}" ]; then
    case ":${PATH}:" in
      *":${_linux_setup_dir}:"*) ;;
      *) PATH="${_linux_setup_dir}:${PATH}" ;;
    esac
  fi
done
unset _linux_setup_dir
export PATH
if [ -d /opt/gmsh/lib ]; then
  case ":${PYTHONPATH:-}:" in
    *:/opt/gmsh/lib:*) ;;
    *) export PYTHONPATH="/opt/gmsh/lib${PYTHONPATH:+:${PYTHONPATH}}" ;;
  esac
fi
EOF
readonly kEnvironment

Usage() {
  echo "Usage: bashrc.sh [-n | -r] [-c name]" >&2
  exit 1
}

# Change <old> <new> <target> <mode>: shows (mode dry) or makes the change of
# <target> from the content in file <old> to that in file <new>. The old
# target is kept in ${cache}.
Change() {
  local -r old="$1" new="$2" target="$3" mode="$4"
  if [[ -f "${target}" ]] && cmp -s "${old}" "${new}"; then
    echo "${target}: nothing to change."
  elif [[ "${mode}" == dry ]]; then
    echo "Change that would be made to ${target}:"
    diff -u --label "${target}" --label "${target} (new)" "${old}" "${new}" \
      || true
  else
    if [[ -f "${target}" ]]; then
      local -r backup="${cache}/$(basename "${target}").$(date +%Y%m%d-%H%M%S)"
      cp -p "${target}" "${backup}"
      echo "Saved the old ${target} as ${backup}."
    fi
    # Write in place, so that the owner and the mode stay as they are.
    cat "${new}" > "${target}"
    echo "${target}: written."
  fi
}

main() {
  local mode=install name=linux-setup opt
  while getopts 'nrc:' opt; do
    case "${opt}" in
      n) mode=dry ;;
      r) mode=remove ;;
      c) name="${OPTARG}" ;;
      *) Usage ;;
    esac
  done
  shift $((OPTIND - 1))
  [[ $# -eq 0 && "${name}" =~ ^[A-Za-z0-9._-]+$ ]] || Usage

  local -r environment="${HOME}/.config/${name}/compute.sh"
  # The lines in ~/.bashrc name the file with $HOME, so that the same lines
  # work for every user.
  local -r file="\$HOME/.config/${name}/compute.sh"
  local -r loader="${kBegin}
# The computing environment of linux-setup (compute/setup-user.sh).
if [ -f \"${file}\" ]; then
  . \"${file}\"
fi
${kEnd}"

  cache="${HOME}/.cache/linux-setup"
  mkdir -p "${cache}"
  old="$(mktemp "${cache}/old.XXXXXX")"
  new="$(mktemp "${cache}/new.XXXXXX")"
  trap 'rm -f -- "${old}" "${new}"' EXIT

  # compute.sh
  if [[ "${mode}" == remove ]]; then
    if [[ -f "${environment}" ]]; then
      cp -p "${environment}" "${cache}/compute.sh.$(date +%Y%m%d-%H%M%S)"
      rm -f -- "${environment}"
      echo "${environment}: removed (a copy is in ${cache})."
    fi
  else
    : > "${old}"
    if [[ -f "${environment}" ]]; then
      cat "${environment}" > "${old}"
    fi
    printf '%s\n' "${kEnvironment}" > "${new}"
    if [[ "${mode}" == install ]]; then
      mkdir -p "$(dirname "${environment}")"
    fi
    Change "${old}" "${new}" "${environment}" "${mode}"
  fi

  # ~/.bashrc
  local rc="${HOME}/.bashrc"
  if [[ -L "${rc}" ]]; then
    rc="$(readlink -f "${rc}")"
    echo "${HOME}/.bashrc is a link to ${rc}; changing that file."
  fi

  : > "${old}"
  if [[ -f "${rc}" ]]; then
    cat "${rc}" > "${old}"
  elif [[ -f /etc/skel/.bashrc ]]; then
    echo "${rc} does not exist; starting from /etc/skel/.bashrc."
    cat /etc/skel/.bashrc > "${old}"
  fi
  if [[ "${mode}" != remove ]] && ! grep -qF "${kBegin}" "${old}" &&
     grep -qF ".config/${name}/compute.sh" "${old}"; then
    echo "${rc} loads ${file} already."
    return
  fi
  # An old block is replaced where it is (by the loading lines, or by nothing
  # with -r); without one, the lines go at the end.
  local -r lines="$(mktemp "${cache}/lines.XXXXXX")"
  if [[ "${mode}" == remove ]]; then
    : > "${lines}"
  else
    printf '%s\n' "${loader}" > "${lines}"
  fi
  awk -v begin="${kBegin}" -v end="${kEnd}" -v lines="${lines}" '
    $0 == begin {
      skip = 1; found = 1
      while ((getline line < lines) > 0) print line
      next
    }
    skip { if ($0 == end) skip = 0; next }
    { print }
    END { exit found ? 0 : 3 }
  ' "${old}" > "${new}" && found=1 || found=0
  if [[ "${found}" == 0 && "${mode}" != remove ]]; then
    # Append, after one blank line, without blank lines at the end before it.
    awk '{ if ($0 == "") blank++; else { for (; blank > 0; blank--) print ""; print } }' \
      "${old}" > "${new}"
    if [[ -s "${new}" ]]; then
      echo >> "${new}"
    fi
    cat "${lines}" >> "${new}"
  fi
  rm -f -- "${lines}"
  Change "${old}" "${new}" "${rc}" "${mode}"
  if [[ "${mode}" == install ]]; then
    echo "Log in again, or run: source ~/.bashrc"
  fi
}

main "$@"
