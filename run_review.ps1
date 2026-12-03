$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
$env:PLAYWRIGHT_BROWSERS_PATH = "$PSScriptRoot\.browsers"
$env:TEMP = "$PSScriptRoot\.cache\tmp"; $env:TMP = $env:TEMP; New-Item -ItemType Directory -Force $env:TEMP | Out-Null
$env:CLAUDE_CODE_TMPDIR = "$PSScriptRoot\.cache\claude-tmp"
$env:npm_config_cache = "$PSScriptRoot\.cache\npm"
$stamp = Get-Date -Format "yyyy-MM-dd_HHmm"
$tools = "Read,Write,Edit,Glob,Grep,Bash(.venv/Scripts/python:*),Bash(.venv/Scripts/python *),mcp__playwright,mcp__claude_ai_Gmail__search_threads,mcp__claude_ai_Gmail__get_thread,mcp__claude_ai_Gmail__get_message"
# 7 PM: final fetch+tailor, then open the review page
& .\run_fetch_tailor.ps1
Start-Process -WindowStyle Minimized .venv\Scripts\python -ArgumentList "pipeline\review_server.py","--open"

