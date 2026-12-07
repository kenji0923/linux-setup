# linux-setup

Scripts for setting up Linux machines.

## disable-sleep.sh

Disables suspend and hibernate on a remote host by masking the systemd sleep
targets (`sleep`, `suspend`, `hibernate`, `hybrid-sleep`). Useful for machines
used remotely, where the GDM login screen would otherwise suspend the machine
after 15 minutes when nobody is logged in at the console.

```
./disable-sleep.sh user@host
```

sudo on the remote host prompts for a password. Each target should then be
reported as `masked`.

To undo:

```
ssh -t user@host sudo systemctl unmask sleep.target suspend.target hibernate.target hybrid-sleep.target
```
