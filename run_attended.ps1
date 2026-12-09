# The user is at the PC: fill several approved jobs, each in its own tab, and leave them open for the user to Submit.
# Usage: .\run_attended.ps1 -Ids "id1,id2,id3" [-Minutes 45]
param([string]$Ids, [int]$Minutes = 45)
Set-Location $PSScriptRoot
$env:PLAYWRIGHT_BROWSERS_PATH = "$PSScriptRoot\.browsers"; $env:CLAUDE_CODE_TMPDIR = "$PSScriptRoot\.cache\claude-tmp"
$env:TEMP = "$PSScriptRoot\.cache\tmp"; $env:TMP = $env:TEMP
$stamp = Get-Date -Format "yyyy-MM-dd_HHmm"
$tools = "Read,Write,Edit,Glob,Grep,Bash(.venv/Scripts/python:*),Bash(.venv/Scripts/python *),mcp__playwright"
foreach ($id in $Ids.Split(",")) {
  & .\.venv\Scripts\python -c "import json,sys;f='jobs/'+sys.argv[1]+'/job.json';j=json.load(open(f,encoding='utf-8'));j['status']='approved';j.pop('blocked_reason',None);json.dump(j,open(f,'w',encoding='utf-8'),indent=2,ensure_ascii=False)" $id.Trim()
}
Set-Content data\human_present.txt yes
New-Item -ItemType File -Force output\apply.lock | Out-Null
try {
  $p = "ATTENDED mode: the user is at the PC. Run the APPLY task from CLAUDE.md for ONLY these jobs, in this order: $Ids. Follow the NEVER CLICK THE FINAL SUBMIT rule and its ATTENDED mode: each job in its own new tab, filled and left open, answers_sheet.md written, status ready_to_submit. Leave any CAPTCHA for the user in that tab. After the last job, watch the tabs for up to $Minutes minutes and mark a job applied (with confirmation.png) when its tab shows a confirmation page. Report one line per job."
  claude -p $p --mcp-config .mcp.json --allowedTools $tools --permission-mode acceptEdits *>> "logs\attended_$stamp.log"
} finally {
  Set-Content data\human_present.txt no
  Remove-Item output\apply.lock -ErrorAction SilentlyContinue
  & .\.venv\Scripts\python pipeline\tracker.py
}
