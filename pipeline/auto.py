"""Helpers for the idle-time runner (run_auto.ps1). Subcommands print one JSON line.
  guard           -> {"go": bool, "reason": str}   (is it OK to start work right now?)
  next            -> {"id": str|None}              (next approved job; none if daily cap reached)
  limit <log>     -> sets the cooldown if the log says the usage limit was hit
  record <id> <status-before>  -> appends to the runner's own run log (used for the daily cap)
  report          -> writes output/night_report.md
"""
import ctypes, json, os, re, subprocess, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
COOLDOWN = OUT / "limit_until.txt"
RUNLOG = OUT / "auto_runs.jsonl"
CLAUDE_PROJECTS = Path.home() / ".claude" / "projects"
OWN_PROJECT = "D--job-pipeline"          # the automation's own headless runs; everything else is the user
USER_QUIET_MIN = 10                      # minutes without chat activity before the runner may start
INPUT_IDLE_MIN = 3                       # minutes without keyboard/mouse (a headed browser would steal focus)
DAILY_CAP = 10**6   # no daily cap (user decision 2026-12-02)
MIN_FREE_MB = 600

def out(**k): print(json.dumps(k))

def input_idle_min():
    class LII(ctypes.Structure): _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
    li = LII(); li.cbSize = ctypes.sizeof(LII)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li))
    return (ctypes.windll.kernel32.GetTickCount() - li.dwTime) / 60000.0

def free_mb():
    class MS(ctypes.Structure): _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong), ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
    m = MS(); m.dwLength = ctypes.sizeof(MS); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.ullAvailPhys / 1048576

def user_chat_age_min():
    """minutes since the newest transcript write in any project that is NOT the automation's own"""
    newest = 0
    for d in CLAUDE_PROJECTS.glob("*/"):
        if d.name == OWN_PROJECT: continue
        for f in d.glob("*.jsonl"): newest = max(newest, f.stat().st_mtime)
    return (time.time() - newest) / 60 if newest else 1e9

def jobs():
    for f in sorted((ROOT / "jobs").glob("*/job.json")):
        yield f, json.loads(f.read_text(encoding="utf-8"))

def today_runs():
    if not RUNLOG.exists(): return 0
    day = datetime.now().strftime("%Y-%m-%d")
    return sum(1 for l in RUNLOG.read_text(encoding="utf-8").splitlines() if l.strip() and json.loads(l)["ts"].startswith(day))

def guard():
    if COOLDOWN.exists():
        try:
            until = datetime.fromisoformat(COOLDOWN.read_text().strip())
            if datetime.now(timezone.utc) < until: return out(go=False, reason=f"usage limit cooldown until {until.astimezone():%H:%M}")
            COOLDOWN.unlink(missing_ok=True)   # expired: remove it so later steps (outreach) do not think the limit is still on
        except Exception: pass
    if (OUT / "apply.lock").exists(): return out(go=False, reason="apply.lock present (an apply run is in progress)")
    if (OUT / "auto.lock").exists():
        try:
            pid = int((OUT / "auto.lock").read_text().strip())
            alive = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
            ignore = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else -1
            if pid != ignore and str(pid) in alive: return out(go=False, reason=f"another auto run is alive (pid {pid})")
        except Exception: pass
    stuck = [j["id"] for _, j in jobs() if j.get("status") == "applying"]
    if stuck: return out(go=False, reason=f"job(s) stuck in 'applying' need a human check: {stuck}")
    age = user_chat_age_min()
    if age < USER_QUIET_MIN: return out(go=False, reason=f"you used Claude {age:.0f} min ago (waiting for {USER_QUIET_MIN} quiet min)")
    idle = input_idle_min()
    if idle < INPUT_IDLE_MIN: return out(go=False, reason=f"PC in use ({idle:.1f} min since last input)")
    if free_mb() < MIN_FREE_MB: return out(go=False, reason=f"low memory ({free_mb():.0f} MB free)")
    out(go=True, reason="idle")

def next_job():
    # User rule 2026-12-08: fill forms ONLY when the user is at the PC (run_attended), never unattended first.
    # Unattended filling was redone in the tabs anyway, so it only wasted tokens.
    return out(id=None, reason="unattended filling off: approved jobs wait for the user's open-tabs session")
    if today_runs() >= DAILY_CAP: return out(id=None, reason=f"daily cap {DAILY_CAP} reached")
    appr = [(j.get("approved_at") or j.get("fetched_at", ""), j["id"]) for _, j in jobs() if j.get("status") == "approved"]
    out(id=sorted(appr)[0][1] if appr else None, reason="queue empty" if not appr else "ok")

PT_RESET = re.compile(r"resets\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm)", re.I)
def limit(logfile):
    p = Path(logfile)
    if not p.exists(): return out(limit=False)
    txt = p.read_bytes().decode("utf-8", "ignore").replace("\x00", "")
    if not re.search(r"hit your .{0,20}limit", txt, re.I): return out(limit=False)
    m = PT_RESET.search(txt); until = datetime.now(timezone.utc) + timedelta(minutes=45)   # fallback if unparsable
    if m:
        try:
            from zoneinfo import ZoneInfo
            pt = ZoneInfo("America/Los_Angeles"); now = datetime.now(pt)
            h = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "pm" else 0)
            t = now.replace(hour=h, minute=int(m.group(2) or 0), second=0, microsecond=0)
            if t <= now: t += timedelta(days=1)
            until = (t + timedelta(minutes=3)).astimezone(timezone.utc)
        except Exception: pass
    OUT.mkdir(exist_ok=True); COOLDOWN.write_text(until.isoformat())
    out(limit=True, until=until.astimezone().strftime("%H:%M"))

def record(jid, note=""):
    OUT.mkdir(exist_ok=True)
    with RUNLOG.open("a", encoding="utf-8") as f: f.write(json.dumps({"ts": datetime.now().isoformat(timespec="seconds"), "job": jid, "note": note}) + "\n")
    out(ok=True)

def report():
    rows = [(j["status"], j["company"], j["title"][:48], (j.get("blocked_reason") or "")[:170], j.get("approved_by", "")) for _, j in jobs()]
    lines = [f"# Auto-apply report ({datetime.now():%Y-%m-%d %H:%M})", ""]
    for s in ("applied", "applying", "approved", "blocked", "needs_input"):
        for r in rows:
            if r[0] == s: lines.append(f"- {s}: {r[1]} | {r[2]}" + (f" | {r[3]}" if r[3] else "") + (f" | by {r[4]}" if r[4] and s == "approved" else ""))
    (OUT / "night_report.md").write_text("\n".join(lines), encoding="utf-8"); out(ok=True)

OUTREACH_DAILY = 10**6      # no daily cap (user decision 2026-12-03); the hard stop on any LinkedIn limit warning still applies
SENT = OUT / "outreach" / "sent.json"
CHECKED = OUT / "outreach" / "last_check.txt"

def _sent():
    return json.loads(SENT.read_text(encoding="utf-8")) if SENT.exists() else []

def _same(a, b):
    a, b = a.lower().strip(" ,."), b.lower().strip(" ,.")
    return a == b or a.startswith(b) or b.startswith(a)

def outreach_next():
    """one applied company that still has fewer than 3 requests, unless today's cap is used"""
    sent = _sent(); day = datetime.now().strftime("%Y-%m-%d")
    today = sum(1 for x in sent if str(x.get("sent_at", "")).startswith(day))
    if today + 3 > OUTREACH_DAILY: return out(company=None, reason=f"{today} requests already sent today (cap {OUTREACH_DAILY})")
    applied = sorted(((j.get("applied_at", ""), j["company"]) for _, j in jobs() if j.get("status") == "applied"), reverse=True)
    skip = (OUT / "outreach" / "skip.txt").read_text(encoding="utf-8").lower() if (OUT / "outreach" / "skip.txt").exists() else ""
    for _, co in applied:
        if co.lower() in skip: continue
        if sum(1 for x in sent if _same(x["company"], co)) < 3: return out(company=co, reason="ok")
    out(company=None, reason="every applied company already has 3 requests")

def check_due():
    pending = [x for x in _sent() if not x.get("accepted") and not x.get("checked_out")]
    if not pending: return out(due=False, reason="no pending requests")
    if CHECKED.exists() and (time.time() - CHECKED.stat().st_mtime) < 8 * 3600: return out(due=False, reason="checked in the last 8 hours")
    out(due=True, pending=len(pending))

def touch_check():
    CHECKED.parent.mkdir(parents=True, exist_ok=True); CHECKED.write_text(datetime.now().isoformat()); out(ok=True)

COMMANDS = {"guard": guard, "next": next_job, "report": report, "outreach_next": outreach_next, "check_due": check_due, "touch_check": touch_check}
if __name__ == "__main__":
    c = sys.argv[1] if len(sys.argv) > 1 else ""
    if c in COMMANDS: COMMANDS[c]()
    elif c == "limit": limit(sys.argv[2])
    elif c == "record": record(sys.argv[2], " ".join(sys.argv[3:]))
    else: out(error="unknown command")
