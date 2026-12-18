# Finds directory junctions that an elevated program cannot follow and, unless
# $Dry, makes them again from this elevated session, with the same target, so
# that they become trusted. trust-links.sh sends this script with $Dry (0 or
# 1) set in front of it. Run it elevated: over ssh, an administrator is.
#
# Why: Windows does not let elevated programs (an administrator's ssh
# session, the agents and tools run in it, scheduled tasks with highest
# privileges) follow a junction that a program without elevation made, for
# example scoop run from the desktop: it fails with ERROR_UNTRUSTED_MOUNT_POINT
# (448, "The path cannot be traversed because it contains an untrusted mount
# point"). The same folder works on the desktop. A junction made by an
# elevated program is trusted, so making it again from here fixes it.
#
# Looked at: scoop's apps folder (4 levels deep, where scoop links current,
# site-packages, Scripts and the like) and persist folder (3 levels), the top of the home
# folder and the top of each fixed drive. Only junctions whose target is a
# folder on a local NTFS drive are made again; others are reported.

$ErrorActionPreference = 'Stop'
$kUntrusted = 448

function Report($what, $path, $text) {
  '{0,-10} {1}: {2}' -f $what, $path, $text
}

# Returns the Windows error of listing $path, 0 if it works.
function ListError($path) {
  try {
    $null = [IO.Directory]::EnumerateFileSystemEntries($path).GetEnumerator().MoveNext()
    return 0
  } catch {
    $e = $_.Exception
    while ($e.InnerException) { $e = $e.InnerException }
    $code = $e.HResult -band 0xFFFF
    if ($code -eq $kUntrusted -or $e.Message -match 'untrusted mount point') {
      return $kUntrusted
    }
    return $code
  }
}

function Junctions($root, $depth) {
  if (-not (Test-Path -LiteralPath $root)) { return }
  $queue = New-Object System.Collections.Queue
  $queue.Enqueue(@((Get-Item -LiteralPath $root -Force), 0))
  while ($queue.Count) {
    $dir, $level = $queue.Dequeue()
    try { $children = $dir.GetDirectories() } catch { continue }
    foreach ($child in $children) {
      if ($child.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        $child.FullName
      } elseif ($level + 1 -lt $depth) {
        $queue.Enqueue(@($child, ($level + 1)))
      }
    }
  }
}

$scoop = if ($env:SCOOP) { $env:SCOOP } else { Join-Path $env:USERPROFILE 'scoop' }
$paths = @()
$paths += Junctions (Join-Path $scoop 'apps') 4
$paths += Junctions (Join-Path $scoop 'persist') 3
$paths += Junctions $env:USERPROFILE 1
foreach ($drive in [IO.DriveInfo]::GetDrives()) {
  if ($drive.DriveType -eq 'Fixed' -and $drive.IsReady) {
    $paths += Junctions $drive.RootDirectory.FullName 1
  }
}
$paths = $paths | Sort-Object -Unique

$found = 0; $todo = 0; $fixed = 0; $failed = 0
foreach ($path in $paths) {
  if ((ListError $path) -ne $kUntrusted) { continue }
  $found++
  $item = Get-Item -LiteralPath $path -Force
  $target = @($item.Target)[0]
  if ($item.LinkType -ne 'Junction' -or -not $target) {
    Report 'skipped' $path "untrusted $($item.LinkType), not a junction; left as it is"
    continue
  }
  $target = $target -replace '^\\\\\?\\', ''
  $drive = $null
  try { $drive = New-Object IO.DriveInfo ([IO.Path]::GetPathRoot($target)) } catch {}
  if (-not (Test-Path -LiteralPath $target -PathType Container) -or
      -not $drive -or $drive.DriveType -ne 'Fixed' -or $drive.DriveFormat -ne 'NTFS') {
    Report 'skipped' $path "untrusted, target $target is not a folder on a local NTFS drive; left as it is"
    continue
  }
  $todo++
  if ($Dry) {
    Report 'untrusted' $path "-> $target; would be made again"
    continue
  }
  # Removing a junction without recursion removes the link only, never the
  # files of its target. No cmd: it would expand %VAR% in the paths.
  try {
    [IO.Directory]::Delete($path, $false)
  } catch {
    $failed++
    Report 'FAILED' $path "could not remove the junction, left as it is: $($_.Exception.Message)"
    continue
  }
  $problem = $null
  try {
    New-Item -ItemType Junction -Path $path -Target $target -ErrorAction Stop | Out-Null
  } catch {
    $problem = $_.Exception.Message
    if (-not (Test-Path -LiteralPath $path)) {
      try {  # one more try, so that the junction is not left missing
        New-Item -ItemType Junction -Path $path -Target $target -ErrorAction Stop | Out-Null
      } catch {}
    }
  }
  if (-not (Test-Path -LiteralPath $path)) {
    $failed++
    Report 'FAILED' $path "JUNCTION MISSING; make it again with: mklink /J `"$path`" `"$target`" ($problem)"
  } elseif ($problem -or (ListError $path) -ne 0) {
    $failed++
    Report 'FAILED' $path "-> $target made again, but still not usable here: $problem"
  } else {
    $fixed++
    Report 'fixed' $path "-> $target"
  }
}
$verb = if ($Dry) { 'would be made again' } else { 'made again' }
"Junctions looked at: $($paths.Count); untrusted: $found; ${verb}: $(if ($Dry) { $todo } else { $fixed }); skipped: $($found - $todo); failed: $failed"
if ($failed) { exit 1 }
