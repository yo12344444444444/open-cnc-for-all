# Relaunches Claude Code until PROGRESS.md says STATUS: ALL_DONE. Run from the cdrecover folder:
#   powershell -ExecutionPolicy Bypass -File tools\auto-resume.ps1
# Stop it: create a file called STOP, or press Ctrl+C.
param([int]$WaitMinutes = 15, [int]$MaxHours = 168, [int]$MaxIdleRuns = 3, [string]$Claude = "claude", [switch]$SelfTest)

$resume = "Read CLAUDE.md, PROGRESS.md, ANSWERS.md. Do the next unchecked task, following PROMPT.md. Update PROGRESS.md and commit after every finished task. Don't ask questions: blockers go to HUMAN_TODO.md and you continue with what you can. Stop only at STATUS: ALL_DONE."

# Seconds to wait if $text is Claude Code's own limit message, else 0.
# Only the last lines count: this project's normal output also talks about rate limits.
function Get-LimitWait([string]$text, [datetime]$now, [int]$defaultMinutes) {
  $tail = (($text.Trim() -split "`r?`n") | Select-Object -Last 3) -join "`n"
  if ($tail -notmatch "(?i)(usage|session|weekly|5-hour|opus|sonnet) limit reached|(hit|reached) your (\w+[ -]?){0,2}limit") { return 0 }
  $when = $null
  $inv = [Globalization.CultureInfo]::InvariantCulture
  if ($tail -match "\|(\d{10})\b") {
    $when = [DateTimeOffset]::FromUnixTimeSeconds([long]$Matches[1]).LocalDateTime
  } elseif ($tail -match "(?i)resets?\s+in\s+(\d+)\s*(h|m)") {
    if ($Matches[2] -eq "h") { $when = $now.AddHours([int]$Matches[1]) } else { $when = $now.AddMinutes([int]$Matches[1]) }
  } elseif ($tail -match "(?i)resets?\s+(?:at\s+)?(?:([a-z]{3})[a-z]*\s+(\d{1,2}),?\s+(?:at\s+)?)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)") {
    $mon = $Matches[1]; $day = $Matches[2]
    $h = [int]$Matches[3] % 12; if ($Matches[5] -eq "pm") { $h += 12 }
    $min = 0; if ($Matches[4]) { $min = [int]$Matches[4] }
    if ($mon) {
      try {
        $d = [datetime]::ParseExact("$mon $day $($now.Year)", "MMM d yyyy", $inv)
        if ($d -lt $now.Date.AddDays(-1)) { $d = $d.AddYears(1) }
        $when = $d.AddHours($h).AddMinutes($min)
      } catch { $when = $null }
    } else {
      $when = $now.Date.AddHours($h).AddMinutes($min)
      if ($when -le $now) { $when = $when.AddDays(1) }
    }
  }
  if (-not $when) { return $defaultMinutes * 60 }
  return [int][math]::Max(($when - $now).TotalSeconds, 60) + 120
}

if ($SelfTest) {
  $n = [datetime]"2026-03-10T13:00:00"; $bad = 0
  $cases = @(
    @("You've hit your limit - resets 3pm (America/New_York)", 7320), @("5-hour limit reached - resets 1:30pm", 1920),
    @("You've hit your weekly limit - resets Mar 12, 9am", 158520), @("Session limit reached, resets 11am", 79320),
    @("usage limit reached, resets in 2 hours", 7320), @("Claude usage limit reached.", 900),
    @("Discourse rate limit found: backs off, resets at 3pm", 0), @("Done. Committed.", 0))
  foreach ($c in $cases) { $g = Get-LimitWait $c[0] $n 15; if ($g -ne $c[1]) { $bad++; Write-Host "FAIL '$($c[0])' got $g want $($c[1])" } }
  Write-Host "$($cases.Count - $bad)/$($cases.Count) passed"; exit $bad
}

Set-Location (Split-Path $PSScriptRoot -Parent)
$log = Join-Path $PWD "auto-resume.log"
function Log($m) { $l = "[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm"), $m; Write-Host $l; Add-Content -Path $log -Value $l -Encoding UTF8 }
function Progress-Hash { if (Test-Path PROGRESS.md) { (Get-FileHash PROGRESS.md).Hash } else { "" } }

# Keep the PC awake only while this window runs; your power settings are not changed.
if ($env:OS -eq "Windows_NT") {
  try {
    $k = Add-Type -Name P -Namespace W -PassThru -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f);'
    [void]$k::SetThreadExecutionState([uint32]2147483649)
  } catch { Log "Could not block sleep: $_" }
}
$activate = Join-Path $PWD ".venv\Scripts\Activate.ps1"
if (Test-Path $activate) { . $activate }

$deadline = (Get-Date).AddHours($MaxHours); $idle = 0
while ((Get-Date) -lt $deadline) {
  if (Test-Path STOP) { Log "STOP file found. Exiting."; break }
  if ((Test-Path PROGRESS.md) -and (Select-String -Path PROGRESS.md -Pattern "^STATUS: ALL_DONE" -Quiet)) { Log "All done. Read REPORT.md."; break }
  $before = Progress-Hash
  Log "Starting Claude Code..."
  # A fresh session each time: the tracking files hold the context, and it costs far fewer tokens than -c.
  $out = & $Claude -p $resume --permission-mode acceptEdits 2>&1 | Out-String
  Add-Content -Path $log -Value $out -Encoding UTF8
  $wait = Get-LimitWait $out (Get-Date) $WaitMinutes
  if ($wait -gt 0) { Log ("Limit hit. Waiting {0} min." -f [int]($wait / 60)); Start-Sleep -Seconds $wait; continue }
  if ((Progress-Hash) -eq $before) { $idle++ } else { $idle = 0 }
  if ($idle -ge $MaxIdleRuns) { Log "$idle runs with no progress. Stopping to save tokens; see HUMAN_TODO.md."; break }
  Log "Session ended. Continuing in 1 min."; Start-Sleep -Seconds 60
}
