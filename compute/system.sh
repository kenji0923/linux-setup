#!/usr/bin/env bash
# Installs the system-wide computing environment of linux0 (AlmaLinux 10).
# Run as root, normally through install-system.sh.
#
# Each step is skipped when it has already been done, so the script can be
# run again after a failure. A step skips a prefix that exists but was not
# installed by this script; remove the prefix to reinstall it.
#
#   rpm      Development RPMs from AlmaLinux, CRB and EPEL
#   petsc    PETSc 3.25.1 in /opt/petsc (arch-linux-c-opt, arch-linux-c-debug)
#   slepc    SLEPc 3.25.1 in /opt/slepc (same arches)
#   root     ROOT 6.40.06 in /opt/root
#   elmer    Elmer 26.2 with MPI, MUMPS, Hypre and ElmerGUI in /opt/elmerfem
#   ngspice  ngspice 45.2 in /opt/ngspice
#   molcas   OpenMolcas 26.10 with OpenMP, HDF5, Gen1Int and the ILP64
#            OpenBLAS (no MPI) in /opt/OpenMolcas
#   lammps   LAMMPS stable 30Sep2026 update 2 with Open MPI and OpenMP, the
#            packages of its "most" preset and FFTW3, in /opt/lammps (lmp)
#   sparta   SPARTA 27Aug2026 in /opt/sparta: spa_mpi (Open MPI) and
#            spa_kokkos_omp (Open MPI with Kokkos OpenMP threads)
#   gmsh     gmsh 4.15.2, the official Linux SDK (GUI, OpenCASCADE, OpenMP,
#            Python/C/C++ API) in /opt/gmsh
#   palace   Palace 0.20.0 with Open MPI and OpenMP, SuperLU_DIST and MUMPS,
#            and its own builds of MFEM, Hypre, PETSc, SLEPc, ... in
#            /opt/palace
#   dirac    DIRAC 26.1 (relativistic quantum chemistry) with Open MPI,
#            OpenMP, HDF5 and PElib, 32-bit integers and the OpenBLAS with
#            OpenMP, in /opt/dirac (pam, also named pam-dirac)
#
# SIMION is licensed software and is not installed; see the end of the log.
#
# Options:
#   -a  Adopt a prefix that was installed by hand when it matches what the
#       step installs (petsc, slepc, root, elmer, ngspice): record it as
#       installed and leave it as it is. To bring a machine set up by hand,
#       such as linux0, under this script.
#   -n  Dry run: show what would be installed or adopted; change nothing
#       (no root needed).
#
# Setting up a user
#
# This script sets nothing up for the users. Each user who wants these tools
# runs compute/setup-user.sh, which writes ~/.config/linux-setup/compute.sh
# and loads it from ~/.bashrc; see compute/bashrc.sh. Elmer finds its Open MPI libraries without the module
# (RUNPATH), so only mpirun needs it. The newer compilers of gcc-toolset-15
# are used only when a user runs "scl enable gcc-toolset-15 bash" or sources
# /opt/rh/gcc-toolset-15/enable.

set -euo pipefail

readonly kJobs="$(nproc)"
readonly kStateDir="/var/lib/linux-setup/compute"
readonly kWorkDir="/var/tmp/linux-setup/compute"
readonly kLog="/var/log/linux-setup-compute.log"

# Options (main): -a adopts prefixes installed by hand, -n changes nothing.
gAdopt=0
gDryRun=0

readonly kPetscVersion="v3.25.1"
readonly kSlepcVersion="v3.25.1"
readonly kRootVersion="6.40.06"
readonly kRootPrefix="/opt/root"
readonly kElmerVersion="release-26.2"
readonly kNgspiceVersion="45.2"
readonly kMolcasVersion="v26.10"
# What Step records for OpenMolcas: the version and the build options that
# were added later, so that changing the options builds it again.
readonly kMolcasBuild="${kMolcasVersion}-gen1int"
readonly kLammpsVersion="stable_30Sep2026_update2"
readonly kSpartaVersion="27Aug2026"
readonly kGmshVersion="4.15.2"
readonly kPalaceVersion="v0.20.0"
readonly kDiracVersion="v26.1"
readonly kGmshSha256="2dbd68d033f99b05789554bf4db6d47f4108dd36b0b36d4a50935df0ceb9e772"
# Steps whose own installation (recorded in the state file with the same
# prefix) is replaced when the version changes, instead of being left for a
# person to remove: nothing is built against them.
readonly kReplacedSteps=(molcas)
readonly kNgspiceSha256="ba8345f4c3774714c10f33d7da850d361cec7d14b3a295d0dc9fd96f7423812d"

readonly kRpms=(
  # Compilers and build tools
  make gcc gcc-c++ gcc-gfortran
  gcc-toolset-15-gcc gcc-toolset-15-gcc-c++ gcc-toolset-15-gcc-gfortran
  cmake ninja-build autoconf automake libtool bison flex git curl patch
  bzip2 tar clang clang-devel clang-tools-extra libomp-devel doxygen
  # MPI and linear algebra
  openmpi-devel openblas-devel openblas-openmp openblas-openmp64
  lapack-devel lapack64 blas-devel flexiblas-devel scalapack-openmpi-devel
  boost-devel boost-openmpi-devel gsl-devel fftw-devel
  hdf5-devel hdf5-openmpi-devel MUMPS-devel MUMPS-openmpi-devel
  hypre-devel hypre-openmpi-devel scotch-devel ptscotch-openmpi-devel
  metis-devel SuperLU-devel
  # Other libraries
  protobuf-devel cfitsio-devel zeromq-devel cppzmq-devel spdlog-devel
  fmt-devel libtiff-devel readline-devel ncurses-devel
  qt5-devel qt5-qtscript-devel qt5-qtsvg-devel qwt-qt5-devel
  qt6-qtbase-devel qt6-qttools-devel qt6-qtsvg-devel
  mesa-libGLU-devel libX11-devel libXpm-devel libXft-devel libXext-devel
  libxml2-devel openssl-devel pcre2-devel sqlite-devel freetype-devel
  fontconfig-devel libpng-devel zlib-ng-compat-devel libzstd-devel xz-devel
  python3-devel python3-numpy python3-scipy python3-h5py python3-pyzmq
  python3-pytest python3-pyparsing python3-six python3-pillow
  # Documents and figures
  texlive latexmk texlive-uplatex texlive-luatexja texlive-siunitx
  texlive-wrapfig texlive-ctablestack texlive-tcolorbox texlive-environ
  texlive-trimspaces texlive-tikzfill ImageMagick liberation-fonts
)

Log() {
  printf '\n=== %s %s\n' "$(date '+%F %T')" "$*"
}

# Usage: Step <name> <version> <prefix> <function> [<check>]
# Runs <function> to install <version> in <prefix> unless that has been done
# before. The state file <name>.installed holds "<version> <prefix>"; when the
# version or prefix in this script changes, the step installs again. An old
# installation in another prefix is left for the administrator to remove; one
# in the same prefix stops the step, as removing it is left to a person too,
# unless the step is in kReplacedSteps: then <function> builds the new
# version and removes the old one just before it installs.
# <check> tells whether a <prefix> installed by hand is the same as what
# <function> would install; with -a such a prefix is adopted: recorded as
# installed, and left as it is.
Step() {
  local -r name="$1"
  local -r version="$2"
  local -r prefix="$3"
  local -r function="$4"
  local -r check="${5:-}"
  local -r want="${version} ${prefix}"
  local -r building="${kStateDir}/${name}.building"
  local -r installed="${kStateDir}/${name}.installed"
  local replace=0

  if [[ -e "${installed}" ]]; then
    local stamp
    stamp="$(< "${installed}")"
    # An empty state file comes from before versions were recorded: it
    # stands for the prefix that the step used then.
    if [[ "${stamp}" == "${want}" || ( -z "${stamp}" && -e "${prefix}" ) ]]; then
      if [[ -z "${stamp}" ]] && (( ! gDryRun )); then
        echo "${want}" > "${installed}"
      fi
      Log "${name}: ${version} already installed in ${prefix}, skipping"
      return
    fi
    if [[ -e "${prefix}" && "${stamp}" == *" ${prefix}" ]] &&
        [[ " ${kReplacedSteps[*]} " == *" ${name} "* ]]; then
      replace=1
    elif [[ -e "${prefix}" ]]; then
      Log "${name}: ${prefix} holds '${stamp}', not ${version}: skipping" \
          "(remove ${prefix} and ${installed} to install ${version})"
      return
    else
      Log "${name}: installed before as '${stamp:-an older version elsewhere}';" \
          "${version} goes into ${prefix}. Remove the old one by hand when it is" \
          "no longer used"
      if (( ! gDryRun )); then
        rm -f -- "${installed}"
      fi
    fi
  fi
  if (( replace )); then
    # The old installation stays usable until the new one has been built,
    # and the state file names it until the new one is installed, so a
    # failed run is simply tried again by the next one.
    if (( gDryRun )); then
      Log "${name}: would build ${version} and replace '$(< "${installed}")'" \
          "in ${prefix}"
      return
    fi
    Log "${name}: replacing '$(< "${installed}")' in ${prefix} with ${version}"
  elif [[ -e "${building}" ]]; then
    if (( gDryRun )); then
      Log "${name}: would remove ${prefix}, left by an earlier failed run," \
          "and install it again"
      return
    fi
    Log "${name}: removing ${prefix} left by an earlier failed run"
    rm -rf -- "${prefix:?}"
  elif [[ -e "${prefix}" ]]; then
    if [[ -z "${check}" ]]; then
      Log "${name}: ${prefix} exists but was not installed by this script," \
          "and there is no check for it: skipping (remove it to reinstall)"
    elif ! (cd / && "${check}"); then
      Log "${name}: ${prefix} exists but differs from what this script" \
          "installs (see above): skipping (remove it to reinstall)"
    elif (( ! gAdopt )); then
      Log "${name}: ${prefix} exists and matches what this script installs;" \
          "-a adopts it. Skipping"
    elif (( gDryRun )); then
      Log "${name}: ${prefix} matches what this script installs: would adopt it"
    else
      echo "${want}" > "${installed}"
      Log "${name}: ${prefix} matches what this script installs: adopted"
    fi
    return
  fi

  if (( gDryRun )); then
    Log "${name}: would install ${version} in ${prefix}"
    return
  fi
  Log "${name}: installing ${version} in ${prefix}"
  rm -rf -- "${kWorkDir:?}/${name}"
  touch "${building}"
  # A subshell keeps the directory and the variables that the function changes
  # (cd, LoadOpenMpi) from reaching the next step. Starting in / matters
  # because the work directory of a step is removed below.
  (cd / && "${function}")
  echo "${want}" > "${building}"
  mv "${building}" "${installed}"
  rm -rf -- "${kWorkDir:?}/${name}"
  Log "${name}: done"
}

# Equivalent of "module load mpi/openmpi-x86_64".
LoadOpenMpi() {
  export PATH="/usr/lib64/openmpi/bin:${PATH}"
  export LD_LIBRARY_PATH="/usr/lib64/openmpi/lib${LD_LIBRARY_PATH:+:${LD_LIBRARY_PATH}}"
  export MPI_HOME="/usr/lib64/openmpi"
}

# Checks for prefixes installed by hand (see Step). Each prints why it fails.

# Usage: Same <what> <found> <expected>
Same() {
  if [[ "$2" == "$3" ]]; then
    return 0
  fi
  echo "  $1: found '${2:-nothing}', expected '$3'"
  return 1
}

# Usage: Has <file>...
Has() {
  local file
  for file in "$@"; do
    if [[ ! -e "${file}" ]]; then
      echo "  missing: ${file}"
      return 1
    fi
  done
}

# Usage: HeaderVersion <header> <PREFIX>  ->  MAJOR.MINOR.SUBMINOR
HeaderVersion() {
  awk -v p="$2" '$1 == "#define" && $2 ~ "^" p "_VERSION_(MAJOR|MINOR|SUBMINOR)$" {
    v = v sep $3; sep = "." } END { print v }' "$1" 2>/dev/null
}

CheckPetsc() {
  Same "PETSc version" "$(HeaderVersion /opt/petsc/include/petscversion.h PETSC)" \
    "${kPetscVersion#v}" || return 1
  local arch debugging option variables
  for arch in arch-linux-c-opt arch-linux-c-debug; do
    variables="/opt/petsc/${arch}/lib/petsc/conf/petscvariables"
    Has "${variables}" "/opt/petsc/${arch}/lib/libpetsc.so" || return 1
    debugging=0
    [[ "${arch}" == *debug ]] && debugging=1
    for option in --with-scalar-type=complex --with-64-bit-indices=1 \
        --with-openmp=1 "--with-debugging=${debugging}"; do
      if ! grep -q -- "^CONFIGURE_OPTIONS = .*${option}" "${variables}"; then
        echo "  ${arch}: configured without ${option}"
        return 1
      fi
    done
  done
}

CheckSlepc() {
  Same "SLEPc version" "$(HeaderVersion /opt/slepc/include/slepcversion.h SLEPC)" \
    "${kSlepcVersion#v}" &&
    Has /opt/slepc/arch-linux-c-opt/lib/libslepc.so \
        /opt/slepc/arch-linux-c-debug/lib/libslepc.so
}

CheckRoot() {
  Same "ROOT version" \
    "$("${kRootPrefix}/bin/root-config" --version 2>/dev/null)" "${kRootVersion}"
}

CheckElmer() {
  Has /opt/elmerfem/bin/ElmerSolver_mpi /opt/elmerfem/bin/ElmerGUI || return 1
  # ElmerSolver -v prints its version and stops, as there is no case to run.
  local -r dir="$(mktemp -d)"
  local version
  version="$(cd "${dir}" && timeout 60 /opt/elmerfem/bin/ElmerSolver -v \
    < /dev/null 2>&1 | grep -o -m 1 'ELMER SOLVER (v [0-9.]*' | grep -o '[0-9.]*$')" || true
  rm -rf -- "${dir:?}"
  Same "Elmer version" "${version}" "${kElmerVersion#release-}"
}

CheckNgspice() {
  Same "ngspice version" "$(/opt/ngspice/bin/ngspice -v 2>/dev/null |
    grep -o -m 1 'ngspice-[0-9.]*' | sed 's/^ngspice-//')" "${kNgspiceVersion}" ||
    return 1
  # grep without -q reads all of ldd's output; with -q, ldd could die of
  # SIGPIPE, which pipefail turns into a failure.
  if ! ldd /opt/ngspice/bin/ngspice | grep libgomp > /dev/null; then
    echo "  ngspice: built without OpenMP"
    return 1
  fi
}

InstallRpms() {
  if (( gDryRun )); then
    local missing
    missing="$(rpm -q "${kRpms[@]}" | sed -n 's/^package \(.*\) is not installed$/\1/p')" \
      || true
    if [[ -n "${missing}" ]]; then
      Log "rpm: would install" ${missing}
    else
      Log "rpm: all ${#kRpms[@]} packages are installed"
    fi
    return
  fi
  Log "rpm: enabling CRB and EPEL"
  dnf install -y dnf-plugins-core
  dnf config-manager --set-enabled crb
  dnf install -y epel-release
  Log "rpm: installing ${#kRpms[@]} packages"
  dnf install -y "${kRpms[@]}"
}

InstallPetsc() {
  LoadOpenMpi
  git clone --depth 1 --branch "${kPetscVersion}" \
    https://gitlab.com/petsc/petsc.git /opt/petsc
  cd /opt/petsc
  local -r common=(--with-scalar-type=complex --with-64-bit-indices=1
                   --with-openmp=1 --with-fortran-bindings=0 --with-fc=0)
  ./configure PETSC_ARCH=arch-linux-c-opt "${common[@]}" --with-debugging=0 \
    COPTFLAGS="-O3 -march=native -mtune=native" \
    CXXOPTFLAGS="-O3 -march=native -mtune=native"
  make PETSC_DIR=/opt/petsc PETSC_ARCH=arch-linux-c-opt all
  ./configure PETSC_ARCH=arch-linux-c-debug "${common[@]}" --with-debugging=1
  make PETSC_DIR=/opt/petsc PETSC_ARCH=arch-linux-c-debug all
}

InstallSlepc() {
  LoadOpenMpi
  git clone --depth 1 --branch "${kSlepcVersion}" \
    https://gitlab.com/slepc/slepc.git /opt/slepc
  cd /opt/slepc
  local arch
  for arch in arch-linux-c-opt arch-linux-c-debug; do
    PETSC_DIR=/opt/petsc PETSC_ARCH="${arch}" SLEPC_DIR=/opt/slepc ./configure
    make SLEPC_DIR=/opt/slepc PETSC_DIR=/opt/petsc PETSC_ARCH="${arch}"
  done
}

InstallRoot() {
  # The build runs root.exe, which must load the new libraries: an older
  # ROOT in the environment (thisroot.sh) makes it load the old ones and
  # fail ("undefined symbol" in libThread.so). The step runs in a subshell,
  # so this changes nothing outside it.
  unset ROOTSYS ROOT_INCLUDE_PATH LD_LIBRARY_PATH PYTHONPATH JUPYTER_PATH \
    JUPYTER_CONFIG_DIR CMAKE_PREFIX_PATH
  PATH="$(printf '%s' "${PATH}" | tr ':' '\n' | grep -v '/root/bin$' | paste -sd:)"
  local -r work="${kWorkDir}/root"
  mkdir -p "${work}"
  curl --fail --location --retry 3 --output "${work}/root.tar.gz" \
    "https://root.cern/download/root_v${kRootVersion}.source.tar.gz"
  mkdir -p "${work}/source"
  tar -xzf "${work}/root.tar.gz" --strip-components=1 -C "${work}/source"
  # Features as on linux0 (root-config --features). OpenGL, FITSIO and
  # XRootD were not built there.
  cmake -S "${work}/source" -B "${work}/build" -G Ninja \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="${kRootPrefix}" \
    -DCMAKE_CXX_STANDARD=17 \
    -Dgnuinstall=ON \
    -Dfftw3=ON -Dmathmore=ON -Duse_gsl_cblas=ON \
    -Dpyroot=ON -Dtpython=ON -Dtmva=ON -Dtmva-cpu=ON -Dtmva-pymva=ON \
    -Droofit=ON -Droot7=ON -Dwebgui=ON -Dhttp=ON -Dssl=ON -Dsqlite=ON \
    -Dxml=ON -Dgdml=ON -Dspectrum=ON -Dasimage=ON -Dx11=ON -Dimt=ON \
    -Dbuiltin_tbb=ON -Dvdt=ON -Dbuiltin_vdt=ON -Dbuiltin_xxhash=ON \
    -Dbuiltin_lz4=ON -Dbuiltin_nlohmannjson=ON -Dbuiltin_openui5=ON \
    -Dbuiltin_gif=ON -Dbuiltin_jpeg=ON \
    -Dopengl=OFF -Dfitsio=OFF -Dxrootd=OFF -Ddavix=OFF
  cmake --build "${work}/build" --parallel "${kJobs}"
  cmake --install "${work}/build"
}

InstallElmer() {
  LoadOpenMpi
  local -r work="${kWorkDir}/elmer"
  local -r mpi_lib="/usr/lib64/openmpi/lib"
  local -r mpi_include="/usr/include/openmpi-x86_64"
  mkdir -p "${work}"
  git clone --depth 1 --branch "${kElmerVersion}" \
    https://github.com/ElmerCSC/elmerfem.git "${work}/source"
  # The RPM builds of MUMPS and Hypre for Open MPI are not where Elmer looks
  # for them, and MUMPS uses PT-Scotch in place of ParMETIS.
  cmake -S "${work}/source" -B "${work}/build" -Wno-dev \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX=/opt/elmerfem \
    -DWITH_MPI=ON -DWITH_OpenMP=ON -DWITH_Mumps=ON -DWITH_Hypre=ON \
    -DWITH_ELMERGUI=ON -DWITH_QT5=ON -DWITH_QWT=ON \
    -DBLA_VENDOR=FlexiBLAS \
    -DCMAKE_LIBRARY_PATH="${mpi_lib}" \
    -DCMAKE_INCLUDE_PATH="${mpi_include}" \
    -DSCALAPACK_LIBRARIES="${mpi_lib}/libscalapack.so" \
    -DParMetis_INCLUDE_DIR="${mpi_include}/scotch" \
    -DParMetis_LIBRARIES="${mpi_lib}/libptscotchparmetisv3.so;${mpi_lib}/libptscotch.so;${mpi_lib}/libptscotcherr.so;${mpi_lib}/libscotch.so;${mpi_lib}/libscotcherr.so" \
    -DHypre_INCLUDE_DIR="${mpi_include}/hypre" \
    -DQWT_INCLUDE_DIR=/usr/include/qt5/qwt
  cmake --build "${work}/build" --parallel "${kJobs}"
  cmake --install "${work}/build"
}

InstallNgspice() {
  local -r work="${kWorkDir}/ngspice"
  local -r archive="${work}/ngspice-${kNgspiceVersion}.tar.gz"
  mkdir -p "${work}"
  curl --fail --location --retry 3 --output "${archive}" \
    "https://downloads.sourceforge.net/project/ngspice/ng-spice-rework/old-releases/${kNgspiceVersion}/ngspice-${kNgspiceVersion}.tar.gz"
  echo "${kNgspiceSha256}  ${archive}" | sha256sum --check
  tar -xzf "${archive}" -C "${work}"
  mkdir -p "${work}/ngspice-${kNgspiceVersion}/release"
  cd "${work}/ngspice-${kNgspiceVersion}/release"
  ../configure --prefix=/opt/ngspice --with-x=no --with-readline=yes \
    --enable-cider --enable-openmp --disable-debug
  make -j "${kJobs}"
  make install
}

# OpenMolcas uses 64-bit integers, so it is linked to the ILP64 OpenBLAS with
# OpenMP of the RPMs (openblas-openmp64). Its own OpenBLAS option looks for
# an ILP64 build named libopenblas, which the RPMs do not have, so the
# library is given by hand.
# Gen1Int provides the one-electron integrals that SEWARD needs for MXTC
# (magnetic hyperfine integrals); without it SEWARD stops with "Drv1El: NO
# Gen1int interface available!". Gen1Int is GPL, so these binaries must not
# be given to others (cmake warns about it).
# The step is in kReplacedSteps: an older build in /opt/OpenMolcas is
# removed only after the new one has been built.
InstallMolcas() {
  local -r work="${kWorkDir}/molcas"
  mkdir -p "${work}"
  git clone --depth 1 --branch "${kMolcasVersion}" \
    https://gitlab.com/Molcas/OpenMolcas.git "${work}/source"
  # Libxc and Gen1Int (gitlab.com/Molcas/gen1int-molcas, at a commit fixed
  # by OpenMolcas) are downloaded and built by the OpenMolcas build.
  cmake -S "${work}/source" -B "${work}/build" -G Ninja \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX=/opt/OpenMolcas \
    -DLINALG=Manual -DLINALG_LIBRARIES=/usr/lib64/libopenblaso64.so \
    -DOPENMP=ON -DHDF5=ON -DGEN1INT=ON
  # Ninja does not know that the Gen1Int project makes
  # lib/libgen1int-molcaslib.a ("missing and no known rule to make it"), so
  # it is built first.
  cmake --build "${work}/build" --parallel "${kJobs}" --target gen1int
  cmake --build "${work}/build" --parallel "${kJobs}"
  rm -rf -- /opt/OpenMolcas
  cmake --install "${work}/build"
}

# LAMMPS with the packages of its "most" preset (those that need no external
# library, OPENMP among them). LAMMPS_SIZES stays smallbig, the default:
# 64-bit atom counts and timesteps, 32-bit atom IDs (up to 2^31) and image
# flags (-512..511). bigbig is needed only for molecular systems with more
# than 2^31 atoms, or when atoms cross a periodic boundary in one direction
# more than 511 times (long diffusion runs: compute msd would go wrong).
InstallLammps() {
  LoadOpenMpi
  local -r work="${kWorkDir}/lammps"
  mkdir -p "${work}"
  git clone --depth 1 --branch "${kLammpsVersion}" \
    https://github.com/lammps/lammps.git "${work}/source"
  cmake -S "${work}/source/cmake" -B "${work}/build" -G Ninja \
    -C "${work}/source/cmake/presets/most.cmake" \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX=/opt/lammps \
    -DBUILD_MPI=ON -DBUILD_OMP=ON -DPKG_OPENMP=ON \
    -DLAMMPS_SIZES=smallbig -DFFT=FFTW3
  cmake --build "${work}/build" --parallel "${kJobs}"
  cmake --install "${work}/build"
}

# SPARTA has no plain OpenMP package: threads come only from the KOKKOS
# package with its OpenMP backend, so two executables are built. The default
# integer size, SPARTA_BIG (64-bit counts), is kept; SPARTA_BIGBIG is needed
# only for more than ~2^31 grid cells or a hierarchical grid too deep for
# 32-bit cell IDs, and SPARTA stops with "Cell ID has too many bits" then.
# Its CMake build has no install step, so the executables are copied.
InstallSparta() {
  LoadOpenMpi
  local -r work="${kWorkDir}/sparta"
  mkdir -p "${work}"
  git clone --depth 1 --branch "${kSpartaVersion}" \
    https://github.com/sparta/sparta.git "${work}/source"
  cmake -S "${work}/source/cmake" -B "${work}/build-mpi" \
    -C "${work}/source/cmake/presets/mpi.cmake" -DCMAKE_BUILD_TYPE=Release
  cmake --build "${work}/build-mpi" --parallel "${kJobs}"
  cmake -S "${work}/source/cmake" -B "${work}/build-omp" \
    -C "${work}/source/cmake/presets/kokkos_omp.cmake" -DCMAKE_BUILD_TYPE=Release \
    -DKokkos_ENABLE_OPENMP=ON
  cmake --build "${work}/build-omp" --parallel "${kJobs}"
  install -d /opt/sparta/bin
  install -m 755 "${work}/build-mpi/src/spa_mpi" \
    "${work}/build-omp/src/spa_kokkos_omp" /opt/sparta/bin/
}

# The official SDK, because a build from source would lack OpenCASCADE
# (STEP/IGES import and SetFactory("OpenCASCADE")): EL10 has no RPM of it.
InstallGmsh() {
  local -r work="${kWorkDir}/gmsh"
  local -r name="gmsh-${kGmshVersion}-Linux64-sdk"
  mkdir -p "${work}"
  curl --fail --location --retry 3 --output "${work}/${name}.tgz" \
    "https://gmsh.info/bin/Linux/${name}.tgz"
  echo "${kGmshSha256}  ${work}/${name}.tgz" | sha256sum --check
  tar -xzf "${work}/${name}.tgz" -C "${work}"
  mkdir -p /opt/gmsh
  cp -a "${work}/${name}/." /opt/gmsh/
  chmod -R u=rwX,go=rX /opt/gmsh
}

# Palace downloads and builds its dependencies (MFEM, libCEED, Hypre,
# SuperLU_DIST, MUMPS, PETSc, SLEPc, ...) and installs them with itself while
# it builds. It cannot be built with Ninja ("bad $-escape"), and its PETSc
# fails to configure when PETSC_DIR is set, so those variables are cleared.
# PALACE_WITH_64BIT_INT stays off: up to ~2^31 unknowns.
InstallPalace() {
  LoadOpenMpi
  unset PETSC_DIR PETSC_ARCH SLEPC_DIR
  local -r work="${kWorkDir}/palace"
  mkdir -p "${work}"
  git clone --depth 1 --branch "${kPalaceVersion}" \
    https://github.com/awslabs/palace.git "${work}/source"
  cmake -S "${work}/source" -B "${work}/build" \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX=/opt/palace \
    -DPALACE_WITH_OPENMP=ON -DPALACE_WITH_MUMPS=ON -DPALACE_WITH_64BIT_INT=OFF
  cmake --build "${work}/build" --parallel "${kJobs}"
}

# DIRAC with Open MPI, because KRCI with LUCIAREL stops without it ("only
# works reliably if DIRAC compiled with MPI"); pam then always starts
# dirac.x with mpirun (-np 1 unless --mpi=N), so it needs Open MPI on PATH.
# Integers are 32-bit, as in the Open MPI of the RPMs and in the OpenBLAS
# with OpenMP (openblas-openmp). With --int64 (and the ILP64 OpenBLAS), DIRAC
# talks to this 32-bit MPI through its own 32-bit interface, which Gen1Int
# does not use: X2C with KRCI (test krci_short) stopped with
# "Gen1IntShellBcast>> failed to allocate powers!". 64-bit integers would
# need an Open MPI built with them; what 32 bits cost, by DIRAC's
# documentation: no LUCITA (the non-relativistic CI; LUCIAREL works) and at
# most 16 GB of memory per MPI process.
# ExaCorr (--exatensor) is off: its TAPP library overwrites
# CMAKE_INSTALL_PREFIX in the cache, so make install would put DIRAC in the
# build tree, and it is downloaded from GitHub during the build. RELCCSD
# coupled cluster is there.
# setup takes a path in --blas/--lapack but ignores it (only "auto"
# searches), so the library is given with --explicit-libs, and setup exits
# with 0 even when CMake fails, hence the check for the Makefile. Make does
# not know that dirac.x needs the Fortran module of PElib
# (pelib_dirac_interface.mod), so pelib_interface is built first.
# make install puts pam-dirac in bin; pam is added next to it.
InstallDirac() {
  LoadOpenMpi
  local -r work="${kWorkDir}/dirac"
  mkdir -p "${work}"
  git clone --depth 1 --branch "${kDiracVersion}" --recurse-submodules \
    --shallow-submodules https://gitlab.com/dirac/dirac.git "${work}/source"
  cd "${work}/source"
  ./setup --fc=mpif90 --cc=mpicc --cxx=mpicxx --type=release --mpi \
    --blas=off --lapack=off --explicit-libs=/usr/lib64/libopenblaso.so \
    --exatensor=OFF --prefix=/opt/dirac "${work}/build"
  if [[ ! -f "${work}/build/Makefile" ]]; then
    echo "dirac: setup (CMake) failed; see above" >&2
    return 1
  fi
  cmake --build "${work}/build" --parallel "${kJobs}" --target pelib_interface
  cmake --build "${work}/build" --parallel "${kJobs}"
  cmake --install "${work}/build"
  ln -sfn pam-dirac /opt/dirac/bin/pam
}

main() {
  local opt
  while getopts 'an' opt; do
    case "${opt}" in
      a) gAdopt=1 ;;
      n) gDryRun=1 ;;
      *) echo "Usage: system.sh [-a] [-n]" >&2; exit 1 ;;
    esac
  done
  shift $((OPTIND - 1))
  if [[ $# -ne 0 ]]; then
    echo "Usage: system.sh [-a] [-n]" >&2
    exit 1
  fi

  if (( gDryRun )); then
    Log "Dry run on $(hostname): nothing is changed"
  else
    if [[ ${EUID} -ne 0 ]]; then
      echo "Run as root." >&2
      exit 1
    fi
    mkdir -p "${kStateDir}" "${kWorkDir}"
    exec > >(tee -a "${kLog}") 2>&1
    Log "Installing the computing environment on $(hostname) (log: ${kLog})"
  fi

  InstallRpms
  Step petsc "${kPetscVersion}" /opt/petsc InstallPetsc CheckPetsc
  Step slepc "${kSlepcVersion}" /opt/slepc InstallSlepc CheckSlepc
  Step root "${kRootVersion}" "${kRootPrefix}" InstallRoot CheckRoot
  Step elmer "${kElmerVersion}" /opt/elmerfem InstallElmer CheckElmer
  Step ngspice "${kNgspiceVersion}" /opt/ngspice InstallNgspice CheckNgspice
  Step molcas "${kMolcasBuild}" /opt/OpenMolcas InstallMolcas
  Step lammps "${kLammpsVersion}" /opt/lammps InstallLammps
  Step sparta "${kSpartaVersion}" /opt/sparta InstallSparta
  Step gmsh "${kGmshVersion}" /opt/gmsh InstallGmsh
  Step palace "${kPalaceVersion}" /opt/palace InstallPalace
  Step dirac "${kDiracVersion}" /opt/dirac InstallDirac

  if (( gDryRun )); then
    Log "Dry run done."
    return
  fi
  Log "All steps done."
  cat <<'EOF'

Not installed by this script:
  SIMION is licensed software. Install it by hand into
  /opt/simion-<build> with its license key simion.key next to the simion
  executable: see "SIMION by hand" in the README of linux-setup.

ROOT moved from /usr/local/root to /opt/root with 6.40.06. Remove
/usr/local/root, if there is one, once nobody uses it: programs built
against it keep using it until they are built again.

Nothing is set up for the users. Each user runs, as that user,
  compute/setup-user.sh [user@]host
which writes ~/.config/linux-setup/compute.sh (ROOT, PETSc, SLEPc, Open MPI,
OpenMolcas, DIRAC, and PATH for the programs) and loads it from ~/.bashrc. See
compute/bashrc.sh.
EOF
}

main "$@"
