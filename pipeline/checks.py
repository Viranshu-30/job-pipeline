"""Quality gates used by render.py.

fact_check(resume, master)  -> list of problems (empty = every fact is backed by the master profile)
ats_score(pdf_bytes, html, keywords) -> dict with 0-100 score, grade, breakdown, keyword coverage
"""
import io, json, re
from pypdf import PdfReader


def _norm(s: str) -> str:
    s = s.replace("**", "").replace("–", "-").replace("—", "-").replace("→", "->")
    return re.sub(r"\s+", " ", s).lower()


NUM = re.compile(r"\$?\d+(?:,\d{3})*(?:\.\d+)?(?:%|x\b|k\b|m\b|\+)?", re.I)


def fact_check(resume: dict, master: dict) -> list[str]:
    """Every number, employer, title, date, school and skill must exist in the master profile."""
    problems = []
    mtext = _norm(json.dumps(master, ensure_ascii=False))

    def parts(n):  # "3,300+" -> ("3300", "+"), "$2M" -> ("2", "$m"), "38%" -> ("38", "%")
        k = n.strip().lower().replace(",", "").replace(" ", "")
        return re.sub(r"[^\d.]", "", k), re.sub(r"[\d.]", "", k)

    mnums = {parts(n) for n in NUM.findall(mtext)}

    def check_text(t, where):
        for n in NUM.findall(_norm(t)):
            core, unit = parts(n)
            ok = (core, unit) in mnums or (unit in ("", "+") and any(c == core for c, _ in mnums))
            if not ok:
                problems.append(f"number '{n.strip()}' in {where} is not in master_profile.json")

    m_jobs = {(e["company"], r["title"], r["dates"]) for e in master["experience"] for r in e["roles"]}
    for e in resume.get("experience", []):
        for r in e["roles"]:
            if (e["company"], r["title"], r["dates"]) not in m_jobs:
                problems.append(f"employer/title/dates changed or invented: {e['company']} / {r['title']} / {r['dates']}")
            for b in r["bullets"]:
                check_text(b, f"{e['company']} bullet")
    m_edu = {(x["degree"], x["school"], x["date"]) for x in master["education"]}
    for x in resume.get("education", []):
        if (x["degree"], x["school"], x["date"]) not in m_edu:
            problems.append(f"education changed: {x['degree']} / {x['school']}")
    for sec in ("open_source", "projects"):
        for b in resume.get(sec, []):
            check_text(b, sec)
    for cat, items in resume.get("skills", {}).items():
        for s in [i.strip() for i in re.split(r",(?![^()]*\))", items) if i.strip()]:
            if _norm(s) not in mtext:
                problems.append(f"skill '{s}' is not in master_profile.json")
    return problems


def ats_score(pdf: bytes, html: str, keywords: list[str] | None = None) -> dict:
    """Deterministic structural ATS score (weights adapted from career-ops verify-ats)."""
    reader = PdfReader(io.BytesIO(pdf))
    text = "\n".join(p.extract_text() or "" for p in reader.pages)
    up = text.upper()
    b = {}
    b["selectable_text"] = 15 if len(text) >= 300 else 0
    heads = ["EXPERIENCE", "EDUCATION", "SKILLS"]
    b["standard_headings"] = round(20 * sum(h in up for h in heads) / len(heads))
    b["email_in_body"] = 15 if re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text) else 0
    b["single_column_no_tables"] = 20 if not re.search(r"<table|column-count|columns:", html, re.I) else 0
    imgs = sum(len(getattr(p, "images", [])) for p in reader.pages)
    b["no_images"] = 10 if imgs == 0 and "<img" not in html.lower() else 0
    fonts_ok = True
    for p in reader.pages:
        for f in (p.get("/Resources", {}).get("/Font", {}) or {}).values():
            fd = f.get_object().get("/FontDescriptor") or next(
                (d.get_object().get("/FontDescriptor") for d in f.get_object().get("/DescendantFonts", [])), None)
            if fd is not None and not any(k in fd.get_object() for k in ("/FontFile", "/FontFile2", "/FontFile3")):
                fonts_ok = False
    b["embedded_fonts"] = 10 if fonts_ok else 0
    b["clean_text_no_ligatures"] = 5 if not re.search("[ﬀ-ﬆ�]", text) else 0
    hidden = re.search(r"color:\s*(#fff\b|#ffffff|white)|font-size:\s*[0-5](\.\d+)?pt|display:\s*none", html, re.I)
    b["no_hidden_text"] = 5 if not hidden else 0
    score = sum(b.values())
    grade = "A" if score >= 90 else "B" if score >= 80 else "C" if score >= 70 else "D" if score >= 60 else "F"
    out = {"score": score, "grade": grade, "breakdown": b}
    if keywords:
        low = _norm(text)
        hit = [k for k in keywords if _norm(k) in low]
        out["keyword_coverage"] = {"pct": round(100 * len(hit) / len(keywords)),
                                   "missing": [k for k in keywords if k not in hit]}
    return out
