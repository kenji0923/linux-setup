#!/usr/bin/env bash
# Payload of open-homes.sh, run as root. See open-homes.sh.
#
# Needs setfacl (acl).
#
# Usage: open-homes-apply.sh [-n] user|/directory...
#   A directory (an absolute path) is treated like a home; for tests.

set -uo pipefail
shopt -s nullglob dotglob

dry=0
if [[ "${1:-}" == -n ]]; then
  dry=1
  shift
fi

# Paths in a home that others must not read, relative to the home; globs are
# allowed. Others lose all access there; the owner and the group keep theirs
# (the FanLabAdmin group shares some of these).
readonly kPrivate=(
  .ssh .gnupg .pki .password-store .netrc .git-credentials
  .aws .kube .docker .azure .config/gcloud
  .config/rclone .config/gh .config/restic-backup .config/containers
  .config/google-chrome .config/chromium .config/Code .mozilla .thunderbird
  .local/share/keyrings .local/share/containers .local/share/gnome-remote-desktop
  .local/share/recently-used.xbel .local/state .cache
  .codex .claude .claude.json .gemini .config/opencode .local/share/opencode
  .vscode-server .vscode .cursor-server
  .bash_history .zsh_history .python_history .node_repl_history .mysql_history
  .psql_history .lesshst .viminfo .wget-hsts .Xauthority .ICEauthority
  '.vim*/undo*' '.vim*/backup*' '.vim*/swap*'
  '.local/dotfiles/*/undo*' '.local/dotfiles/*/backup*' '.local/dotfiles/*/swap*'
)
# Names of files that hold secrets, anywhere in a home: never opened, and
# closed to others.
readonly kPrivateNames=(
  .env '.env.*' '*.env' '*.env~' '*.pw' '*.key' '*.p12' '*.pfx' '*.kdbx'
  id_rsa id_ecdsa id_ed25519 id_dsa '*_rsa' '*_ed25519' .pgpass
  '*secret*' '*credential*' '*password*' '*token*'
  key3.db key4.db cert9.db logins.json 'Login Data*' 'Cookies*' 'Trust Tokens*'
)

# New accounts: useradd makes the home with HOME_MODE of login.defs (0700 on
# AlmaLinux); 0755 opens it like the others. UMASK there is the default of
# login sessions: 022 lets the group and others read new files.
readonly kLoginDefs="${OPEN_HOMES_LOGIN_DEFS:-/etc/login.defs}"  # tests set it
if [[ -f "${kLoginDefs}" ]]; then
  mode="$(awk '$1 == "HOME_MODE" {print $2}' "${kLoginDefs}")"
  if [[ "${mode}" != 0755 ]]; then
    echo "${kLoginDefs}: HOME_MODE ${mode:-unset} -> 0755 (homes of new users)"
    if (( ! dry )); then
      if [[ -n "${mode}" ]]; then
        sed -i -E 's/^HOME_MODE([[:space:]]+).*/HOME_MODE\10755/' "${kLoginDefs}"
      else
        printf 'HOME_MODE\t0755\n' >> "${kLoginDefs}"
      fi
    fi
  fi
  umask_default="$(awk '$1 == "UMASK" {print $2}' "${kLoginDefs}")"
  [[ "${umask_default}" == 022 || "${umask_default}" == 0022 ]] \
    || echo "${kLoginDefs}: UMASK is ${umask_default:-unset}, not 022; change by hand"
fi

Run() {
  if (( dry )); then
    echo "  would run: $*"
  else
    "$@"
  fi
}

for user in "$@"; do
  if [[ "${user}" == /* ]]; then
    home="${user}"
  else
    home="$(getent passwd "${user}" | cut -d: -f6)"
  fi
  if [[ -z "${home}" || ! -d "${home}" ]]; then
    echo "== ${user}: no home directory, skipped"
    continue
  fi
  echo "== ${user} (${home})"

  # 1. Close the private paths to others.
  prune=()
  for pattern in "${kPrivate[@]}"; do
    prune+=(-path "${home}/${pattern}" -o)
    for path in "${home}"/${pattern}; do
      [[ -e "${path}" && ! -L "${path}" ]] || continue
      count="$(find "${path}" -xdev \( -type f -o -type d \) -perm /o=rwx 2>/dev/null | wc -l)"
      if (( count > 0 )); then
        echo "  close to others: ${path#${home}/} (${count} entries)"
        (( dry )) || find "${path}" -xdev \( -type f -o -type d \) -perm /o=rwx \
                       -exec chmod o-rwx {} + 2>/dev/null
      fi
    done
  done
  unset 'prune[-1]'

  # 2. The home itself: the group and others may enter and list it. With an
  #    ACL (huaxu's lets jinyue pass), chmod g+rx would change only the mask,
  #    so setfacl sets the owning group's entry; without one, it sets the mode.
  entries="$(getfacl -cp "${home}" 2>/dev/null | grep -E '^(group|other)::')"
  if [[ "${entries}" != *"group::r"?x* || "${entries}" != *"other::r"?x* ]]; then
    echo "  open the home: $(stat -c %a "${home}") -> group and others r-x"
    Run setfacl -m g::rx,o::rx "${home}"
  fi

  walk=(find "${home}" -mindepth 1 -xdev \( "${prune[@]}" \) -prune -o \( -type f -o -type d \))
  names=()
  for name in "${kPrivateNames[@]}"; do
    names+=(-name "${name}" -o)
  done
  unset 'names[-1]'
  # Below a dot file or directory: written by programs (.config, .local,
  # .git, .secret_token).
  dotted=(\( -path "${home}/.*" -o -path "${home}/*/.*" \))

  # 3. Where people put their files (work, Documents, ...): the group and
  #    others may read every file and enter every directory (r, r-x; x on
  #    files only where the owner has it), except files named like secrets.
  content=("${walk[@]}" ! "${dotted[@]}" ! \( -type f \( "${names[@]}" \) \))
  shut=(\( ! -perm -g=r -o ! -perm -o=r
         -o \( -type d -o -perm -u=x \) \( ! -perm -g=x -o ! -perm -o=x \) \))
  listing="$("${content[@]}" "${shut[@]}" -printf '%m %y %P\n' 2>/dev/null)"
  echo "  open to group and others: $(grep -c ' f ' <<< "${listing}") files," \
       "$(grep -c ' d ' <<< "${listing}") directories"
  if (( dry )) && [[ -n "${listing}" ]]; then
    echo "  for example:"
    head -15 <<< "${listing}" | sed 's/^/    /'
  fi
  (( dry )) || "${content[@]}" "${shut[@]}" -exec chmod go+rX {} + 2>/dev/null

  # 4. In dot directories, programs keep secrets owner-only (600, 700:
  #    ssh, browsers, pulse, NSS). Only what the group may read or enter
  #    is opened to others; nothing is opened to the group.
  dots=("${walk[@]}" "${dotted[@]}" ! \( -type f \( "${names[@]}" \) \))
  readable=(-perm -g=r ! -perm -o=r)
  enterable=(-perm -g=x ! -perm -o=x)
  n="$("${dots[@]}" \( \( "${readable[@]}" \) -o \( "${enterable[@]}" \) \) -print 2>/dev/null | grep -c .)"
  echo "  in dot directories, open to others as for the group: ${n} entries"
  if (( ! dry )); then
    "${dots[@]}" "${readable[@]}" -exec chmod o+r {} + 2>/dev/null
    "${dots[@]}" "${enterable[@]}" -exec chmod o+x {} + 2>/dev/null
  fi

  # 4b. Data files named like secrets, wherever they are: closed to others.
  #     Not program code, libraries or executables named so (secrets.py).
  code=(! -perm /111 ! -name '*.py' ! -name '*.pyc' ! -name '*.so' ! -name '*.so.*'
        ! -name '*.[ch]' ! -name '*.[ch]pp' ! -name '*.js' ! -name '*.ts' ! -name '*.md'
        ! -name '*.html' ! -name '*.rst' ! -name '*.txt.in' ! -name '*.cmake' ! -name '*.pyi'
        ! -name '*.map' ! -name '*.patch' ! -name '*.css' ! -path '*/node_modules/*'
        ! -path '*/site-packages/*')
  secret=("${walk[@]}" -type f \( "${names[@]}" \) "${code[@]}")
  found="$("${secret[@]}" -perm /o=rwx -print 2>/dev/null)"
  if [[ -n "${found}" ]]; then
    echo "  close to others, by name: $(grep -c . <<< "${found}") files, e.g."
    head -5 <<< "${found}" | sed "s|^${home}/|    |"
    (( dry )) || "${secret[@]}" -perm /o=rwx -exec chmod o-rwx {} + 2>/dev/null
  fi

  # 5. New files: the umask decides. 022 (the system default) or 002 lets
  #    the group and others read; report a stricter umask set by the user.
  #    Programs that create files as 600 (keys) are not affected by it.
  for rc in .bashrc .bash_profile .profile .zshrc .zprofile; do
    [[ -f "${home}/${rc}" ]] || continue
    grep -H -n -E '^[^#]*umask[[:space:]]+0?[0-7][0-7][4-7]' "${home}/${rc}" \
      | sed "s|^${home}/|  stricter umask, change by hand: |"
  done
done
(( dry )) && echo "Dry run: nothing changed."
exit 0
