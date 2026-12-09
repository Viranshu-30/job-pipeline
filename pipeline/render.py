"""Render a resume JSON (same shape as data/master_profile.json) to a 1-page PDF.

Usage: python pipeline/render.py <resume.json> <out.pdf>
Exit codes: 0 = one page, >=95% full, facts verified
            2 = over one page (cut the least relevant item)
            3 = under 95% full (add back real content)
            4 = FACT CHECK FAILED: a number/skill/title is not in master_profile.json; no PDF written
Also writes ats.json next to the PDF (0-100 structural ATS score + keyword coverage).
"""
import html, io, json, os, re, sys
os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(__import__("pathlib").Path(__file__).resolve().parent.parent / ".browsers"))
from pathlib import Path
from jinja2 import Environment, FileSystemLoader
from markupsafe import Markup
from playwright.sync_api import sync_playwright
from pypdf import PdfReader
sys.path.insert(0, str(Path(__file__).resolve().parent))
from checks import ats_score, fact_check

ROOT = Path(__file__).resolve().parent.parent


def md(text: str) -> Markup:
    """**bold** -> <b>, everything else escaped."""
    return Markup(re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(text)))


def render(resume: dict, out_pdf: Path) -> int:
    env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=True)
    env.filters["md"] = md
    tpl = env.get_template("resume.html.j2")
    resume = {k: v for k, v in resume.items() if not k.startswith("_") and k != "extra_projects_pool"}
    master = json.loads((ROOT / "data" / "master_profile.json").read_text(encoding="utf-8"))
    problems = fact_check(resume, master)
    if problems:
        print(json.dumps({"status": "fact_check_failed", "problems": problems}, indent=1))
        return 4
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        # One fixed size on every resume for consistency: if it overflows, content gets cut, never the font.
        fonts = (ROOT / "templates" / "fonts").as_uri()
        tmp = ROOT / "output" / "_render.html"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        fs, gap = float(os.environ.get("RESUME_FONT_PT", 10)), float(os.environ.get("RESUME_GAP", 5))
        tmp.write_text(tpl.render(r=resume, fs=fs, gap=gap, fonts=fonts), encoding="utf-8")
        # Measure how full the page is: content width/height of Letter minus @page margins, at 96 px/in.
        page.set_viewport_size({"width": round((8.5 - 1.1) * 96), "height": 1000})
        page.emulate_media(media="print")
        page.goto(tmp.as_uri(), wait_until="load")
        page.evaluate("document.fonts.ready")
        used = page.evaluate("document.body.getBoundingClientRect().height")
        fill = round(used / ((11 - 0.8) * 96), 3)
        pdf = page.pdf(format="Letter", prefer_css_page_size=True, print_background=True)
        pages = len(PdfReader(io.BytesIO(pdf)).pages)
        browser.close()
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    out_pdf.write_bytes(pdf)
    # Recruiter/ATS-friendly filename next to it; this is the file to upload.
    named = out_pdf.parent / (resume["name"].title().replace(" ", "_") + "_Resume.pdf")
    named.write_bytes(pdf)
    text = PdfReader(io.BytesIO(pdf)).pages[0].extract_text()
    ligatures = sorted(set(re.findall("[ﬀ-ﬆ]", text)))
    keywords = None
    tj = out_pdf.parent / "tailor.json"
    if tj.exists():
        t = json.loads(tj.read_text(encoding="utf-8"))
        keywords = [r["requirement"] for r in t.get("requirements", []) if r.get("importance") in ("critical", "high")] \
            or t.get("keywords_matched")
    ats = ats_score(pdf, tmp.read_text(encoding="utf-8"), keywords)
    (out_pdf.parent / "ats.json").write_text(json.dumps(ats, indent=2), encoding="utf-8")
    status = "over_one_page" if pages > 1 else ("underfilled" if fill < 0.95 else "ok")
    print(json.dumps({"pdf": str(out_pdf), "upload_file": str(named), "pages": pages, "font_pt": fs,
                      "page_fill": fill, "status": status, "ats_score": ats["score"], "ats_grade": ats["grade"],
                      "keyword_coverage": ats.get("keyword_coverage"), "ats_ligatures": ligatures}))
    return 2 if pages > 1 else (3 if fill < 0.95 else 0)


if __name__ == "__main__":
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    sys.exit(render(json.loads(src.read_text(encoding="utf-8")), dst))

