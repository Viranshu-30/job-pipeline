"""Open the pipeline's own Chrome profile on a page so the USER can sign in (visible window, not minimized).
Usage: login_site.py <url>. Close the window when done; the login stays saved in the profile."""
import os, sys
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(__import__("pathlib").Path(__file__).resolve().parent.parent / ".browsers"))
from pathlib import Path
from playwright.sync_api import sync_playwright
PROFILE = Path(__file__).resolve().parent.parent / ".chrome-profile"
with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(str(PROFILE), channel="chrome", headless=False, viewport=None, args=["--start-maximized"])
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto(sys.argv[1])
    print("Sign in in the open window, then close it.", flush=True)
    try: page.wait_for_event("close", timeout=0)
    except Exception: pass
    try: ctx.close()
    except Exception: pass
