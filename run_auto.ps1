# Idle-time runner: fetch new saves, tailor, auto-approve what passes every check, apply one at a time.
# Starts only when the user has not used Claude for 10 min and the PC is idle. Stops on the usage limit.
param([switch]$Dry, [switch]$IgnoreGuard, [int]$MaxJobs = 3)
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
$env:PLAYWRIGHT_BROWSERS_PATH = "$PSScriptRoot\.browsers"
$env:TEMP = "$PSScriptRoot\.cache\tmp"; $env:TMP = $env:TEMP; New-Item -ItemType Directory -Force $env:TEMP | Out-Null
$env:CLAUDE_CODE_TMPDIR = "$PSScriptRoot\.cache\claude-tmp"
$env:npm_config_cache = "$PSScriptRoot\.cache\npm"
$py = ".\.venv\Scripts\python"
$stamp = Get-Date -Format "yyyy-MM-dd_HHmm"; $log = "logs\auto_$stamp.log"
function Say($m) { "$(Get-Date -f 'HH:mm:ss') $m" | Out-File $log -Append -Encoding utf8 }
$g = (& $py pipeline\auto.py guard $PID) | ConvertFrom-Json   # also clears an expired usage-limit cooldown
if (-not $IgnoreGuard -and -not $g.go) { Say "skip: $($g.reason)"; exit 0 }
if ($IgnoreGuard -and $g.reason -like "usage limit*") { Say "skip: $($g.reason)"; exit 0 }   # never run into an active limit
Set-Content output\auto.lock $PID
Add-Type -Namespace Win -Name Power -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f);'
[void][Win.Power]::SetThreadExecutionState([Convert]::ToUInt32("80000001",16))
$tools = "Read,Write,Edit,Glob,Grep,Bash(.venv/Scripts/python:*),Bash(.venv/Scripts/python *),mcp__playwright,mcp__claude_ai_Gmail__search_threads,mcp__claude_ai_Gmail__get_thread,mcp__claude_ai_Gmail__get_message"
function Limited($file) { $r = (& $py pipeline\auto.py limit $file) | ConvertFrom-Json; if ($r.limit) { Say "usage limit hit; cooling down until $($r.until)"; return $true }; return $false }
try {
  Say "auto tick start (dry=$Dry)"
  # 1) fetch new LinkedIn saves, at most every 2 hours (no Claude usage)
  $lf = "output\auto_fetch.txt"
  if ($IgnoreGuard -or -not (Test-Path $lf) -or ((Get-Date) - (Get-Item $lf).LastWriteTime).TotalMinutes -ge 120) {
    if ($Dry) { Say "dry: would fetch saved jobs" } else { & $py pipeline\fetch_saved.py *>> "logs\auto_fetch_$stamp.log"; Set-Content $lf (Get-Date); Say "fetched" }
  }
  # 1b) company career pages (Workday feeds in data/workday.json): at most every 12 hours, only roles posted in the last 7 days
  $df = "output\auto_discover.txt"
  if (-not (Test-Path $df) -or ((Get-Date) - (Get-Item $df).LastWriteTime).TotalHours -ge 12) {
    if ($Dry) { Say "dry: would search company career pages" } else {
      & $py pipeline\discover.py --only-workday --days 7 --per-company 3 --write *>> "logs\auto_discover_$stamp.log"
      Set-Content $df (Get-Date); Say "career pages searched"
    }
  }
  # 2) tailor anything new
  $new = @(Get-ChildItem jobs\*\job.json | Select-String '"status": "new"')
  if ($new.Count -gt 0) {
    if ($Dry) { Say "dry: would tailor $($new.Count) new job(s)" } else {
      $tp = "Run the TAILOR task from CLAUDE.md for every job with status new. In each tailor.json the requirement strings MUST be short literal keywords or phrases of 1 to 4 words copied from the job post (put the full sentence in the quote field), because keyword coverage is a literal match; never use sentence-style requirement rows. Aim for keyword coverage of 80 percent or more with TRUE profile facts only. Note any US citizenship, export-control or clearance requirement in open_questions. Report one line per job with fit, page fill and coverage."
      claude -p $tp --allowedTools $tools --permission-mode acceptEdits *>> "logs\auto_tailor_$stamp.log"
      Say "tailored $($new.Count)"
      if (Limited "logs\auto_tailor_$stamp.log") { return }
    }
  }
  # 3) hard checks on everything approved; auto-approve tailored jobs that pass every check
  $a = if ($Dry) { & $py pipeline\align_check.py --promote --dry } else { & $py pipeline\align_check.py --promote }
  Say "align: $a"
  # 4) apply, one job at a time, re-checking the guard between jobs
  for ($n = 1; $n -le $MaxJobs; $n++) {
    if (-not $IgnoreGuard) { $g = (& $py pipeline\auto.py guard $PID) | ConvertFrom-Json; if (-not $g.go) { Say "stop: $($g.reason)"; break } }
    $nx = (& $py pipeline\auto.py next) | ConvertFrom-Json
    if (-not $nx.id) { Say "nothing to apply ($($nx.reason))"; break }
    if ($Dry) { Say "dry: would apply to $($nx.id)"; break }
    & $py pipeline\auto.py record $nx.id | Out-Null
    Say "applying $($nx.id)"
    & .\run_apply.ps1 -JobId $nx.id
    $last = Get-ChildItem logs\apply_*.log | Sort-Object LastWriteTime | Select-Object -Last 1
    if (Limited $last.FullName) { break }
  }
  # 5) LinkedIn outreach: 3 plain connection requests for one applied company per run (slow on purpose)
  $limited = Test-Path output\limit_until.txt
  if (-not $limited) {
    $g2 = if ($IgnoreGuard) { [pscustomobject]@{go=$true} } else { (& $py pipeline\auto.py guard $PID) | ConvertFrom-Json }
    if ($g2.go) {
      $oc = (& $py pipeline\auto.py outreach_next) | ConvertFrom-Json
      if ($oc.company) {
        if ($Dry) { Say "dry: would send 3 connection requests at $($oc.company)" } else {
          Say "outreach: $($oc.company)"
          .\run_outreach.ps1 -Companies $oc.company
          $lo = Get-ChildItem logs\outreach_*.log | Sort-Object LastWriteTime | Select-Object -Last 1
          [void](Limited $lo.FullName)
        }
      } else { Say "outreach: nothing ($($oc.reason))" }
      # 6) once a day: read-only check for accepted requests, drafts follow-ups for the user to send
      $cd = (& $py pipeline\auto.py check_due) | ConvertFrom-Json
      if ($cd.due -and -not (Test-Path output\limit_until.txt)) {
        if ($Dry) { Say "dry: would check $($cd.pending) pending requests" } else {
          Say "acceptance check ($($cd.pending) pending)"
          & $py pipeline\connections_scan.py *>> "logs\connections_$stamp.log"
          .\run_outreach.ps1 -Check
          & $py pipeline\auto.py touch_check | Out-Null
        }
      }
      # 7) every 8 hours: read-only Gmail check for rejections / interviews, recorded in the tracker
      $ib = "output\inbox_last_run.txt"
      if (-not (Test-Path output\limit_until.txt) -and (-not (Test-Path $ib) -or ((Get-Date) - (Get-Item $ib).LastWriteTime).TotalHours -ge 8)) {
        if ($Dry) { Say "dry: would check the inbox" } else {
          Say "inbox check"
          $env:CLAUDE_CODE_TMPDIR = "$PSScriptRoot\.cache\claude-tmp"
          claude -p "Run the INBOX CHECK task from CLAUDE.md. Read only; never send, reply, label, archive or delete." --allowedTools "mcp__claude_ai_Gmail__search_threads,mcp__claude_ai_Gmail__get_thread,Read,Write,Bash(.venv/Scripts/python pipeline/outcomes.py:*)" --permission-mode acceptEdits *>> "logs\inbox_$stamp.log"
          Set-Content $ib (Get-Date)
        }
      }
    }
  }
} finally {
  & $py pipeline\tracker.py *>> $log
  & $py pipeline\submit_page.py *>> $log
  & $py pipeline\auto.py report | Out-Null
  [void][Win.Power]::SetThreadExecutionState([Convert]::ToUInt32("80000000",16))
  Remove-Item output\auto.lock -ErrorAction SilentlyContinue
  Say "auto tick end"
}
