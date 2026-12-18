# The Windows counterpart of add_rules.py: adds the rules to the user's
# global instruction files of AI coding agents. add-rules.sh sends it with
# $Rules (the text), $Dry (0 or 1) and $Name (the folder in .config) set in
# front of it. When CLAUDE.md imports AGENTS.md (a line "@AGENTS.md"), the
# rules for Claude Code go into .claude\AGENTS.md and are removed from
# CLAUDE.md, as in add_rules.py. The rules are also copied to
# .config\<name>\agent-rules.md.

$ErrorActionPreference = 'Stop'
$begin = '<!-- linux-setup:file-placement begin -->'
$end = '<!-- linux-setup:file-placement end -->'
$utf8 = New-Object System.Text.UTF8Encoding $false

# agent, directory under home, file, create the directory if missing
$targets = @(
  @('Claude Code', '.claude', 'CLAUDE.md', $true),
  @('Codex', '.codex', 'AGENTS.md', $true),
  @('OpenCode', '.config\opencode', 'AGENTS.md', $false),
  @('Copilot CLI', '.copilot', 'copilot-instructions.md', $false)
)

function Remove-Rules($text) {
  $b = $text.IndexOf($begin)
  $e = $text.IndexOf($end)
  if ($b -lt 0 -or $e -lt $b) { return $text }
  $rest = $text.Substring($e + $end.Length)
  if ($rest.StartsWith("`r`n")) { $rest = $rest.Substring(2) }
  elseif ($rest.StartsWith("`n")) { $rest = $rest.Substring(1) }
  $head = $text.Substring(0, $b)
  if ($head.EndsWith("`r`n`r`n")) { $head = $head.Substring(0, $head.Length - 2) }
  elseif ($head.EndsWith("`n`n")) { $head = $head.Substring(0, $head.Length - 1) }
  return $head + $rest
}

$config = Join-Path $env:USERPROFILE (Join-Path '.config' $Name)
$copy = Join-Path $config 'agent-rules.md'
$copyText = ''
if (Test-Path -LiteralPath $copy) { $copyText = [IO.File]::ReadAllText($copy) }
$copyNew = $Rules.TrimEnd() + "`n"
$copyLabel = '{0,-12} {1}' -f 'copy', $copy
if ($copyNew -ceq $copyText) { "${copyLabel}: unchanged" } else {
  if (-not $Dry) {
    New-Item -ItemType Directory -Force -Path $config | Out-Null
    [IO.File]::WriteAllText($copy, $copyNew, $utf8)
  }
  $would = if ($Dry) { 'would be ' } else { '' }
  "${copyLabel}: ${would}$(if ($copyText) { 'updated' } else { 'created' })"
}

foreach ($t in $targets) {
  $dir = Join-Path $env:USERPROFILE $t[1]
  $path = Join-Path $dir $t[2]
  if ($t[0] -eq 'Claude Code' -and (Test-Path -LiteralPath $path)) {
    $text = [IO.File]::ReadAllText($path)
    $imports = $text -split "\r?\n" | Where-Object { $_.Trim() -in '@AGENTS.md', '@./AGENTS.md' }
    if ($imports) {
      $label = '{0,-12} {1}' -f $t[0], $path
      $cleared = Remove-Rules $text
      if ($cleared -ceq $text) {
        "${label}: imports AGENTS.md, the rules go there"
      } else {
        if (-not $Dry) { [IO.File]::WriteAllText($path, $cleared, $utf8) }
        $would = if ($Dry) { 'would be ' } else { '' }
        "${label}: ${would}cleared (it imports AGENTS.md, the rules go there)"
      }
      $path = Join-Path $dir 'AGENTS.md'
    }
  }
  $label = '{0,-12} {1}' -f $t[0], $path
  if (-not (Test-Path -LiteralPath $dir)) {
    if (-not $t[3]) { "${label}: skipped, $($t[0]) is not set up"; continue }
    if (-not $Dry) { New-Item -ItemType Directory -Path $dir | Out-Null }
  }
  $text = ''
  if (Test-Path -LiteralPath $path) { $text = [IO.File]::ReadAllText($path) }
  $nl = if ($text.Contains("`r`n")) { "`r`n" } else { "`n" }
  $block = ($begin + "`n" + $Rules.TrimEnd() + "`n" + $end + "`n").Replace("`n", $nl)
  $b = $text.IndexOf($begin)
  $e = $text.IndexOf($end)
  if ($b -ge 0 -and $e -gt $b) {
    $rest = $text.Substring($e + $end.Length)
    if ($rest.StartsWith("`r`n")) { $rest = $rest.Substring(2) }
    elseif ($rest.StartsWith("`n")) { $rest = $rest.Substring(1) }
    $new = $text.Substring(0, $b) + $block + $rest
    $what = 'updated'
  } elseif ($text.Length -eq 0) {
    $new = $block
    $what = 'created'
  } else {
    $new = $text
    if (-not $new.EndsWith("`n")) { $new += $nl }
    $new += $nl + $block
    $what = 'added'
  }
  if ($new -ceq $text) { "${label}: unchanged"; continue }
  if (-not $Dry) { [IO.File]::WriteAllText($path, $new, $utf8) }
  $would = if ($Dry) { 'would be ' } else { '' }
  "${label}: $would$what"
}
