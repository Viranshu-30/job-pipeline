# NEVER CLICK THE FINAL SUBMIT
In every APPLY run: fill the whole application (resume upload, every answer, every essay) but STOP before the final
Submit / Send application button. Never click it. This overrides every other instruction in this file about submitting.
Then, for that job:
- On account-based sites (Workday, iCIMS, Taleo, SuccessFactors, Oracle): use "Save" / "Save and continue later" / "Save draft"
  if the site has it, so the draft stays in the user's account. Record `draft_saved: true`.
- Write `jobs/<id>/answers_sheet.md`: the form URL, the site and login username (never passwords), which resume file to upload
  (full path), then EVERY question on the form with the exact answer you entered, in page order, essays in full, so the user can
  copy and paste them. No dashes in essays.
- Save a screenshot of the filled form as `jobs/<id>/filled.png` (full page if possible).
- Set job.json: `status` = `ready_to_submit`, `form_url` = the form's URL, `filled_at` = now. Report one line.
- ATTENDED mode (prompt says the user is at the PC): open each job in its OWN NEW TAB, fill it, leave the tab open and move on to
  the next job in a new tab. After the last one, every 60 seconds check each tab, for up to the time the prompt gives: when a tab
  shows a confirmation / thank-you page, screenshot it to `jobs/<id>/confirmation.png` and set that job `applied` with
  `applied_at`. Never click Submit yourself in this mode either.
- CAPTCHA: in attended mode leave it for the user in that tab. Unattended: fill what you can, mark `ready_to_submit` with
  `note` "CAPTCHA on submit" if the CAPTCHA is only at the end, otherwise `blocked` as before.

# Job application pipeline

**Running Python: use the Bash tool, NEVER the PowerShell tool** (the PowerShell tool wraps every
command so the permission rule never matches and it is refused in headless runs). Use forward slashes,
from the project root, as a single command (no `cd`, no `&&` chains, no helper scripts):
`.venv/Scripts/python pipeline/render.py jobs/<id>/resume.json jobs/<id>/resume.pdf`
Write JSON files with the Write tool, not via Python.
`data/` and `pipeline/` are read-only for you. Every job lives in `jobs/<linkedin_id>/`:
`job.json` (scraped post + `status`), `resume.json`, `resume.pdf`, `tailor.json`, `apply_log.md`.

Status flow: `new` -> `tailored` | `needs_input` -> (user on review page) `approved` | `skipped`
-> `applying` -> `applied` | `blocked`.

**Confidentiality:** respect every `_confidential` note in `data/master_profile.json`. Anything marked confidential never
goes into form answers, cover notes, outreach messages or essays, and goes on a resume only if the note explicitly allows it
(and then only as the note words it).

## TAILOR task (every job with status `new`)

1. **Requirements first, from the job post ONLY (do not open master_profile.json yet,** so the
   candidate's profile cannot bias what the job "really" needs). Read `job.json` and write `tailor.json` with
   `"requirements": [{"requirement": "...", "importance": "critical|high|meaningful|preferred|low_signal",
   "evidence": "stated|structural|inferred", "quote": "verbatim JD words"}]`, at most 12 rows,
   keeping every critical/high one. `stated` needs a verbatim quote; `structural` = it comes from
   the section it is in or repetition; `inferred` rows can never be critical or high.
   Use the job's exact spelling for each requirement (it becomes the ATS keyword list).
2. Now read `data/master_profile.json`. For each requirement add `"match": "strong|partial|none"`
   and `"proof"`: the master-profile fact that backs it (strong needs a concrete bullet, not just a
   skills-list entry). Then write `resume.json` in exactly the shape of `master_profile.json` (drop `_note`, `extra_projects_pool`).
   - **Truth rule, no exceptions:** use only facts in master_profile.json. You may select, reorder,
     shorten, merge and rephrase bullets, move a job's keywords into bold, and reorder/trim skills.
     Never add a skill, tool, employer, title, date, metric or responsibility that is not there.
     If the job wants something the candidate lacks, list it in `gaps`; do not paper over it.
   - **Every bullet has all three XYZ parts (what the candidate did, the measure, the result) but OPENS WITH THE
     CANDIDATE'S OWN ACTION**, then the result it caused: "[Strong verb + what they built/did], which/that [result], [measure]".
     A reader must see in 2 seconds that the result came from their work.
     Good: "**Built a query cache** for the orders API that cut p95 latency from **800 ms to 300 ms**."
     Bad (result first, unclear whose work): "Cut p95 latency from 800 ms to 300 ms by adding a query cache."
     Never imply the candidate caused a result the profile attributes to a product, the team or a comparison.
     Y must be a number/measure that exists in master_profile.json. If a fact has no number, use a concrete scope or
     result that is in the profile; never invent a metric. Bold the action's key object, the metric and key tech.
   - State each number once per bullet; never repeat a metric (bad: "from 800 ms to 300 ms ... as measured
     by 800 ms → 300 ms"). Don't write the literal words "as measured by"; let the structure carry it.
   - Consistency across the whole page: past tense for past roles, present-tense-free wording for
     current roles too (past tense), one bullet style, bold only the key metric/scope and key tech,
     no bullet longer than 2 rendered lines, no trailing periods mismatch (all bullets end with ".").
   - Font size is fixed by render.py at 10pt (never try to change it). Up to 4 bullets for the most relevant
     role, max 3 elsewhere, only the strongest for THIS job; to fit one page, drop the least relevant bullet rather than shortening
     good ones into vagueness.
   - Cover every critical/high requirement with a `strong`/`partial` match somewhere on the page,
     using the requirement's exact wording when the fact supports it.
   - Lead each role with the bullets most relevant to this job. Mirror the job's wording where the
     underlying fact is the same (e.g. "LLM agents" vs "agentic AI").
   - Keep section order and headings from the template. Education, all four employers, and dates stay.
   - Skills: put the job's matching skills first in each line; drop clearly irrelevant ones.
3. Run (Bash tool) `.venv/Scripts/python pipeline/render.py jobs/<id>/resume.json jobs/<id>/resume.pdf`.
   Exit 2 = over one page: cut the least relevant bullet/project and re-render.
   Exit 3 = under 95% full: add back the next most relevant REAL bullet/project/skill from the
   master profile and re-render. Repeat until exit 0 (one page, >=95% full).
   Exit 4 = FACT CHECK FAILED: it prints which number/skill/title is not in the master profile.
   Remove or correct that claim (never "fix" it by rewording a number); re-render.
   render.py also writes `ats.json` (structural score + coverage of critical/high requirements).
   If keyword coverage is below 80%, work the missing requirements in where a real fact supports
   them; if no fact supports one, it belongs in `gaps`, not on the resume.
   ATS rules: use the job's exact keyword spelling where the fact is true (e.g. "Kubernetes" not
   "K8s", both "LLM" and "large language model" once if the job uses both); keep standard section
   headings; no tables, columns, icons or images; put the job's top required skills in Skills.
4. Finish `tailor.json` (keep `requirements`): add `"fit_score": 0-100, "summary": "one line on why
   it fits", "gaps": [...], "keywords_matched": [...], "open_questions": []`. fit_score comes from the
   requirement rows: critical/high rows with `none` pull it down hard; preferred/low_signal barely count.
5. Set status `tailored`. If the description is empty/broken, set `needs_input` with a reason in `summary`.

## APPLY task (every job with status `approved`)

Use the Playwright browser tools (profile in `.chrome-profile`, already logged in to LinkedIn).
Set status `applying` first. For external jobs, start from `job.apply_url`.

**DRY-RUN MODE:** read `data/apply_mode.txt`. If it says `dry`: do everything below EXCEPT the final
Submit click. Instead screenshot the full filled form to `jobs/<id>/prefill.png`, then read every
field back from the page (accessibility snapshot, not from memory) and write `jobs/<id>/prefill.md`
as a table: field label | value on page | source (answers.json key / resume / user_answers).
Sticky headers can hide fields in screenshots, so prefill.md is the source of truth. Set status
`ready_to_submit`, and stop.

In both modes: never modify `job.description` or other scraped fields in job.json; only change
`status`, `blocked_reason`, `applied_at`. Only click Submit when the file says `live`.

Then:

- Always upload `jobs/<id>/<First>_<Last>_Resume.pdf` (render.py writes it next to resume.pdf: same content, recruiter-friendly name).
- **Easy Apply**: open `job.url`, click Easy Apply, upload the resume above, fill fields.
- **External**: open the apply link, find the company's application form (Workday, Greenhouse,
  Lever, Ashby, iCIMS, etc.).
  - Account needed: `.venv/Scripts/python pipeline/creds.py get <domain>` (Bash tool); if none, `creds.py new <domain>`
    and register with the email in `data/answers.json`. Verification emails: use the Gmail tools,
    search recent mail from that domain, click/enter the code. Read nothing else in the mailbox.
- Answers come from `data/answers.json` and `job.json.user_answers`. Autofilled fields parsed from
  the resume must be checked against master_profile.json and corrected.
- **Stop and mark `blocked`** (with `blocked_reason`, and add each unanswered question to
  `tailor.json.open_questions`) when: a CAPTCHA appears, a required question isn't covered by the
  answers files, an assessment/test is required, or anything
  asks for SSN, bank details, or payment. Never guess, never solve CAPTCHAs.
- **CAPTCHA with the user present:** if `data/human_present.txt` exists and says `yes`, do NOT block
  at a CAPTCHA. The browser window is visible and the user will solve it by hand. Never click,
  tick, drag or otherwise interact with the CAPTCHA yourself. Instead call
  `mcp__playwright__browser_wait_for` with `time: 30`, then take a snapshot to see whether the
  challenge is gone; repeat up to 20 times (10 minutes). When it is gone, continue the
  application normally. If it is still there after 10 minutes, block as usual.
  If that file is missing or not `yes`, the normal rule above applies.
- **Essays and free-text questions (write them yourself, never ask the user):**
  when a required (or clearly expected) essay, cover letter or "why this company/role" question appears,
  WRITE it yourself. Rules: use ONLY facts from `data/master_profile.json`; no invented anecdotes, personal
  stories, motivations, family or health reasons, or claims of passion you cannot back with a profile fact;
  express interest through the candidate's real work as the profile states it;
  honor the stated word or character limit (aim for 85 percent of it); plain sentences, NO dashes
  (use commas or periods); first person; never mention anything marked `_confidential`, and avoid quoting benchmark numbers, in an essay. Save every essay you wrote verbatim in `apply_log.md` under "Essays written".
  If the question needs a fact that is NOT in the profile (a specific project, a number), write around it
  or answer briefly with what is true. Only block if the essay needs a file upload or a recording.
- Before the final Submit, re-check every field. After submitting, screenshot the confirmation
  to `jobs/<id>/confirmation.png`, set status `applied` with `applied_at`, append steps to `apply_log.md`.
- One job at a time. Pause a few seconds between actions; do not rush pages.


## OUTREACH task (LinkedIn connection requests, opt-in)
The user accepted the account risk of automated LinkedIn activity and wants 3 connection requests per applied company. You send
CONNECTION REQUESTS ONLY. Never send a message, InMail, comment or reaction. Never accept anyone's request.
- Read `output/outreach/plan.json` (companies, role, search keyword, 3 note templates: manager, senior, recruiter)
  and `output/outreach/sent.json` (everyone already contacted). Work only on the companies the prompt names.
- Per company, target 3 people: (1) a recruiter/talent partner, (2) an engineering manager or team lead
  on the team hiring for the role, (3) a mid-level or senior engineer on that team. Skip executives
  (VP and above), anyone not CURRENTLY at that company, anyone already in sent.json, and people who are
  already 1st-degree connections. Prefer people whose profile shows recent activity.
- Find people with the LinkedIn people search in the logged-in browser (company filter, "Current companies").
  Open the profile to confirm the current employer and title, then click Connect and send the request
  WITHOUT a note. If LinkedIn shows an "Add a note" dialog, choose
  "Send without a note". The note templates in plan.json are for the user's follow-up message AFTER
  the person accepts; never type them into a connection request.
- HARD STOPS (stop the whole task, record why in the log): any CAPTCHA, a "verify it's you" / security check,
  an "invitation limit reached" or warning message, a login page, or any unexpected dialog.
- Pace: max 10 requests per run, wait 40 to 90 seconds between requests, scroll like a person.
- After EACH request append an object to `output/outreach/sent.json`:
  {"company","name","title","profile_url","type","sent_at","accepted":false} and add a line to
  `output/outreach/log.md`. Use the Bash tool with .venv/Scripts/python to edit the JSON (never `cd`).
- Do not touch jobs/, data/ or any application files. Report one line per person at the end.
- If a company is not in `plan.json` yet, add its entry first from `jobs/<id>/job.json` and `tailor.json`: role = the job title,
  keyword = the team, product or location, and 3 follow-up templates (manager, senior, recruiter), each under 300 characters,
  no dashes, first person, true facts from `data/master_profile.json` only, no benchmark scores, nothing marked `_confidential`,
  and never claim a degree is finished before it is.

## ACCEPTANCE CHECK task (read-only)
Find out who accepted a connection request and draft a follow-up for the USER to paste and send. You never send anything.
- Read `output/outreach/sent.json`. For each entry with `accepted` false (at most 20 per run), open `profile_url` in the
  logged-in browser. If the profile now shows a 1st-degree connection, set `accepted` true plus `accepted_at`. If it still shows
  Pending, leave it. Never withdraw, message or react. 20 to 40 seconds between profiles.
- For each newly accepted person, write a short, polite draft (300 to 400 characters) and store it in their `sent.json` entry as
  `"draft"` (plus the tailored resume path for that job as `"resume"`) and in `output/outreach/follow_ups.md`: thank them for
  accepting, name the exact role applied for, one light true line that fits the job, say the resume is attached, and a soft ask:
  "if you are not the right person for this role, I would be grateful if you could point me to whoever is." Never ask for a
  "short chat", never assume they are the one hiring, no dashes, no scores. If that application was rejected, do not ask
  about the role. The user reviews and sends (or tells Claude to send with pipeline/send_outreach.py).
- HARD STOPS: a CAPTCHA, security check, login page or unexpected dialog. Stop and record why in `log.md`.

## INBOX CHECK task (read-only Gmail, user-approved 2026-12-07)
Find replies to the user's job applications and record them. Never send, reply, label, archive or delete anything.
- Search Gmail with `search_threads` for mail after the date in `output/inbox_last.txt` (or the last 14 days if missing), using queries
  like `(unfortunately OR "not moving forward" OR "other candidates" OR "decided not to" OR "not to proceed")` and
  `(interview OR "next steps" OR assessment OR "coding challenge" OR "phone screen" OR questionnaire OR offer)`.
  Read only threads from employers or their hiring systems (Greenhouse, Ashby, Lever, Workday, iCIMS, recruiters). Ignore job alerts,
  newsletters and everything personal.
- Classify each as `rejected`, `interview`, `action_needed` (a form, questionnaire, test or scheduling link the user must act on),
  `offer` or `received` (plain confirmation). Automated forms every applicant gets (export-control, government-experience, disability or EEO questionnaires) are `received`, NOT `interview` or `action_needed`, even if the email says "move forward" (user correction 2026-12-08). Write a JSON list to `output/inbox_found.json`: company, title_hint, type, date
  (YYYY-MM-DD), subject, a one-line summary in your own words, thread_id, thread_url. Then run
  `.venv/Scripts/python pipeline/outcomes.py merge output/inbox_found.json` and write today's date to `output/inbox_last.txt`.
- Never copy personal data from emails beyond the subject and a one-line summary.

- Outreach length (user rule 2026-12-07): keep it short and simple, about 300 to 380 characters. Name the role, ONE light line that fits the job (not a list of skills or tech), say the resume is attached, ask to be considered, thank them.
- Never assume the person is hiring for the role (user rule 2026-12-07): end with a soft ask, e.g. 'if you are not the right person for this role, I would be grateful if you could point me to whoever is.'
