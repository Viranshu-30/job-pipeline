"""Send the follow-up message + resume to accepted connections. ONLY run when the user explicitly says to send (user said "send it", 2026-12-07).
Usage: send_outreach.py <queue.json>   (list of {name, url, draft, resume}). Skips anyone whose thread already holds the message.
Marks followup_sent in output/outreach/sent.json and saves a screenshot per person in output/outreach/sent_shots/."""
import json, os, re, sys, time
from datetime import datetime
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(__import__("pathlib").Path(__file__).resolve().parent.parent / ".browsers"))
from pathlib import Path
from playwright.sync_api import sync_playwright
sys.path.insert(0, str(Path(__file__).parent))
ROOT = Path(__file__).resolve().parent.parent; SHOTS = ROOT / "output" / "outreach" / "sent_shots"; SHOTS.mkdir(exist_ok=True)
SENT = ROOT / "output" / "outreach" / "sent.json"
q = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
BOX = 'div[contenteditable="true"][role="textbox"]:visible'


def open_box(page):
    for t in [lambda: page.locator('main a[href*="messaging/compose"]:visible').first.click(timeout=6000),
              lambda: page.locator('main [aria-label^="Message"]:visible').first.click(timeout=6000),
              lambda: page.get_by_role("link", name=re.compile(r"^Message")).locator("visible=true").first.click(timeout=6000),
              lambda: page.get_by_role("button", name=re.compile(r"^Message")).locator("visible=true").first.click(timeout=6000)]:
        try:
            t(); page.wait_for_timeout(3500)
            if page.locator(BOX).count(): return True
        except Exception: pass
    return False


def close_all(page):
    for c in page.locator('button[aria-label^="Close your conversation"], button[aria-label*="Close your draft"], button[aria-label^="Close"]').all():
        try:
            if c.is_visible(): c.click(timeout=1500); page.wait_for_timeout(500)
        except Exception: pass
    try:
        d = page.get_by_role("button", name=re.compile("^Discard$"))
        if d.count(): d.first.click(timeout=1500)
    except Exception: pass


def mark(name):
    s = json.loads(SENT.read_bytes().decode("utf-8"))
    for x in s:
        if x["name"] == name: x["followup_sent"] = True; x["followup_sent_at"] = datetime.now().isoformat(timespec="minutes")
    SENT.write_text(json.dumps(s, indent=2, ensure_ascii=False), encoding="utf-8")


with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(str(ROOT / ".chrome-profile"), channel="chrome", headless=False, viewport={"width": 1300, "height": 900})
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    for k, x in enumerate(q):
        name, first = x["name"], x["name"].split()[0]
        try:
            close_all(page)
            page.goto(x["url"], wait_until="domcontentloaded"); page.wait_for_timeout(6000); close_all(page)
            if re.search(r"login|checkpoint|authwall", page.url): print("STOP: login/check page"); break
            if not open_box(page): print(f"{name}: SKIPPED, message box did not open"); continue
            bubble = page.locator(".msg-overlay-conversation-bubble").filter(has_text=first).last
            convo = bubble if bubble.count() else page.locator(".msg-s-message-list").last
            prior = convo.inner_text(timeout=3000) if convo.count() else ""
            if x["draft"][:60].lower() in prior.lower():
                print(f"{name}: ALREADY SENT before, skipped"); mark(name); continue
            box = page.locator(BOX).last; box.click(); box.fill(""); page.keyboard.type(x["draft"], delay=8)
            page.locator('input[type="file"]').last.set_input_files(x["resume"]); page.wait_for_timeout(9000)
            form = box.locator("xpath=ancestor::form[1]")
            att_ok = "_Resume" in (form.inner_text() if form.count() else page.content())
            if not att_ok: print(f"{name}: SKIPPED, resume did not attach (nothing sent)"); continue
            send = form.locator('button.msg-form__send-button, button[type="submit"]').first if form.count() else page.get_by_role("button", name="Send").last
            send.wait_for(state="visible", timeout=8000)
            for _ in range(20):
                if send.is_enabled(): break
                page.wait_for_timeout(1000)
            send.click(); page.wait_for_timeout(6000)
            after = convo.inner_text(timeout=4000) if convo.count() else page.locator("body").inner_text()
            ok = x["draft"][:60].lower() in after.lower()
            page.screenshot(path=str(SHOTS / f"{re.sub(r'[^A-Za-z]', '_', name)}.png"))
            if ok: mark(name)
            print(f"{name}: {'SENT with resume' if ok else 'clicked Send but could not confirm; check screenshot'}", flush=True)
            for c in page.locator('button[aria-label^="Close your conversation"], button[aria-label*="Close your draft"]').all():
                try: c.click(timeout=1500)
                except Exception: pass
        except Exception as e:
            print(f"{name}: ERROR {str(e)[:160]}", flush=True)
        if k < len(q) - 1: time.sleep(25)
    ctx.close()
