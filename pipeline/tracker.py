"""Job tracker: one row per saved job, shown as a web table (/tracker) and as D:\\job-pipeline\\Job_Tracker.xlsx.

python pipeline/tracker.py   -> rewrites Job_Tracker.xlsx from the jobs/ folder
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JOBS = ROOT / "jobs"
XLSX = ROOT / "Job_Tracker.xlsx"
COLS = ["Saved", "Company", "Title", "Location", "Status", "Applied at", "Fit", "ATS", "Apply via", "Job link", "Resume", "Note"]
LABEL = {"new": "Tailoring", "tailored": "Ready", "ready_to_submit": "Ready", "needs_input": "Needs input",
         "blocked": "Blocked", "approved": "Queued", "applying": "Applying", "applied": "Applied", "skipped": "Skipped"}
FILL = {"Applied": "C6EFCE", "Ready": "DDEBF7", "Queued": "FFF2CC", "Applying": "FFF2CC",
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
        })
    # applied first (most recent on top), then everything else newest-saved first
    out.sort(key=lambda r: r["applied_at"] if r["status"] == "applied" else r["saved"], reverse=True)
    out.sort(key=lambda r: r["status"] != "applied")  # stable: applied group first
    return out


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
                   "Open" if r["resume"] else "", r["note"]])
        i = ws.max_row
        if r["url"]:
            ws.cell(i, 10).hyperlink, ws.cell(i, 10).font = r["url"], link
        if r["resume"]:
            ws.cell(i, 11).hyperlink, ws.cell(i, 11).font = r["resume"], link
        if r["label"] in FILL:
            ws.cell(i, 5).fill = PatternFill("solid", fgColor=FILL[r["label"]])
    for k, w in enumerate([11, 22, 42, 20, 13, 17, 6, 6, 12, 9, 9, 50], 1):
        ws.column_dimensions[get_column_letter(k)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    try:
        wb.save(XLSX)
        return True
    except PermissionError:  # open in Excel: it will refresh on the next change
        return False


if __name__ == "__main__":
    print("written" if write_xlsx() else "Job_Tracker.xlsx is open in Excel; close it and rerun")
