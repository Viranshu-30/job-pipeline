"""Build output/To_Submit.html: one phone-friendly page with every job waiting for the user's Submit (status ready_to_submit).
For each job: the form link, the resume PDF (embedded, tap to download), and every answer from answers_sheet.md with a Copy button.

python pipeline/submit_page.py   -> prints the path and how many jobs are on it
"""
import base64, html, json, re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output" / "To_Submit.html"


def blocks(md):
    """split the answers sheet into copyable pieces: one per question/answer or paragraph"""
    parts = [b.strip() for b in re.split(r"\n\s*\n|\n(?=\s*(?:[-*]|\d+\.)\s)", md) if b.strip()]
    out = []
    for b in parts:
        m = re.match(r"^\s*(?:[-*]|\d+\.)?\s*\**(.+?)\**\s*[:?]\**\s*\n?\s*(.+)$", b, re.S)
        if m and len(m.group(1)) < 220 and not b.lstrip().startswith("#"):
            out.append((m.group(1).strip(" *"), m.group(2).strip()))
        else:
            out.append(("", b))
    return out


def card(j, d):
    sheet = (d / "answers_sheet.md").read_text(encoding="utf-8") if (d / "answers_sheet.md").exists() else ""
    pdf = next(d.glob("*_Resume.pdf"), d / "resume.pdf")
    res = ""
    if pdf.exists():
        b64 = base64.b64encode(pdf.read_bytes()).decode()
        res = f'<a class="btn" download="Resume.pdf" href="data:application/pdf;base64,{b64}">Download resume for {html.escape(j["company"])}</a>'
    url = j.get("form_url") or j.get("apply_url") or j.get("url", "")
    rows = []
    for q, a in blocks(sheet):
        if q.lower().startswith(("form url", "site", "resume", "login")) or a.startswith("http"):
            continue
        qa = f'<div class="q">{html.escape(q)}</div>' if q else ""
        rows.append(f'<div class="item">{qa}<textarea readonly rows="{min(12, 1 + len(a) // 38)}">{html.escape(a)}</textarea>'
                    f'<button onclick="cp(this)">Copy</button></div>')
    note = html.escape(j.get("note", "")[-160:]) if "CAPTCHA" in j.get("note", "") else ""
    saved = '<span class="tag">Draft saved in your account: sign in and submit</span>' if j.get("draft_saved") else ""
    return f'''<section><h2>{html.escape(j["company"])}</h2><div class="t">{html.escape(j["title"])}</div>{saved}
<a class="btn go" href="{html.escape(url)}" target="_blank">Open application</a>{res}
{f'<div class="warn">{note}</div>' if note else ''}
<details><summary>Answers to paste ({len(rows)})</summary>{''.join(rows) or '<p>No answers sheet yet.</p>'}</details></section>'''


def build():
    jobs = []
    for f in sorted((ROOT / "jobs").glob("*/job.json")):
        j = json.loads(f.read_text(encoding="utf-8"))
        if j.get("status") == "ready_to_submit": jobs.append((j.get("filled_at", ""), j, f.parent))
    jobs.sort(key=lambda x: x[0], reverse=True)
    body = "".join(card(j, d) for _, j, d in jobs) or "<p>Nothing waiting for you right now.</p>"
    OUT.write_text(f'''<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Applications to submit</title><style>
body{{font:16px -apple-system,Segoe UI,Roboto,sans-serif;margin:0;padding:12px;background:#f4f5f7;color:#1d1d1f}}
h1{{font-size:20px;margin:4px 0 12px}} section{{background:#fff;border-radius:12px;padding:14px;margin:0 0 14px;box-shadow:0 1px 3px #0002}}
h2{{font-size:18px;margin:0}} .t{{color:#555;margin:2px 0 10px}} .btn{{display:block;text-align:center;padding:12px;border-radius:9px;margin:8px 0;
background:#e8eefc;color:#1a4fd6;text-decoration:none;font-weight:600}} .go{{background:#1a4fd6;color:#fff}}
.item{{margin:10px 0;border-top:1px solid #eee;padding-top:8px}} .q{{font-weight:600;font-size:14px;margin-bottom:4px}}
textarea{{width:100%;box-sizing:border-box;font:14px inherit;border:1px solid #ddd;border-radius:6px;padding:6px}}
button{{margin-top:4px;padding:7px 14px;border:0;border-radius:6px;background:#1d1d1f;color:#fff}} summary{{font-weight:600;padding:6px 0}}
.tag{{display:inline-block;background:#e3f6e8;color:#196c2e;border-radius:6px;padding:3px 8px;font-size:13px}} .warn{{color:#a15c00;font-size:14px}}
</style></head><body><h1>{len(jobs)} applications to submit</h1><p style="color:#666;margin-top:-6px">Updated {datetime.now():%b %d, %I:%M %p}. Open the application, upload the resume, paste the answers, press Submit, then tell Claude "submitted".</p>
{body}<script>function cp(b){{const t=b.previousElementSibling;t.select();t.setSelectionRange(0,99999);
(navigator.clipboard?navigator.clipboard.writeText(t.value):Promise.reject()).then(()=>{{b.textContent='Copied'}}).catch(()=>{{document.execCommand('copy');b.textContent='Copied'}});
setTimeout(()=>b.textContent='Copy',1500)}}</script></body></html>''', encoding="utf-8")
    print(f"{OUT} ({len(jobs)} jobs)")


if __name__ == "__main__":
    build()
