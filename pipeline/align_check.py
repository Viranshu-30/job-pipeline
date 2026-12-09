"""Alignment checks. Library + CLI.
  python pipeline/align_check.py            -> re-check APPROVED jobs (hard errors hold a job; soft warnings only report)
  python pipeline/align_check.py --promote  -> also auto-approve TAILORED jobs that pass every check (approved_by=auto)
  add --dry to change nothing.
HARD = the application would be wrong or broken (missing files, not 1 page, banned content, no link).
SOFT = a judgment (fit, coverage, internship, citizenship gate). The user's own approval always beats SOFT.
Auto-approved jobs (approved_by=auto) must pass both HARD and SOFT."""
import json, re, sys
from pathlib import Path
from pypdf import PdfReader
ROOT = Path(__file__).resolve().parent.parent
BANNED = [r"instagram", r"\blora\b", r"\bpeft\b", r"\bsso\b", r"\bcrm\b", r"\berp\b", r"9 of them", r"free credits?", r"\babuse\b", r"95\.2\s?%", r"42\.1\s?%"]
GATE = re.compile(r"u\.?s\.? citizen|\bitar\b|export[- ]control|security clearance|clearance required|permanent resident|green card|refugee|asylee", re.I)
MIN_FIT, MIN_COV = 70, 75

def check(jid):
    """returns (hard, soft) lists of reasons"""
    d = ROOT / "jobs" / jid; hard, soft = [], []
    j = json.loads((d / "job.json").read_text(encoding="utf-8"))
    for f in ("resume.pdf", "tailor.json", "ats.json", "resume.json"):
        if not (d / f).exists(): hard.append(f"missing {f}")
    if hard: return hard, soft
    t = json.loads((d / "tailor.json").read_text(encoding="utf-8"))
    a = json.loads((d / "ats.json").read_text(encoding="utf-8"))
    r = PdfReader(str(next(d.glob("*_Resume.pdf"), d / "resume.pdf")))
    txt = "\n".join(p.extract_text() or "" for p in r.pages).lower()
    if len(r.pages) != 1: hard.append(f"resume has {len(r.pages)} pages")
    bad = [b for b in BANNED if re.search(b, txt)]
    if bad: hard.append("banned/unsafe content in resume: " + ", ".join(bad))
    if not j.get("apply_url"): hard.append("no apply_url")
    if (t.get("fit_score") or 0) < MIN_FIT: soft.append(f"fit {t.get('fit_score')} below {MIN_FIT}")
    cov = (a.get("keyword_coverage") or {}).get("pct") or 0
    if cov < MIN_COV: soft.append(f"keyword coverage {cov}% below {MIN_COV}")
    if not t.get("requirements"): soft.append("no requirement rows")
    # a note like "No US citizenship requirement stated" is a NEGATION, not a gate: drop those before scanning
    # also drop a negated clause ANYWHERE in a note: "... no citizenship, export-control or clearance requirement stated"
    neg = re.compile(r"\b(no|not|without|neither|nor)\b[^.;]{0,90}?(citizen|export|clearance|itar|sponsor)[^.;]*", re.I)
    qs = [neg.sub(" ", str(q)) for q in t.get("open_questions", []) if not re.match(r"\s*no\b.{0,80}\b(requirement|stated|mentioned)\b", str(q), re.I)]
    post = j.get("description", "") + " " + " ".join(qs)
    if GATE.search(post): soft.append("posting mentions citizenship/export-control/clearance; user is F-1 OPT")
    if re.search(r"not (be )?eligible for (u\.?s\.? )?(immigration |visa )?sponsorship|(will|does|do) not (provide|offer) (immigration |visa )?sponsorship|unable to (provide|offer) (immigration |visa )?sponsorship", post, re.I):
        soft.append("posting states no immigration sponsorship; user needs sponsorship later")
    if re.search(r"\bintern(ship)?\b", j.get("title", ""), re.I): soft.append("internship (user wants full-time)")
    return hard, soft

def _save(f, j): f.write_text(json.dumps(j, indent=2, ensure_ascii=False), encoding="utf-8")

def run(promote=False, dry=False):
    out = {"ok": [], "held": {}, "warn": {}, "promoted": [], "not_promoted": {}}
    for f in sorted((ROOT / "jobs").glob("*/job.json")):
        j = json.loads(f.read_text(encoding="utf-8")); jid = f.parent.name; st = j.get("status")
        if st == "approved":
            hard, soft = check(jid)
            auto = j.get("approved_by") == "auto"
            bad = hard + (soft if auto else [])
            if bad:
                out["held"][jid] = "; ".join(bad)
                if not dry:
                    j["status"] = "needs_input"; j["blocked_reason"] = "align check: " + out["held"][jid]; _save(f, j)
            else:
                out["ok"].append(jid)
                if soft: out["warn"][jid] = "; ".join(soft)   # user-approved: keep, but tell them
        elif st == "tailored" and promote:
            hard, soft = check(jid)
            if hard or soft: out["not_promoted"][jid] = "; ".join(hard + soft)
            else:
                out["promoted"].append(jid)
                if not dry: j["status"] = "approved"; j["approved_by"] = "auto"; _save(f, j)
    return out

if __name__ == "__main__":
    print(json.dumps(run("--promote" in sys.argv, "--dry" in sys.argv)))
