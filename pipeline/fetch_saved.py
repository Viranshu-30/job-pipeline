"""Read LinkedIn Saved Jobs, store every new job under jobs/<id>/job.json with status 'new'."""
import json, random, re, sys, time
from datetime import datetime
from pathlib import Path
from playwright.sync_api import sync_playwright
from browser import open_context, ROOT

JOBS = ROOT / "jobs"


def saved_job_ids(page):
    # LinkedIn's Job tracker (2026-12) ignores ?start=; it pages with "Page N" / "Next" buttons, so click through them.
    ids = []
    page.goto("https://www.linkedin.com/my-items/saved-jobs/", wait_until="domcontentloaded")
    page.wait_for_timeout(4000)
    if "login" in page.url or "authwall" in page.url:
        sys.exit("NOT_LOGGED_IN: run `python pipeline\\browser.py` and log in to LinkedIn once.")
    for n in range(1, 40):
        hrefs = page.eval_on_selector_all("a[href*='/jobs/view/']", "els => els.map(e => e.href)")
        found = [m.group(1) for h in hrefs if (m := re.search(r"/jobs/view/(\d+)", h))]
        new = [i for i in dict.fromkeys(found) if i not in ids]
        ids += new
        nxt = page.locator(f'button[aria-label="Page {n + 1}"], a[aria-label="Page {n + 1}"]')
        if not nxt.count():
            nxt = page.locator('button[aria-label="Next"], a[aria-label="Next"]')
        if not new or not nxt.count() or not nxt.first.is_enabled():
            return ids
        nxt.first.click()
        page.wait_for_timeout(3000 + random.randint(0, 1500))
    return ids


def scrape_job(page, job_id):
    page.goto(f"https://www.linkedin.com/jobs/view/{job_id}/", wait_until="domcontentloaded")
    page.wait_for_timeout(2000 + random.randint(0, 1500))
    # Wait until the job (not the generic "Post" shell) has actually loaded: a real tab title
    # ("Role | Company | LinkedIn") and an "About the job" heading. Reading too early once
    # captured an unrelated company feed post as the "description".
    about = "() => [...document.querySelectorAll('h2')].some(e => /^about the job$/i.test(e.innerText.trim()))"
    hydrated = False
    for _ in range(25):
        t = page.title()
        if t.count("|") >= 2 and not t.lower().startswith("post") and page.evaluate(about):
            hydrated = True
            break
        page.wait_for_timeout(1000)
    title_text = page.title()  # read before touching the page: a click below can navigate away
    # Expand ONLY the job description's own "more" button (LinkedIn's 2026 layout has obfuscated
    # class names; use stable signals). "More" buttons inside the company's feed posts on the same
    # page navigate to that post, which is how a Thanksgiving post got scraped as a "job".
    btn = page.evaluate_handle(r"""() => {
      const h = [...document.querySelectorAll('h2')].find(e => /^about the job$/i.test(e.innerText.trim()));
      if (!h) return null;
      return [...document.querySelectorAll("[data-testid='expandable-text-button']")]
        .find(b => h.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) || null;
    }""").as_element()
    if btn:
        try:
            btn.click(timeout=1500)
        except Exception:
            pass
    page.wait_for_timeout(800)
    if f"/jobs/view/{job_id}" not in page.url:  # navigated away anyway: come back, never scrape that page
        page.goto(f"https://www.linkedin.com/jobs/view/{job_id}/", wait_until="domcontentloaded")
        for _ in range(25):
            if page.evaluate(about):
                break
            page.wait_for_timeout(1000)
    info = page.evaluate(r"""() => {
      // The job description is the first text box AFTER the "About the job" heading;
      // later boxes on the page are company posts, similar jobs, etc.
      const h = [...document.querySelectorAll('h2')].find(e => /^about the job$/i.test(e.innerText.trim()));
      const boxes = [...document.querySelectorAll("[data-testid='expandable-text-box']")];
      const mine = h ? boxes.find(b => h.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) : null;
      const col = document.querySelector("[data-testid='lazy-column'], main");
      const header = col ? col.innerText.split('\n').map(s => s.trim()).filter(Boolean).slice(0, 12).join('\n') : '';
      const apply = [...document.querySelectorAll('a,button')].find(e => /^(easy apply|apply)$/i.test((e.innerText || '').trim()));
      return { desc: mine ? mine.innerText.trim() : '', header, applyText: apply ? apply.innerText.trim() : '', applyHref: apply && apply.href ? apply.href : '' };
    }""")
    warning = "" if hydrated and len(info["desc"]) >= 300 else \
        f"scrape incomplete (page loaded: {hydrated}, description chars: {len(info['desc'])}); re-fetch before trusting"
    parts = [s.strip() for s in title_text.split("|")]
    href = info["applyHref"]
    if "/safety/go/" in href:
        from urllib.parse import parse_qs, urlparse
        href = parse_qs(urlparse(href).query).get("url", [href])[0]
    return {
        "id": job_id,
        "url": f"https://www.linkedin.com/jobs/view/{job_id}/",
        "title": parts[0] if parts else "",
        "company": parts[1] if len(parts) > 2 else "",
        "header_text": info["header"],  # top card: location, workplace type, salary, etc.
        "apply_type": "easy_apply" if "easy" in info["applyText"].lower() else ("external" if info["applyText"] else "unknown"),
        "apply_url": href,
        "description": info["desc"],
        "fetched_at": datetime.now().isoformat(timespec="seconds"),
        # an incomplete scrape is flagged for you instead of being tailored from the wrong text
        "status": "needs_input" if warning else "new",
        "note": warning,
    }


def main():
    JOBS.mkdir(exist_ok=True)
    with sync_playwright() as p:
        ctx = open_context(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        ids = saved_job_ids(page)
        new = [i for i in ids if not (JOBS / i / "job.json").exists()]
        for job_id in new:
            job = scrape_job(page, job_id)
            (JOBS / job_id).mkdir(exist_ok=True)
            (JOBS / job_id / "job.json").write_text(json.dumps(job, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"NEW {job_id}: {job['title']} @ {job['company']} ({job['apply_type']}, {len(job['description'])} chars)")
            time.sleep(random.uniform(4, 9))  # behave like a person, not a scraper
        ctx.close()
    print(json.dumps({"saved": len(ids), "new": len(new)}))


if __name__ == "__main__":
    main()
