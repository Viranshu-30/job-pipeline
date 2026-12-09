"""Open a LinkedIn profile in the pipeline browser, open the Message box and TYPE the draft, but never press Send.
Usage: compose_draft.py <profile_url> <text_file>. The user reads it and presses Send, then closes the window."""
import os, re, sys
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(__import__("pathlib").Path(__file__).resolve().parent.parent / ".browsers"))
from pathlib import Path
from playwright.sync_api import sync_playwright
PROFILE = Path(__file__).resolve().parent.parent / ".chrome-profile"
url, text = sys.argv[1], Path(sys.argv[2]).read_text(encoding="utf-8").strip()


def open_message_box(page):
    """try several ways to open the profile's Message box; return True when a composer is visible"""
    tries = [
        lambda: page.locator('main a[href*="messaging/compose"]:visible').first.click(timeout=6000),
        lambda: page.locator('main [aria-label^="Message"]:visible').first.click(timeout=6000),
        lambda: page.get_by_role("link", name=re.compile(r"^Message")).locator("visible=true").first.click(timeout=6000),
        lambda: page.get_by_role("button", name=re.compile(r"^Message")).locator("visible=true").first.click(timeout=6000),
        lambda: page.locator("main").get_by_text(re.compile(r"^\s*Message\s*$")).locator("visible=true").first.click(timeout=6000),
    ]
    for t in tries:
        try:
            t(); page.wait_for_timeout(3000)
            if page.locator('div[contenteditable="true"][role="textbox"]:visible').count() > 0: return True
        except Exception:
            pass
    return False


with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(str(PROFILE), channel="chrome", headless=False, viewport=None, args=["--start-maximized"])
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto(url); page.wait_for_timeout(5000)
    if open_message_box(page):
        box = page.locator('div[contenteditable="true"][role="textbox"]:visible').last
        box.click(); page.keyboard.type(text, delay=12)
        note = ""
        if len(sys.argv) > 3 and Path(sys.argv[3]).exists():   # optional: attach a file (never sends)
            try:
                page.locator('input[type="file"]').last.set_input_files(sys.argv[3]); page.wait_for_timeout(4000)
                note = " Resume attached."
            except Exception:
                note = " Could not attach the resume automatically: use the paperclip."
        print("DRAFT TYPED." + note + " Read it, press Send yourself, then close the window.", flush=True)
    else:
        print("Could not open the Message box automatically. Click Message yourself and paste the draft from output/outreach/follow_ups.md", flush=True)
    try: page.wait_for_event("close", timeout=0)
    except Exception: pass
    try: ctx.close()
    except Exception: pass
