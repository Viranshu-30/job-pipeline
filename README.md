# Job Pipeline

Turns your LinkedIn **Saved Jobs** into tailored one-page ATS resumes and (optionally) submitted applications, using
[Claude Code](https://claude.com/claude-code) in headless mode and a real browser. It was built for one person's job search
and is shared as a starting point. Read the **Safety and responsibility** section before you run it for real.

## What it does

```
LinkedIn Saved Jobs ──► fetch ──► tailor ──► review ──► apply ──► tracker
   (Playwright)        job.json   resume.pdf  approve/skip  headless Claude   Job_Tracker.xlsx
                                  (fact-checked)            + Playwright MCP
```

1. **Fetch** (`pipeline/fetch_saved.py`): reads your Saved Jobs and writes `jobs/<id>/job.json`.
2. **Tailor** (Claude Code, rules in `CLAUDE.md`): extracts the job's requirements first, then builds a one-page resume from
   `data/master_profile.json` only. `pipeline/render.py` renders the PDF and enforces: one page, fixed font, at least 95 percent
   page fill, an ATS score, keyword coverage, and a **fact check** that rejects any number, skill or title that is not in your profile.
3. **Review** (`pipeline/review_server.py`): a local page to approve or skip each job and answer open questions.
4. **Apply** (Claude Code + Playwright MCP): fills the employer's form from `data/answers.json`, uploads the resume, writes essays
   from your profile facts, and stops (marks the job `blocked`) when it meets a CAPTCHA, an unknown question, a test, or a request for
   SSN or payment details. It never guesses.
5. **Track** (`pipeline/tracker.py`): writes `Job_Tracker.xlsx`.
6. **Idle-time runner** (`run_auto.ps1`): fetch, tailor, auto-approve jobs that pass `pipeline/align_check.py`, then apply, only when
   you are not using the machine or Claude, and it backs off when your usage limit is hit.
7. **Optional outreach** (`run_outreach.ps1`): sends plain LinkedIn connection requests (no notes) to a recruiter, a manager and an
   engineer at companies you applied to, and later drafts follow-up messages **for you to send yourself**.

## Requirements

- Windows 10 or 11 (PowerShell runners, Windows Credential Manager for portal passwords, Task Scheduler).
- Python 3.10+, Node.js (for `npx @playwright/mcp`), Google Chrome.
- The [Claude Code CLI](https://claude.com/claude-code) (`claude` on your PATH), signed in.
- Optional: a Gmail connector in Claude Code, **read-only**, so the agent can read account-verification emails.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.browsers"; .\.venv\Scripts\python -m playwright install chromium

Copy-Item data\answers.example.json data\answers.json                  # then fill in TRUE answers
Copy-Item data\master_profile.example.json data\master_profile.json    # then fill in your real history
Copy-Item .mcp.example.json .mcp.json

.\.venv\Scripts\python pipeline\browser.py    # log in to LinkedIn in the window that opens, then close it
```

`data/apply_mode.txt` ships as `dry`: the agent fills every form and stops before Submit, leaving `jobs/<id>/prefill.md` so you can
check what it would have sent. Switch it to `live` only after you have checked several dry runs.

## Everyday use

| Command | What it does |
| --- | --- |
| `.\run_fetch_tailor.ps1` | fetch new saves and tailor a resume for each |
| `.\.venv\Scripts\python pipeline\review_server.py --open` | open the review page |
| `.\run_apply.ps1` or `.\run_apply.ps1 -JobId <id>` | apply to approved jobs, or one job |
| `.\run_auto.ps1` | the idle-time runner (add `-Dry` to see what it would do, `-IgnoreGuard` to run now) |
| `.\run_outreach.ps1 -Companies "Acme"` | LinkedIn connection requests for that company |
| `.\run_outreach.ps1 -Check` | read-only: find accepted requests and draft follow-ups |

To run it unattended, schedule `run_auto.ps1` (every 20 minutes is fine, it skips itself when busy):

```powershell
schtasks /Create /TN JobPipeline-Auto /SC MINUTE /MO 20 /TR "powershell -ExecutionPolicy Bypass -WindowStyle Hidden -File C:\path\to\run_auto.ps1"
```

## Files

| Path | Purpose |
| --- | --- |
| `CLAUDE.md` | the rules the headless agent follows (tailor, apply, outreach). Edit it to match your preferences. |
| `data/answers.json` | your standard form answers (git-ignored; start from the example) |
| `data/master_profile.json` | the only source of truth for resume content (git-ignored; start from the example) |
| `pipeline/` | fetching, rendering, fact and ATS checks, review server, tracker, credentials, runner helpers |
| `templates/` | the one-page resume template and Lato fonts |
| `.claude/settings.json` | permission rules for the agent (allow list, and a deny list that blocks sending email) |
| `jobs/`, `output/`, `logs/` | generated at run time (git-ignored) |

## Safety and responsibility

- **Truth rule.** Resumes and essays may only use facts in your profile. `render.py` fails the build when a number, skill or title is not
  there. You are still responsible for what is sent in your name: keep dry mode on until you trust the answers.
- **It never solves CAPTCHAs** and stops on anything it cannot answer from your files. `data/human_present.txt` set to `yes` lets it wait
  while you solve a CAPTCHA by hand.
- **Work authorization and legal questions** (sponsorship, citizenship, export control, non-competes) are answered only from
  `answers.json`. Fill them in truthfully. Employers verify them, and a false answer can cost you an offer.
- **Passwords** for job portals are generated per site and stored in Windows Credential Manager, never in files.
  `data/accounts.json` holds usernames only.
- **Email is read-only.** The agent may search and read verification emails; sending, replying, forwarding and deleting are denied in
  `.claude/settings.json`.
- **LinkedIn and employer sites forbid some automation.** Automated connection requests and form filling can get an account restricted
  or banned. The outreach feature is opt-in, sends nothing but plain connection requests, and stops at any warning. Use it at your own risk.
- **Never share** `.chrome-profile/` (it holds your logged-in sessions), `data/`, `jobs/` or `output/`. They are git-ignored for a reason.
- Not affiliated with or endorsed by LinkedIn, Anthropic or any employer.

## License

No license is set yet. Choose one (for example MIT) before publishing. The bundled Lato fonts are licensed under the SIL Open Font
License 1.1 (see https://openfontlicense.org).
