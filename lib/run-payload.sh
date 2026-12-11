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
