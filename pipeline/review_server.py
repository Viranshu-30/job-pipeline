"""Evening review page: http://localhost:8765

Shows every tailored job with its 1-page PDF, fit score, gaps and any questions
the agent could not answer. Approve / Skip per job; "Apply to approved" starts
the apply agent in the background.
"""
import html, json, secrets, subprocess, sys, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tracker

ROOT = Path(__file__).resolve().parent.parent
JOBS = ROOT / "jobs"
PORT = 8765
# Every POST must carry this per-run token: a random web page cannot read it, so it cannot
# make your browser click "Apply" (which submits a real application) on its behalf.
TOKEN = secrets.token_urlsafe(16)
NAV = '<p><a href="/">Review &amp; approve</a> · <a href="/tracker">Applications tracker</a> · <a href="/tracker.xlsx">Download spreadsheet</a></p>'
ORDER = ["needs_input", "ready_to_submit", "tailored", "approved", "applying", "blocked", "applied", "skipped", "new"]


def jobs():
    out = []
    for f in JOBS.glob("*/job.json"):
        j = json.loads(f.read_text(encoding="utf-8"))
        t = f.parent / "tailor.json"
        j["tailor"] = json.loads(t.read_text(encoding="utf-8")) if t.exists() else {}
        a = f.parent / "ats.json"
        j["tailor"]["_ats"] = json.loads(a.read_text(encoding="utf-8")) if a.exists() else {}
        out.append(j)
    return sorted(out, key=lambda j: (ORDER.index(j["status"]) if j["status"] in ORDER else 99, -j["tailor"].get("fit_score", 0)))


def save_status(job_id, status, extra=None):
    f = JOBS / job_id / "job.json"
    j = json.loads(f.read_text(encoding="utf-8"))
    j["status"] = status
    if status == "approved": j["approved_by"] = "user"   # a click on the review page is the user's own decision
    if extra:
        j.setdefault("user_answers", {}).update(extra)
    f.write_text(json.dumps(j, indent=2, ensure_ascii=False), encoding="utf-8")


def busy():
    return (ROOT / "output" / "apply.lock").exists() or any(j["status"] == "applying" for j in jobs())


def msg(text):
    return f"<!doctype html><meta charset=utf-8><body style='font:14px system-ui;margin:24px'><p>{html.escape(text)}</p>{NAV}"


def tracker_page():
    e = html.escape
    rs, is_busy = tracker.rows(), busy()
    count = lambda *s: sum(1 for r in rs if r["status"] in s)
    body = []
    for r in rs:
        st = r["status"]
        if st in ("tailored", "ready_to_submit"):
            ask = json.dumps(f"Submit a REAL application to {r['company']} for {r['title']}?")
            action = (f'<form method="post" action="/apply_one/{r["id"]}" onsubmit="return confirm({e(ask)})">'
                      f'<input type="hidden" name="t" value="{TOKEN}"><button class="go" {"disabled" if is_busy else ""}>Apply</button></form>')
        elif st in ("blocked", "needs_input"):
            action = f'<a href="/#job-{r["id"]}">Needs your input</a>'
        else:
            action = {"applied": "Applied ✓", "applying": "Applying…", "approved": "Queued", "new": "Tailoring…", "skipped": "Skipped"}.get(st, "")
        links = f'<a href="{e(r["url"])}" target="_blank">Job</a>' + (f' · <a href="/pdf/{r["id"]}" target="_blank">Resume</a>' if r["resume"] else "")
        body.append(f'<tr class="{e(r["label"].replace(" ", ""))}"><td>{e(r["saved"])}</td><td>{e(r["company"])}</td><td>{e(r["title"])}</td>'
                    f'<td>{e(r["location"])}</td><td><span class="b">{e(r["label"])}</span></td><td>{e(r["applied_at"])}</td>'
                    f'<td>{r["fit"] if r["fit"] is not None else "–"}</td><td>{r["ats"] if r["ats"] is not None else "–"}</td>'
                    f'<td>{links}</td><td>{action}</td></tr>')
    refresh = '<meta http-equiv="refresh" content="20">' if is_busy else ""
    return f"""<!doctype html><meta charset=utf-8><title>Applications tracker</title>{refresh}
<style>body{{font:13px system-ui;margin:24px}}table{{border-collapse:collapse;width:100%}}th,td{{border-bottom:1px solid #ddd;padding:6px 8px;text-align:left;vertical-align:top}}
th{{background:#1f4e78;color:#fff;position:sticky;top:0}}.b{{padding:2px 8px;border-radius:10px;background:#eee;font-size:12px}}
tr.Applied .b{{background:#c6efce}}tr.Ready .b{{background:#ddebf7}}tr.Blocked .b,tr.Needsinput .b{{background:#f8cbad}}tr.Queued .b,tr.Applying .b{{background:#fff2cc}}
tr.Skipped{{opacity:.5}}button.go{{background:#1a7f37;color:#fff;border:0;border-radius:6px;padding:5px 16px;font-weight:600;cursor:pointer}}button.go:disabled{{background:#aaa;cursor:not-allowed}}</style>
<h1>Applications tracker</h1>{NAV}
<p><b>{count('applied')}</b> applied · <b>{count('tailored', 'ready_to_submit')}</b> ready to apply · <b>{count('blocked', 'needs_input')}</b> need your input · <b>{count('applying', 'approved')}</b> in progress
 {' · <i>an apply run is in progress, buttons are disabled until it finishes</i>' if is_busy else ''}</p>
<p style="color:#555">Also saved as <code>D:\\job-pipeline\\Job_Tracker.xlsx</code>. Apply submits a real application, with a confirmation first.</p>
<table><tr><th>Saved</th><th>Company</th><th>Title</th><th>Location</th><th>Status</th><th>Applied at</th><th>Fit</th><th>ATS</th><th>Links</th><th></th></tr>
{''.join(body) or '<tr><td colspan=10>No jobs yet.</td></tr>'}</table>"""


def page():
    e = html.escape
    rows = []
    for j in jobs():
        t = j["tailor"]
        qs = "".join(f'<label>{e(q)}<br><input name="q::{e(q)}" style="width:100%"></label><br>' for q in t.get("open_questions", []))
        gaps = "".join(f"<li>{e(g)}</li>" for g in t.get("gaps", []))
        pdf = f'<a href="/pdf/{j["id"]}" target="_blank">Resume PDF</a>' if (JOBS / j["id"] / "resume.pdf").exists() else "no PDF yet"
        if (JOBS / j["id"] / "prefill.png").exists():
            pdf += f' · <a href="/png/{j["id"]}" target="_blank">Filled form (dry run)</a>'
        actions = ""
        if j["status"] in ("tailored", "needs_input", "blocked", "skipped", "ready_to_submit"):
            actions = (f'<form method="post" action="/set/{j["id"]}"><input type="hidden" name="t" value="{TOKEN}">{qs}'
                       f'<button name="s" value="approved">Approve</button> <button name="s" value="skipped">Skip</button></form>')
        rows.append(f"""<div class="card {j['status']}" id="job-{j['id']}"><div class="hd"><b>{e(j.get('title',''))}</b> · {e(j.get('company',''))}
          <span class="st">{j['status']}</span><span class="fit">fit {t.get('fit_score','–')}/100 · ATS {t['_ats'].get('score','–')} {t['_ats'].get('grade','')} · keywords {t['_ats'].get('keyword_coverage',{}).get('pct','–')}%</span></div>
          <div>{e(j.get('location') or (j.get('header_text','').split(chr(10)) + ['','',''])[2])} · {j.get('apply_type')} · <a href="{e(j['url'])}" target="_blank">Job post</a> · {pdf}</div>
          <div class="why">{e(t.get('summary',''))}</div>
          {'<div><b>Requirements you may not meet:</b><ul>'+gaps+'</ul></div>' if gaps else ''}
          {'<details><summary>Job requirements vs your profile</summary><table>'+''.join(f"<tr><td>{e(r.get('importance',''))}</td><td>{e(r.get('requirement',''))}</td><td>{e(r.get('match','?'))}</td></tr>" for r in t.get('requirements',[]))+'</table></details>' if t.get('requirements') else ''}
          {'<div class="err"><b>Blocked:</b> '+e(j.get('blocked_reason',''))+'</div>' if j['status']=='blocked' else ''}
          {'<details><summary>Form answers it will submit</summary><pre style="white-space:pre-wrap">'+e((JOBS / j['id'] / 'prefill.md').read_text(encoding='utf-8'))+'</pre></details>' if (JOBS / j['id'] / 'prefill.md').exists() else ''}
          {actions}</div>""")
    n_appr = sum(1 for j in jobs() if j["status"] == "approved")
    return f"""<!doctype html><meta charset=utf-8><title>Job review</title>
<style>body{{font:14px system-ui;max-width:900px;margin:24px auto;padding:0 16px}}.card{{border:1px solid #ccc;border-radius:8px;padding:12px;margin:10px 0}}
.hd{{display:flex;gap:10px;align-items:baseline}}.st{{margin-left:auto;font-size:12px;padding:2px 8px;border-radius:10px;background:#eee}}
.fit{{font-size:12px;color:#555}}.approved{{border-color:#2a7}}.applied{{opacity:.6}}.skipped{{opacity:.4}}.needs_input,.blocked{{border-color:#d80}}
.why{{color:#333;margin:6px 0}}.err{{color:#a40}}button{{padding:4px 12px}}label{{display:block;margin:4px 0}}</style>
<h1>Today's applications</h1>{NAV}
<form method="post" action="/apply"><input type="hidden" name="t" value="{TOKEN}"><button style="font-size:16px;padding:8px 18px" {'disabled' if not n_appr else ''}>Apply to {n_appr} approved job(s)</button></form>
{''.join(rows) or '<p>No jobs yet.</p>'}"""


class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="text/html; charset=utf-8"):
        self.send_response(code); self.send_header("Content-Type", ctype); self.end_headers()
        self.wfile.write(body if isinstance(body, bytes) else body.encode())

    def do_GET(self):
        p = urlparse(self.path).path
        if p.startswith("/pdf/"):
            f = JOBS / Path(p[5:]).name / "resume.pdf"
            return self._send(200, f.read_bytes(), "application/pdf") if f.exists() else self._send(404, "no pdf")
        if p.startswith("/png/"):
            f = JOBS / Path(p[5:]).name / "prefill.png"
            return self._send(200, f.read_bytes(), "image/png") if f.exists() else self._send(404, "none")
        if p == "/tracker":
            tracker.write_xlsx()
            return self._send(200, tracker_page())
        if p == "/tracker.xlsx":
            if not tracker.write_xlsx() and not tracker.XLSX.exists():
                return self._send(500, msg("Could not create the spreadsheet."))
            self.send_response(200)
            self.send_header("Content-Type", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            self.send_header("Content-Disposition", 'attachment; filename="Job_Tracker.xlsx"')
            self.end_headers()
            return self.wfile.write(tracker.XLSX.read_bytes())
        self._send(200, page())

    def do_POST(self):
        form = parse_qs(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode())
        p = urlparse(self.path).path
        if self.headers.get("Host", "") not in (f"localhost:{PORT}", f"127.0.0.1:{PORT}") or form.get("t", [""])[0] != TOKEN:
            return self._send(403, msg("Refused: this request did not come from the review page. Reload the page and try again."))
        back = "/"
        if p.startswith("/set/"):
            answers = {k[3:]: v[0] for k, v in form.items() if k.startswith("q::") and v[0].strip()}
            save_status(Path(p[5:]).name, form.get("s", ["tailored"])[0], answers)
        elif p == "/apply":
            if busy():  # never start a second apply run: duplicate submits / profile lock
                return self._send(409, msg("An apply run is already in progress."))
            (ROOT / "output" / "apply.lock").write_text("started by review page")
            subprocess.Popen(["powershell", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "run_apply.ps1")],
                             creationflags=subprocess.CREATE_NEW_CONSOLE)
        elif p.startswith("/apply_one/"):
            back, jid = "/tracker", Path(p[11:]).name
            all_jobs = jobs()
            job = next((j for j in all_jobs if j["id"] == jid), None)
            if not job or job["status"] not in ("tailored", "ready_to_submit"):
                return self._send(400, msg("This job is not ready to apply to (it must be tailored and not already applied)."))
            if busy():
                return self._send(409, msg("An apply run is already in progress."))
            dup = next((j for j in all_jobs if j["status"] == "applied" and j["id"] != jid and (
                (job.get("apply_url") and j.get("apply_url") == job.get("apply_url")) or
                (j.get("company"), j.get("title")) == (job.get("company"), job.get("title")))), None)
            if dup:
                return self._send(409, msg(f"You already applied to this role (job {dup['id']}); not applying twice."))
            save_status(jid, "approved")
            (ROOT / "output" / "apply.lock").write_text(f"started for {jid}")
            subprocess.Popen(["powershell", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "run_apply.ps1"), "-JobId", jid],
                             creationflags=subprocess.CREATE_NEW_CONSOLE)
        tracker.write_xlsx()
        self.send_response(303); self.send_header("Location", back); self.end_headers()

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    if "--open" in sys.argv:
        webbrowser.open(f"http://localhost:{PORT}")
    srv.serve_forever()
