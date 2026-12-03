param([string]$Companies="", [switch]$Check)
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
$env:PLAYWRIGHT_BROWSERS_PATH = "$PSScriptRoot\.browsers"
$env:TEMP = "$PSScriptRoot\.cache\tmp"; $env:TMP = $env:TEMP
$env:CLAUDE_CODE_TMPDIR = "$PSScriptRoot\.cache\claude-tmp"
$env:npm_config_cache = "$PSScriptRoot\.cache\npm"
$stamp = Get-Date -Format "yyyy-MM-dd_HHmm"
$tools = "Read,Write,Edit,Glob,Grep,Bash(.venv/Scripts/python:*),Bash(.venv/Scripts/python *),mcp__playwright"
if ($Check) { $prompt = "Run the ACCEPTANCE CHECK task from CLAUDE.md. Read only; send nothing." } else { $prompt = "Run the OUTREACH task from CLAUDE.md for ONLY these companies: $Companies. Send at most 10 connection requests this run, each WITHOUT a note. Report one line per person." }
try {
  New-Item -ItemType File -Force output\apply.lock | Out-Null
  claude -p $prompt --mcp-config .mcp.json --allowedTools $tools --permission-mode acceptEdits *>> "logs\outreach_$stamp.log"
} finally { Remove-Item output\apply.lock -ErrorAction SilentlyContinue }
