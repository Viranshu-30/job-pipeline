"""Job tracker: one row per saved job, shown as a web table (/tracker) and as D:\\job-pipeline\\Job_Tracker.xlsx.

python pipeline/tracker.py   -> rewrites Job_Tracker.xlsx from the jobs/ folder
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JOBS = ROOT / "jobs"
XLSX = ROOT / "Job_Tracker.xlsx"
COLS = ["Saved", "Company", "Title", "Location", "Status", "Applied at", "Fit", "ATS", "Apply via", "Job link", "Resume", "Note", "Outcome", "Outcome date", "Email", "Filled form", "Answers to paste"]
LABEL = {"new": "Tailoring", "tailored": "Ready", "ready_to_submit": "SUBMIT YOURSELF", "needs_input": "Needs input",
         "blocked": "Blocked", "approved": "Queued", "applying": "Applying", "applied": "Applied", "skipped": "Skipped"}
FILL = {"SUBMIT YOURSELF": "FFC000", "Applied": "C6EFCE", "Ready": "DDEBF7", "Queued": "FFF2CC", "Applying": "FFF2CC",
        "Blocked": "F8CBAD", "Needs input": "F8CBAD", "Skipped": "E7E6E6", "Tailoring": "F2F2F2"}


def _load(p):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _location(j):
    loc = j.get("location")
    if not loc:
        lines = (j.get("header_text") or "").split("\n")
        loc = lines[2] if len(lines) > 2 else ""
    return loc.split(" · ")[0].strip()


def rows():
    out = []
    for f in JOBS.glob("*/job.json"):
        j, d = _load(f), f.parent
        t, a = _load(d / "tailor.json"), _load(d / "ats.json")
        resume = next(d.glob("*_Resume.pdf"), d / "resume.pdf")
        out.append({
            "id": j.get("id", d.name), "saved": (j.get("fetched_at") or "")[:10],
            "company": j.get("company", ""), "title": j.get("title", ""), "location": _location(j),
            "status": j.get("status", ""), "label": LABEL.get(j.get("status", ""), j.get("status", "")),
            "applied_at": (j.get("applied_at") or "").replace("T", " ")[:16],
            "fit": t.get("fit_score"), "ats": a.get("score"), "apply_type": j.get("apply_type", ""),
            "url": j.get("url", ""), "resume": str(resume) if resume.exists() else "",
            "note": j.get("note") or j.get("blocked_reason", ""),
            "outcome": j.get("outcome", ""), "outcome_at": j.get("outcome_at", ""), "outcome_url": j.get("outcome_url", ""),
            "source": (j.get("source") or "linkedin").split(":")[0], "apply_url": j.get("apply_url", ""),
            "form_url": j.get("form_url") or (j.get("apply_url", "") if j.get("status") == "ready_to_submit" else ""),
            "answers": str(d / "answers_sheet.md") if (d / "answers_sheet.md").exists() else "",
        })
    # applied first (most recent on top), then everything else newest-saved first
    out.sort(key=lambda r: r["applied_at"] if r["status"] == "applied" else r["saved"], reverse=True)
    out.sort(key=lambda r: r["status"] != "applied")  # stable: applied group first
    out.sort(key=lambda r: r["status"] != "ready_to_submit")  # jobs waiting for the user's Submit go on top
    return out


OUT_LABEL = {"rejected": "Rejected", "interview": "Interview", "action_needed": "Action needed", "received": "Received", "offer": "Offer"}
OUT_FILL = {"rejected": "F8CBAD", "interview": "C6EFCE", "action_needed": "FFEB9C", "offer": "92D050"}


def _head(ws, cols):
    from openpyxl.styles import Alignment, Font, PatternFill
    ws.append(cols)
    for c in ws[ws.max_row]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F4E78"); c.alignment = Alignment(vertical="center")


def connections_sheet(wb):
    """every LinkedIn connection request: who, where, accepted or not, and the follow-up draft for the user to send"""
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    sp = ROOT / "output" / "outreach" / "sent.json"
    sent = json.loads(sp.read_bytes().decode("utf-8", "replace")) if sp.exists() else []
    ws = wb.create_sheet("Connections")
    _head(ws, ["Sent", "Company", "Name", "Their title", "Type", "Request", "Accepted on", "My application", "Application status", "What to do", "Message sent", "Draft message (copy, paste, send)", "Profile"])
    apps = {}
    for r in rows():
        if r["status"] == "applied":
            k = r["company"].lower(); prev = apps.get(k)
            st = OUT_LABEL.get(r["outcome"], "") or "Applied, no reply yet"
            apps[k] = (r["title"] + (" + more" if prev else ""), "Rejected" if (prev and prev[1] == "Rejected" and r["outcome"] == "rejected") or (not prev and r["outcome"] == "rejected") else (st if not prev or prev[1] == "Rejected" else prev[1]))
    link = Font(color="0563C1", underline="single")
    for x in sorted(sent, key=lambda x: (not x.get("accepted"), bool(x.get("followup_sent")), x.get("company", ""))):
        st = "Accepted" if x.get("accepted") else "Pending"
        role, ast = apps.get((x.get("company") or "").lower(), ("", "Not applied"))
        if ast == "Rejected": todo = "Rejected: do not ask about the role (advice only, or skip)"
        elif not x.get("accepted"): todo = "Wait for them to accept"
        elif x.get("followup_sent"): todo = "Done, wait for a reply"
        else: todo = "SEND the draft message"
        ws.append([str(x.get("sent_at", ""))[:16].replace("T", " "), x.get("company", ""), x.get("name", ""), x.get("title", ""), x.get("type", ""), st,
                   str(x.get("accepted_at", ""))[:16].replace("T", " "), role, ast, todo, "Yes" if x.get("followup_sent") else ("No" if x.get("accepted") else ""),
                   x.get("draft", ""), "Open" if x.get("profile_url") else ""])
        i = ws.max_row
        if x.get("profile_url"): ws.cell(i, 13).hyperlink, ws.cell(i, 13).font = x["profile_url"], link
        ws.cell(i, 6).fill = PatternFill("solid", fgColor="C6EFCE" if st == "Accepted" else "F2F2F2")
        ws.cell(i, 9).fill = PatternFill("solid", fgColor={"Rejected": "F8CBAD", "Interview": "C6EFCE", "Action needed": "FFEB9C"}.get(ast, "FFFFFF"))
        if todo.startswith("SEND"): ws.cell(i, 10).fill = PatternFill("solid", fgColor="FFEB9C"); ws.cell(i, 10).font = Font(bold=True)
        ws.cell(i, 12).alignment = Alignment(wrap_text=True, vertical="top")
    for k, w in enumerate([16, 20, 24, 36, 10, 10, 16, 34, 20, 34, 9, 70, 9], 1): ws.column_dimensions[get_column_letter(k)].width = w
    ws.freeze_panes = "A2"; ws.auto_filter.ref = ws.dimensions


def insights_sheet(wb):
    """what is and is not working: outcomes by fit band, source, application system and role type; connection acceptance by type"""
    import re
    from collections import defaultdict
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter
    ws = wb.create_sheet("Insights")
    applied = [r for r in rows() if r["status"] == "applied"]

    def system(u):
        u = (u or "").lower()
        for k in ("greenhouse", "ashby", "lever", "workday", "icims", "taleo", "rippling", "dover", "workable", "linkedin"):
            if k in u: return k
        return "other"

    def role(t):
        t = t.lower()
        for k, v in (("forward deployed", "Forward deployed"), ("new grad", "New grad / early career"), ("early career", "New grad / early career"),
                     ("machine learning", "ML engineer"), ("ml ", "ML engineer"), ("ai engineer", "AI engineer"), ("applied ai", "AI engineer"),
                     ("data", "Data"), ("full stack", "Full stack"), ("software engineer", "Software engineer")):
            if k in t: return v
        return "Other"

    def band(f):
        return "no score" if f is None else ("90+" if f >= 90 else "80-89" if f >= 80 else "70-79" if f >= 70 else "under 70")

    def table(title, keyf):
        g = defaultdict(lambda: {"n": 0, "rej": 0, "pos": 0, "none": 0})
        for r in applied:
            k = keyf(r); g[k]["n"] += 1
            if r["outcome"] == "rejected": g[k]["rej"] += 1
            elif r["outcome"] in ("interview", "action_needed", "offer"): g[k]["pos"] += 1
            else: g[k]["none"] += 1
        ws.append([]); ws.append([title]); ws.cell(ws.max_row, 1).font = Font(bold=True, size=12)
        _head(ws, ["Group", "Applied", "Rejected", "Interview / next step", "No reply yet", "Rejection rate"])
        for k, v in sorted(g.items(), key=lambda kv: -kv[1]["n"]):
            ws.append([k, v["n"], v["rej"], v["pos"], v["none"], f"{round(100 * v['rej'] / v['n'])}%" if v["n"] else ""])

    ws.append(["What is and is not working (refreshed with the tracker; replies only count once an email arrives)"]); ws.cell(1, 1).font = Font(bold=True, size=13)
    table("By fit score", lambda r: band(r["fit"]))
    table("By role type", lambda r: role(r["title"]))
    table("By application system", lambda r: system(r["apply_url"]))
    table("By where the job was found", lambda r: r["source"])
    sp = ROOT / "output" / "outreach" / "sent.json"
    sent = json.loads(sp.read_bytes().decode("utf-8", "replace")) if sp.exists() else []
    g = defaultdict(lambda: [0, 0])
    for x in sent: g[x.get("type", "?")][0] += 1; g[x.get("type", "?")][1] += 1 if x.get("accepted") else 0
    ws.append([]); ws.append(["LinkedIn connection requests by type"]); ws.cell(ws.max_row, 1).font = Font(bold=True, size=12)
    _head(ws, ["Type", "Sent", "Accepted", "Acceptance rate"])
    for k, (n, a) in sorted(g.items(), key=lambda kv: -kv[1][0]): ws.append([k, n, a, f"{round(100 * a / n)}%" if n else ""])
    for k, w in enumerate([34, 10, 10, 20, 13, 15], 1): ws.column_dimensions[get_column_letter(k)].width = w


def write_xlsx():
    """Rewrite the spreadsheet. Returns True, or False if Excel has the file open."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Applications"
    ws.append(COLS)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E78")
        c.alignment = Alignment(vertical="center")
    link = Font(color="0563C1", underline="single")
    for r in rows():
        ws.append([r["saved"], r["company"], r["title"], r["location"], r["label"], r["applied_at"],
                   r["fit"], r["ats"], r["apply_type"].replace("_", " "), "Open" if r["url"] else "",
                   "Open" if r["resume"] else "", r["note"], OUT_LABEL.get(r["outcome"], r["outcome"]), r["outcome_at"],
                   "Open" if r["outcome_url"] else "", "Open form" if r["form_url"] else "", "Open answers" if r["answers"] else ""])
        i = ws.max_row
        if r["url"]:
            ws.cell(i, 10).hyperlink, ws.cell(i, 10).font = r["url"], link
        if r["resume"]:
            ws.cell(i, 11).hyperlink, ws.cell(i, 11).font = r["resume"], link
        if r["form_url"]:
            ws.cell(i, 16).hyperlink, ws.cell(i, 16).font = r["form_url"], link
        if r["answers"]:
            ws.cell(i, 17).hyperlink, ws.cell(i, 17).font = r["answers"], link
        if r["outcome_url"]:
            ws.cell(i, 15).hyperlink, ws.cell(i, 15).font = r["outcome_url"], link
        if r["outcome"] in OUT_FILL:
            ws.cell(i, 13).fill = PatternFill("solid", fgColor=OUT_FILL[r["outcome"]])
        if r["label"] in FILL:
            ws.cell(i, 5).fill = PatternFill("solid", fgColor=FILL[r["label"]])
    for k, w in enumerate([11, 22, 42, 20, 16, 17, 6, 6, 12, 9, 9, 50, 16, 12, 8, 11, 13], 1):
        ws.column_dimensions[get_column_letter(k)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    connections_sheet(wb)
    insights_sheet(wb)
    try:
        wb.save(XLSX)
        return True
    except PermissionError:  # open in Excel: it will refresh on the next change
        return False


if __name__ == "__main__":
    print("written" if write_xlsx() else "Job_Tracker.xlsx is open in Excel; close it and rerun")
