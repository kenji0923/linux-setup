# Sourced by the wrapper scripts. Defines RunPayload, which runs a
# self-contained bash or Python script on this machine or on a remote host
# over ssh.

# Usage: RunPayload <script> <root|user> <host> [arg...]
#   <script>  A .py file runs with python3, anything else with bash.
#   root      Run with sudo, which prompts for a password on the target.
#   user      Run as the login user.
#   <host>    [user@]host, or "" for this machine.
#   arg...    Arguments for the script.
RunPayload() {
  local -r script="$1"
  local -r as="$2"
  local -r host="$3"
  shift 3

  # The script is sent as base64, so the target needs no copy of this
  # repository.
  local -r decode="\"\$(echo $(base64 -w 0 "${script}") | base64 -d)\""
  local command
  if [[ "${script}" == *.py ]]; then
    command="python3 -I -c ${decode}"
  else
    command="bash -c ${decode} bash"
  fi
  if [[ $# -gt 0 ]]; then
    command+=" $(printf '%q ' "$@")"
  fi
  if [[ "${as}" == "root" ]]; then
    command="sudo ${command}"
  fi

  if [[ -n "${host}" ]]; then
    ssh -t -x -o ConnectTimeout=10 -o ServerAliveInterval=30 "${host}" "${command}"
  else
    bash -c "${command}"
  fi
}

# Usage: IsWindowsHost <host>
# True when <host> runs Windows. Its ssh shell, cmd or PowerShell, expands
# %OS% or $env:OS to Windows_NT; a Unix shell expands neither.
IsWindowsHost() {
  [[ -n "$1" ]] || return 1
  local os
  os="$(ssh -o ConnectTimeout=10 "$1" 'echo %OS% $env:OS' < /dev/null)"
  [[ "${os}" == *Windows_NT* ]]
}

# Usage: RunPythonWithData <script.py> <host> <data>
#   Runs a Python script as the login user, on this machine (<host> "") or
#   over ssh on Linux or Windows. The script and <data>, one line such as
#   base64, go in on stdin, so neither shows in a command line: secrets stay
#   out of ps, and cmd's limit of 8191 characters does not apply. The script
#   reads <data> with sys.stdin.readline(). There is no sudo, so no terminal
#   is needed (ssh -T); on Windows, python is the one on PATH.
RunPythonWithData() {
  local -r script="$1"
  local -r host="$2"
  local -r data="$3"
  local -r boot="import sys,base64;exec(compile(base64.b64decode(sys.stdin.readline()),'payload','exec'))"
  local python=python3
  if IsWindowsHost "${host}"; then
    python=python
  fi
  { base64 -w 0 "${script}"; echo; printf '%s\n' "${data}"; } |
    if [[ -n "${host}" ]]; then
      ssh -T -x -o ConnectTimeout=10 "${host}" "${python} -I -c \"${boot}\""
    else
      "${python}" -I -c "${boot}"
    fi | tr -d '\r'
}
