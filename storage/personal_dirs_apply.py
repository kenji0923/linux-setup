"""Root payload of personal-dirs.sh: argv = dry disk user,user,..."""

import os
import pwd
import stat
import sys


def Main():
  dry = sys.argv[1] == "1"
  disk = os.path.realpath(sys.argv[2])
  users = [u for u in sys.argv[3].split(",") if u]
  prefix = "would " if dry else ""

  if not os.path.ismount(disk):
    sys.exit(f"{disk} is not a mount point; is the disk mounted?")
  device = os.stat(disk).st_dev

  def Fix(path, uid, gid, mode):
    st = os.lstat(path)
    if (st.st_uid, st.st_gid, stat.S_IMODE(st.st_mode)) == (uid, gid, mode):
      return
    print(f"{prefix}set {path} to {pwd.getpwuid(uid).pw_name}, "
          f"{mode:04o} (was {pwd.getpwuid(st.st_uid).pw_name}, "
          f"{stat.S_IMODE(st.st_mode):04o})")
    if not dry:
      os.chown(path, uid, gid)
      os.chmod(path, mode)

  personal = os.path.join(disk, "personal")
  if not os.path.isdir(personal):
    print(f"{prefix}create {personal}")
    if not dry:
      os.mkdir(personal, 0o755)
  if os.path.isdir(personal):
    Fix(personal, 0, 0, 0o755)

  for user in users:
    try:
      account = pwd.getpwnam(user)
    except KeyError:
      print(f"skip {user}: no such user here")
      continue
    target = os.path.join(personal, user)
    top = os.path.join(disk, user)
    old = (os.path.isdir(top) and not os.path.islink(top)
           and os.lstat(top).st_uid == account.pw_uid)
    if old and os.path.lexists(target):
      print(f"skip {user}: both {top} and {target} exist; merge them by hand")
      continue
    if old:
      if os.lstat(top).st_dev != device:
        print(f"skip {user}: {top} is another file system")
        continue
      print(f"{prefix}move {top} to {target} and link {top} -> "
            f"personal/{user}")
      if not dry:
        os.rename(top, target)
        os.symlink(f"personal/{user}", top)
    elif not os.path.lexists(target):
      print(f"{prefix}create {target} for {user}")
      if not dry:
        os.mkdir(target, 0o755)
        os.chown(target, account.pw_uid, account.pw_gid)
    if os.path.lexists(top) and not os.path.islink(top) and not old:
      print(f"note: {top} exists and is not {user}'s; left alone")

  Fix(disk, 0, 0, 0o755)
  print(f"\n{disk}:")
  for name in sorted(os.listdir(disk)):
    path = os.path.join(disk, name)
    st = os.lstat(path)
    link = f" -> {os.readlink(path)}" if os.path.islink(path) else ""
    print(f"  {stat.filemode(st.st_mode)} "
          f"{pwd.getpwuid(st.st_uid).pw_name:16} {name}{link}")


Main()
