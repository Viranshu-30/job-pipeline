$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
$env:PLAYWRIGHT_BROWSERS_PATH = "$PSScriptRoot\.browsers"
$env:TEMP = "$PSScriptRoot\.cache\tmp"; $env:TMP = $env:TEMP; New-Item -ItemType Directory -Force $env:TEMP | Out-Null
$env:CLAUDE_CODE_TMPDIR = "$PSScriptRoot\.cache\claude-tmp"
$env:npm_config_cache = "$PSScriptRoot\.cache\npm"
if (Test-Path outpututo.lock) { exit 0 }   # the idle-time runner is working; never tailor twice at once
Set-Content outpututo.lock $PID
$stamp = Get-Date -Format "yyyy-MM-dd_HHmm"
$tools = "Read,Write,Edit,Glob,Grep,Bash(.venv/Scripts/python:*),Bash(.venv/Scripts/python *),mcp__playwright,mcp__claude_ai_Gmail__search_threads,mcp__claude_ai_Gmail__get_thread,mcp__claude_ai_Gmail__get_message"
# 1) pull new saved jobs from LinkedIn  2) tailor a resume for each new job
.venv\Scripts\python pipeline\fetch_saved.py *>> "logs\fetch_$stamp.log"
if (Get-ChildItem jobs\*\job.json -ErrorAction SilentlyContinue | Select-String '"status": "new"') {
  claude -p "Run the TAILOR task from CLAUDE.md for every job with status new. Report one line per job." --allowedTools $tools --permission-mode acceptEdits *>> "logs\tailor_$stamp.log"
}
.\.venv\Scripts\python pipeline\tracker.py *>> "logs\fetch_$stamp.log"
Remove-Item outpututo.lock -ErrorAction SilentlyContinue
