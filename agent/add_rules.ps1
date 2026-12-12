# The Windows counterpart of add_rules.py: adds the rules to the user's
# global instruction files of AI coding agents. add-rules.sh sends it with
# $Rules (the text) and $Dry (0 or 1) set in front of it.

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

foreach ($t in $targets) {
  $dir = Join-Path $env:USERPROFILE $t[1]
  $path = Join-Path $dir $t[2]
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
