# Agent instructions

## Scripts

- Every script that changes a machine must work both on the local machine and
  on a remote host over ssh. Take the target as an optional `[user@]host`
  argument: without it, change this machine; with it, run the change there over
  ssh.
- Do not require the repository or any other file to exist on the remote host.
  Send everything the remote side needs with the ssh command, for example by
  embedding files as base64 (see `firewalld/open-ports.sh`).
- Use `ssh -t` so that sudo on the remote host can prompt for a password, and
  `-o ConnectTimeout=10` so that an unreachable host fails fast instead of
  hanging.
