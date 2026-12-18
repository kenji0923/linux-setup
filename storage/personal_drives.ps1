# Run by personal-drives.sh on a Windows machine, as the login user, with
# $Dry (0 or 1), $Drives ("H|host|\share\path|label" ...) and $Password
# (may be empty) set before it. Maps each drive letter persistently for this
# user and gives it the label shown in Explorer. A letter that is a local
# drive or remembered for another path is left alone; one remembered for
# the same path is not mapped again.
#
# Mappings and saved credentials made in an ssh session do not reach the
# desktop session, so the work runs in the desktop session of the signed-in
# user through a one-time scheduled task. With nobody signed in, nothing is
# done. The machine's own disk is mapped through \\localhost (Windows refuses
# its own name). With $Password, the credentials of FanLabAdmin are saved
# for each remote host first; the password goes to the task in a file in
# %TEMP% (readable by this user only) that the task deletes.

$ErrorActionPreference = 'Stop'

$local = @(Get-NetIPAddress -AddressFamily IPv4 | ForEach-Object IPAddress)
$todo = @()
foreach ($d in $Drives) {
  $letter, $hostName, $path, $label = $d -split '\|', 4
  $ips = @()
  try { $ips = @([System.Net.Dns]::GetHostAddresses($hostName) | ForEach-Object IPAddressToString) } catch {}
  $own = @($ips | Where-Object { $local -contains $_ }).Count -gt 0
  $target = if ($own) { 'localhost' } else { $hostName }
  $unc = "\\$target$path"
  $key = "HKCU:\Network\$letter"
  $remembered = $null
  if (Test-Path $key) { $remembered = (Get-ItemProperty $key).RemotePath }
  $drive = Get-PSDrive -Name $letter -PSProvider FileSystem -ErrorAction SilentlyContinue
  if ($remembered -and $remembered -ne $unc -and $remembered -notlike "*$path") {
    "${letter}: skipped, mapped to $remembered"; continue
  }
  if (-not $remembered -and $drive) { "${letter}: skipped, in use ($($drive.Root))"; continue }
  # Explorer's name for the drive, instead of "personal (\\host\share)".
  $mp = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\MountPoints2\' + $unc.Replace('\', '#')
  $old = $null
  if (Test-Path $mp) { $old = (Get-ItemProperty $mp -ErrorAction SilentlyContinue)._LabelFromReg }
  if ($old -ne $label) {
    if ($Dry) { "${letter}: would label it $label" }
    else {
      New-Item -Path $mp -Force | Out-Null
      Set-ItemProperty -Path $mp -Name _LabelFromReg -Value $label
      "${letter}: labelled $label"
    }
  }
  if ($remembered -eq $unc) { "${letter}: $unc (mapped already)"; continue }
  $todo += , @($letter, $unc, $target, $remembered)
}
if ($todo.Count -eq 0) { return }
if ($Dry) {
  foreach ($t in $todo) { "$($t[0]): would map $($t[1])" }
  if ($Password) { 'would save the credentials of FanLabAdmin for the remote hosts' }
  'Dry run: nothing changed.'
  return
}

$me = $env:USERNAME
$desktop = Get-CimInstance Win32_Process -Filter "Name='explorer.exe'" |
  Where-Object { (Invoke-CimMethod -InputObject $_ -MethodName GetOwner).User -eq $me }
if (-not $desktop) {
  "Nobody is signed in as $me here: nothing done. Run again while signed in."
  return
}

$name = 'linux-setup-personal-drives-' + [guid]::NewGuid().ToString().Substring(0, 8)
$script = Join-Path $env:TEMP "$name.ps1"
$log = Join-Path $env:TEMP "$name.log"
$pwFile = Join-Path $env:TEMP "$name.pw"
$hosts = @($todo | Where-Object { $_[2] -ne 'localhost' } | ForEach-Object { $_[2] } | Sort-Object -Unique)

$lines = @(
  '$ErrorActionPreference = "Continue"'
  "`$log = '$log'"
  "`$pwFile = '$pwFile'"
  'function Log($t) { Add-Content -Path $log -Value $t }'
  'try {'
  '  if (Test-Path $pwFile) {'
  '    $pw = Get-Content -Raw $pwFile; Remove-Item $pwFile -Force'
  '    Add-Type -TypeDefinition @"'
  'using System; using System.Runtime.InteropServices;'
  'public static class LsCred {'
  '  [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]'
  '  struct CREDENTIAL { public int Flags; public int Type; public string TargetName; public string Comment;'
  '    public long LastWritten; public int CredentialBlobSize; public IntPtr CredentialBlob; public int Persist;'
  '    public int AttributeCount; public IntPtr Attributes; public string TargetAlias; public string UserName; }'
  '  [DllImport("advapi32.dll", CharSet = CharSet.Unicode, SetLastError = true)]'
  '  static extern bool CredWrite(ref CREDENTIAL c, int flags);'
  '  public static void Write(string target, string user, string pw) {'
  '    var c = new CREDENTIAL(); c.Type = 2; c.Persist = 2; c.TargetName = target; c.UserName = user;'
  '    c.CredentialBlob = Marshal.StringToCoTaskMemUni(pw); c.CredentialBlobSize = pw.Length * 2;'
  '    try { if (!CredWrite(ref c, 0)) throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error()); }'
  '    finally { Marshal.ZeroFreeCoTaskMemUnicode(c.CredentialBlob); } } }'
  '"@'
)
foreach ($h in $hosts) {
  $lines += "    [LsCred]::Write('$h', 'FanLabAdmin', `$pw); Log 'credentials saved for $h'"
}
$lines += @(
  '    $pw = $null'
  '  }'
)
foreach ($t in $todo) {
  if ($t[3]) { $lines += "  cmd /c 'net use $($t[0]): /delete /y < NUL' | Out-Null" }
  $lines += "  Log ('$($t[0]): $($t[1]) -- ' + ((cmd /c 'net use $($t[0]): `"$($t[1])`" /persistent:yes < NUL 2>&1' | Where-Object { `$_.Trim() }) -join ' '))"
}
$lines += @(
  '} catch { Log ("error: " + $_.ToString()) }'
  'Log "end"'
)
Set-Content -Path $script -Value $lines -Encoding UTF8
if ($Password) { Set-Content -Path $pwFile -Value $Password -NoNewline -Encoding UTF8 }

try {
  $action = New-ScheduledTaskAction -Execute 'powershell.exe' `
    -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`""
  $principal = New-ScheduledTaskPrincipal -UserId $me -LogonType Interactive
  Register-ScheduledTask -TaskName $name -Action $action -Principal $principal -Force | Out-Null
  Start-ScheduledTask -TaskName $name
  for ($i = 0; $i -lt 90; $i++) {
    Start-Sleep -Seconds 1
    if ((Test-Path $log) -and ((Get-Content $log) -contains 'end')) { break }
  }
  if (Test-Path $log) {
    Get-Content $log | Where-Object { $_ -ne 'end' }
  } else {
    'The task did not run; nothing was mapped.'
  }
} finally {
  Stop-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
  Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue
  Remove-Item $script, $log, $pwFile -ErrorAction SilentlyContinue
}
