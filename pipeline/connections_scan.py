"""Read-only: open LinkedIn 'My connections' (recently added first) in the pipeline browser, scroll, and save every connection's
name + profile URL to output/outreach/connections_seen.json. Then mark sent.json entries whose profile is in that list as accepted.
Never clicks Message, Remove or anything else."""
import json, os, re, sys
from datetime import datetime
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(__import__("pathlib").Path(__file__).resolve().parent.parent / ".browsers"))
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output" / "outreach"


def slug(u):
    m = re.search(r"linkedin\.com/in/([^/?#]+)", u or ""); return m.group(1).lower().rstrip("/") if m else ""


with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(str(ROOT / ".chrome-profile"), channel="chrome", headless=False, viewport={"width": 1300, "height": 900})
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto("https://www.linkedin.com/mynetwork/invite-connect/connections/", wait_until="domcontentloaded"); page.wait_for_timeout(7000)
    if re.search(r"login|checkpoint|authwall", page.url):
        print("STOP: LinkedIn asks for login or a check:", page.url); ctx.close(); sys.exit(2)
    seen = {}
    for _ in range(25):
        # Only real connections: a profile link whose card also has a "Message" button (the connections list).
        # Suggestion / "people you may know" cards have Connect or Follow instead, and were wrongly counted before.
        pairs = page.evaluate("""() => {
            const out = [];
            for (const m of document.querySelectorAll('main button, main a')) {
                const lab = ((m.getAttribute('aria-label') || '') + ' ' + (m.innerText || '')).trim();
                if (!/^message\\b/i.test(lab) && !/\\bmessage\\b/i.test(m.getAttribute('aria-label') || '')) continue;
                let el = m;
                for (let k = 0; k < 8 && el; k++) {
                    el = el.parentElement;
                    if (!el) break;
                    const links = [...el.querySelectorAll('a[href*="/in/"]')];
                    const hrefs = [...new Set(links.map(a => a.href.split('?')[0]))];
                    if (hrefs.length === 1) {
                        if (/\\b(Connect|Follow|Pending)\\b/.test(el.innerText)) break;
                        out.push([hrefs[0], (links.map(a => a.innerText.trim()).find(t => t) || '').split('\\n')[0]]);
                        break;
                    }
                    if (hrefs.length > 1) break;
                }
            }
            return out;
        }""")
        for h, t in pairs:
            s = slug(h)
            if s and (s not in seen or (t and not seen[s])): seen[s] = t
        before = len(seen)
        page.mouse.move(650, 500); page.mouse.wheel(0, 4000); page.keyboard.press("End"); page.evaluate("document.querySelectorAll('*').forEach(e=>{if(e.scrollHeight>e.clientHeight+50 && getComputedStyle(e).overflowY.match(/auto|scroll/))e.scrollTop=e.scrollHeight})"); page.wait_for_timeout(3000)
        if len(seen) == before and _ > 6: break
        try: page.get_by_role("button", name=re.compile("Show more|Load more", re.I)).first.click(timeout=1500); page.wait_for_timeout(2500)
        except Exception: pass
        if len(seen) > 400: break
    ctx.close()
OUT.joinpath("connections_seen.json").write_text(json.dumps(seen, indent=1, ensure_ascii=False), encoding="utf-8")
sp = OUT / "sent.json"; sent = json.loads(sp.read_bytes().decode("utf-8", "replace")); new = []
for x in sent:
    if not x.get("accepted") and slug(x.get("profile_url")) in seen:
        x["accepted"], x["accepted_at"] = True, datetime.now().isoformat(timespec="minutes"); x["accepted_via"] = "connections list"; new.append(x["name"] + " | " + x["company"])
sp.write_text(json.dumps(sent, indent=2, ensure_ascii=False), encoding="utf-8")
print(json.dumps({"connections_read": len(seen), "newly_accepted": new}, indent=1, ensure_ascii=False))
