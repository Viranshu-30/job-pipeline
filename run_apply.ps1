param([string]$JobId = "")
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
$env:PLAYWRIGHT_BROWSERS_PATH = "$PSScriptRoot\.browsers"
$env:TEMP = "$PSScriptRoot\.cache\tmp"; $env:TMP = $env:TEMP; New-Item -ItemType Directory -Force $env:TEMP | Out-Null
$env:CLAUDE_CODE_TMPDIR = "$PSScriptRoot\.cache\claude-tmp"
$env:npm_config_cache = "$PSScriptRoot\.cache\npm"
$stamp = Get-Date -Format "yyyy-MM-dd_HHmm"
$tools = "Read,Write,Edit,Glob,Grep,Bash(.venv/Scripts/python:*),Bash(.venv/Scripts/python *),mcp__playwright,mcp__claude_ai_Gmail__search_threads,mcp__claude_ai_Gmail__get_thread,mcp__claude_ai_Gmail__get_message"
# Started by the review page: "Apply to N approved" (all approved jobs) or a row's Apply button (-JobId <id>, that job only).
if ($JobId) {
  $prompt = "Run the APPLY task from CLAUDE.md for ONLY job $JobId (status approved). Do not touch any other job. Upload the tailored resume PDF in jobs/$JobId (the file ending _Resume.pdf). Report one line."
} else {
  $prompt = "Run the APPLY task from CLAUDE.md for every job with status approved. Report one line per job."
}
try {
  New-Item -ItemType File -Force output\apply.lock | Out-Null
  claude -p $prompt --mcp-config .mcp.json --allowedTools $tools --permission-mode acceptEdits *>> "logs\apply_$stamp.log"
} finally {
  Remove-Item output\apply.lock -ErrorAction SilentlyContinue
  .\.venv\Scripts\python pipeline\tracker.py *>> "logs\apply_$stamp.log"
}
