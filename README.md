# Job Pipeline

Turns your LinkedIn **Saved Jobs** (and jobs from company career pages) into tailored one-page ATS resumes and filled
applications, using [Claude Code](https://claude.com/claude-code) in headless mode and a real browser. **It never presses the
final Submit button: you review every application and submit it yourself.** It was built for one person's job search and is
shared as a starting point. Read the **Safety and responsibility** section before you run it for real.

## What it does

```
LinkedIn Saved Jobs ─┐
                     ├─► fetch ─► tailor + score ─► check ─► fill (you at the PC) ─► YOU submit ─► track
Company career pages ┘   job.json  resume.pdf      align     one browser tab per job              Job_Tracker.xlsx
                                   (fact-checked)                                                  + Gmail outcomes
```

1. **Fetch** (`pipeline/fetch_saved.py`): reads every page of your LinkedIn Saved Jobs and writes `jobs/<id>/job.json`.
2. **Discover** (`pipeline/discover.py`, optional): reads public job boards (Greenhouse, Lever, Ashby, Workday feeds, Google
   Careers) for companies you list, keeping early-career software / ML / AI roles posted in the last 7 days.
3. **Tailor** (Claude Code, rules in `CLAUDE.md`): extracts the job's requirements first, scores your fit, then builds a one-page
   resume from `data/master_profile.json` only. Bullets open with **your own action** and end with the result it caused, so a
   recruiter can tell what improved because of your work. `pipeline/render.py` renders the PDF at a fixed 10pt font and enforces
   one page, at least 95 percent page fill, an ATS score, keyword coverage, and a **fact check** that rejects any number, skill or
   title that is not in your profile.
4. **Check** (`pipeline/align_check.py`): approves only jobs that clear a fit score and keyword coverage bar, and holds jobs that
   mention citizenship, clearance or no visa sponsorship for you to decide.
5. **Fill, then you submit** (`run_attended.ps1`): while you are at the PC, the agent fills each approved application in its own
   browser tab (resume upload, form answers from `data/answers.json`, essays written from your profile facts) and **stops before
   Submit**. You check each tab, solve any CAPTCHA and press Submit; the agent records the confirmation page. Every answer is also
   saved to `jobs/<id>/answers_sheet.md`, and `pipeline/submit_page.py` builds a phone-friendly page with links and copy buttons.
6. **Track** (`pipeline/tracker.py`): `Job_Tracker.xlsx` with three sheets:
   - **Applications**: every job, its status, fit, outcome (rejected / interview / received) and links. Jobs waiting for your
     Submit are on top, marked **SUBMIT YOURSELF**.
   - **Connections**: every LinkedIn request, whether it was accepted, that company's application status, what to do next, and
     a ready follow-up message.
   - **Insights**: rejection rates by fit score, role type, application system and source, and acceptance rates by contact type.
7. **Inbox check** (`pipeline/outcomes.py` + the INBOX CHECK task, optional): reads Gmail **read-only** for rejections,
   interview invitations and confirmations, and records them in the tracker.
8. **Outreach** (`run_outreach.ps1`, optional): sends plain LinkedIn connection requests (no notes) to people at companies you
   applied to. `pipeline/connections_scan.py` reads your connections list to find who accepted, and a short, polite follow-up
   with your tailored resume is drafted for each one. You read it first; `pipeline/send_outreach.py` sends it only when you say so.
9. **Idle-time runner** (`run_auto.ps1`): fetch, discover, tailor, check, outreach and the inbox check, only when you are not
   using the machine or Claude, backing off when your usage limit is hit. It does not fill forms; filling happens in
   `run_attended.ps1` while you are there.

## Requirements

- Windows 10 or 11 (PowerShell runners, Windows Credential Manager for portal passwords, Task Scheduler).
- Python 3.10+, Node.js (for `npx @playwright/mcp`), Google Chrome.
- The [Claude Code CLI](https://claude.com/claude-code) (`claude` on your PATH), signed in.
- Optional: a Gmail connector in Claude Code, used **read-only**, for verification emails and the inbox check.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.browsers"; .\.venv\Scripts\python -m playwright install chromium

Copy-Item data\answers.example.json data\answers.json                  # then fill in TRUE answers
Copy-Item data\master_profile.example.json data\master_profile.json    # then fill in your real history
Copy-Item data\companies.example.txt data\companies.txt                # optional: career pages to read
Copy-Item data\workday.example.json data\workday.json                  # optional: Workday feeds to read
Copy-Item .mcp.example.json .mcp.json

.\.venv\Scripts\python pipeline\browser.py    # log in to LinkedIn in the window that opens, then close it
```

## Everyday use

| Command | What it does |
| --- | --- |
| `.\run_auto.ps1 -IgnoreGuard` | fetch new saves, discover, tailor, score and check now (add `-Dry` to see what it would do) |
| `.\run_attended.ps1 -Ids "id1,id2"` | you are at the PC: fill those jobs in tabs and wait for you to submit |
| `.\.venv\Scripts\python pipeline\review_server.py --open` | open the review page to approve or skip jobs |
| `.\.venv\Scripts\python pipeline\tracker.py` | rebuild `Job_Tracker.xlsx` |
| `.\.venv\Scripts\python pipeline\submit_page.py` | rebuild the phone page `output/To_Submit.html` |
| `.\.venv\Scripts\python pipeline\discover.py --write` | read the career pages in `data/companies.txt` and `data/workday.json` |
| `.\run_outreach.ps1 -Companies "Acme"` | LinkedIn connection requests for that company |
| `.\.venv\Scripts\python pipeline\connections_scan.py` | read-only: find accepted connection requests |
| `.\.venv\Scripts\python pipeline\outcomes.py list` | list recorded rejections, interviews and confirmations |

To run it in the background, schedule `run_auto.ps1` (every 20 minutes is fine; it skips itself when you are busy):

```powershell
schtasks /Create /TN JobPipeline-Auto /SC MINUTE /MO 20 /TR "powershell -ExecutionPolicy Bypass -WindowStyle Hidden -File C:\path\to\run_auto.ps1"
```

## Files

| Path | Purpose |
| --- | --- |
| `CLAUDE.md` | the rules the headless agent follows (tailor, apply, outreach, acceptance and inbox checks). Edit it to match your preferences. |
| `data/answers.json` | your standard form answers (git-ignored; start from the example) |
| `data/master_profile.json` | the only source of truth for resume content (git-ignored; start from the example) |
| `data/companies.txt`, `data/workday.json` | career pages for the discover step (git-ignored; start from the examples) |
| `pipeline/` | fetching, discovery, rendering, fact and ATS checks, review server, tracker, outcomes, outreach, credentials, runner helpers |
| `templates/` | the one-page resume template and Lato fonts |
| `.claude/settings.json` | permission rules for the agent (allow list, and a deny list that blocks sending email) |
| `jobs/`, `output/`, `logs/` | generated at run time (git-ignored) |

## Safety and responsibility

- **You submit.** The agent fills forms and stops before the final Submit button. Nothing is sent to an employer until you press it.
- **Truth rule.** Resumes and essays may only use facts in your profile. `render.py` fails the build when a number, skill or title is not
  there. You are still responsible for what is sent in your name: read each tab before you submit.
- **It never solves CAPTCHAs.** It leaves them for you in the tab.
- **Work authorization and legal questions** (sponsorship, citizenship, export control, non-competes, background checks) are answered only
  from `answers.json`. Fill them in truthfully. Employers verify them, and a false answer can cost you an offer.
- **Passwords** for job portals are generated per site and stored in Windows Credential Manager, never in files.
  `data/accounts.json` holds usernames only.
- **Email is read-only.** The agent may search and read emails; sending, replying, forwarding and deleting are denied in
  `.claude/settings.json`.
- **LinkedIn and employer sites forbid some automation.** Automated connection requests, messages and form filling can get an account
  restricted or banned. Outreach is opt-in, stops at any warning, and messages are sent only after you approve them. Use it at your own risk.
- **Never share** `.chrome-profile/` (it holds your logged-in sessions), `data/`, `jobs/` or `output/`. They are git-ignored for a reason.
- Not affiliated with or endorsed by LinkedIn, Anthropic or any employer.

## License

[MIT](LICENSE). The bundled Lato fonts are licensed under the SIL Open Font License 1.1 (see https://openfontlicense.org).
