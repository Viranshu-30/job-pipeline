"""Shared Chrome profile for the pipeline (lives on D:, separate from your everyday Chrome)."""
import os
from pathlib import Path
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(__import__("pathlib").Path(__file__).resolve().parent.parent / ".browsers"))
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
PROFILE = ROOT / ".chrome-profile"


def open_context(p, headless=False):
    return p.chromium.launch_persistent_context(
        str(PROFILE), channel="chrome", headless=headless,
        viewport={"width": 1280, "height": 900}, args=["--start-minimized"] if headless is False else [],
    )


if __name__ == "__main__":
    # One-time setup: log in to LinkedIn (and Gmail if you like) in this window, then close it.
    with sync_playwright() as p:
        ctx = open_context(p)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto("https://www.linkedin.com/login")
        print("Log in to LinkedIn in the opened window, then close the window.")
        page.wait_for_event("close", timeout=0)
        ctx.close()
