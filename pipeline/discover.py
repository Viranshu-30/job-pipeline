"""Find open roles straight from company career pages (no LinkedIn needed).

Reads the public job-board APIs of Greenhouse, Lever and Ashby (no login, no scraping of private pages) for the
companies listed in data/companies.txt (one slug per line, '#' for comments), keeps early-career software / ML / AI roles
in the US, skips companies already applied to, and writes jobs/<id>/job.json with status 'new' so the normal
tailor -> align_check -> apply pipeline takes over.

  python pipeline/discover.py                 dry run: probe the companies, print candidates, write output/discover_candidates.json
  python pipeline/discover.py --write         also create the job folders (status new)
  python pipeline/discover.py --write --max 15   cap how many jobs are created
  python pipeline/discover.py --probe         only report which slugs answered on which ATS
"""
import html, json, re, sys, urllib.parse, urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JOBS = ROOT / "jobs"
OUT = ROOT / "output"
COMP = ROOT / "data" / "companies.txt"

INCLUDE = re.compile(r"engineer|developer|scientist|software|forward.deployed|machine learning|\bml\b|\bai\b", re.I)
EXCLUDE = re.compile(r"\b(senior|sr\.?|staff|principal|lead|manager|director|head|vp|president|intern|internship|"
                     r"recruit\w*|sales|account|marketing|designer|counsel|legal|finance|accountant|support|"
                     r"people|talent|customer success|solutions architect|sdr|bdr|product manager|writer|manufacturing|controls|mechanical|electrical|process engineer|quality|technician|shift|plant|assembly|maintenance|facilities|civil|chemical)\b", re.I)
ENTRY = re.compile(r"new grad|early career|university|graduate|junior|associate|\bi\b|\b1\b|entry|apprentice|engineer i$", re.I)
NON_US = re.compile(r"london|\buk\b|united kingdom|india|bangalore|canada|toronto|vancouver|germany|berlin|munich|france|paris|"
                    r"ireland|dublin|singapore|emea|apac|australia|sydney|japan|tokyo|brazil|mexico|poland|warsaw|israel|"
                    r"netherlands|amsterdam|spain|madrid|sweden|stockholm|china|beijing|shanghai|korea|seoul|latam|europe", re.I)
US_HINT = re.compile(r"united states|\busa?\b|u\.s\.|remote|, [A-Z]{2}\b|new york|san francisco|bay area|seattle|austin|boston|"
                     r"chicago|los angeles|denver|atlanta|san jose|palo alto|mountain view|sunnyvale|menlo park|redwood city", re.I)


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (job-pipeline discover)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def clean(t):
    t = html.unescape(t or "")
    t = re.sub(r"<(br|/p|/li|/h\d|/div)[^>]*>", "\n", t)
    t = re.sub(r"<li[^>]*>", "- ", t)
    t = re.sub(r"<[^>]+>", "", t)
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", t)).strip()


def greenhouse(slug):
    d = get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true")
    for j in d.get("jobs", []):
        yield dict(id=str(j["id"]), title=j["title"], location=(j.get("location") or {}).get("name", ""), url=j["absolute_url"], desc=clean(j.get("content", "")))


def lever(slug):
    for j in get(f"https://api.lever.co/v0/postings/{slug}?mode=json"):
        c = j.get("categories") or {}
        yield dict(id=j["id"], title=j["text"], location=(c.get("location") or "") + (" Remote" if j.get("workplaceType") == "remote" else ""),
                   url=j.get("hostedUrl") or j.get("applyUrl"), desc=(j.get("descriptionPlain") or "") + "\n" + (j.get("additionalPlain") or ""))


def ashby(slug):
    for j in get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true").get("jobs", []):
        loc = (j.get("location") or "") + (" Remote" if j.get("isRemote") else "")
        yield dict(id=j["id"], title=j["title"], location=loc, url=j.get("jobUrl") or j.get("applyUrl"), desc=j.get("descriptionPlain") or clean(j.get("descriptionHtml", "")))


WD = ROOT / "data" / "workday.json"
WD_TERMS = ("software engineer", "machine learning", "AI engineer", "data engineer", "new grad", "associate engineer", "forward deployed", "developer")


def wd_post(host, tenant, site, body):
    req = urllib.request.Request(f"https://{tenant}.{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0 (job-pipeline discover)"})
    return json.loads(urllib.request.urlopen(req, timeout=25).read().decode("utf-8", "replace"))


def wd_age(s):
    s = (s or "").lower()
    if "today" in s: return 0
    if "yesterday" in s: return 1
    m = re.search(r"(\d+)\+?\s+days", s)
    return 999 if (m and "+" in s) else (int(m.group(1)) if m else 999)


def workday(name, host, tenant, site, max_days):
    """yield postings no older than max_days from one Workday tenant"""
    seen = set()
    for term in WD_TERMS:
        try:
            d = wd_post(host, tenant, site, {"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": term})
        except Exception:
            continue
        for j in d.get("jobPostings", []):
            path = j.get("externalPath")
            if not path or path in seen or wd_age(j.get("postedOn")) > max_days: continue
            seen.add(path)
            yield dict(id=path.rsplit("_", 1)[-1] if "_" in path else path.rsplit("/", 1)[-1], title=j["title"], location=j.get("locationsText", ""),
                       url=f"https://{tenant}.{host}.myworkdayjobs.com/{site}{path}", age=wd_age(j.get("postedOn")), path=path,
                       api=f"https://{tenant}.{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}{path}")


def wd_detail(j):
    """fetch the full description; back off on HTTP 429 (Workday rate limit) and never keep a job with an empty description"""
    import time
    time.sleep(2)
    for wait in (0, 10, 25, 50):
        time.sleep(wait)
        try:
            info = json.loads(urllib.request.urlopen(urllib.request.Request(j["api"], headers={"User-Agent": "Mozilla/5.0"}), timeout=25).read().decode("utf-8", "replace")).get("jobPostingInfo", {})
            j["desc"] = clean(info.get("jobDescription", ""))
            j["country"] = (info.get("country") or {}).get("descriptor", "")
            j["location"] = info.get("location") or j["location"]
            if info.get("externalUrl"): j["url"] = info["externalUrl"]
            return j
        except Exception:
            continue
    j["desc"] = ""; j["country"] = ""
    return j


G_QUERIES = ("software engineer", "machine learning engineer", "AI engineer", "data engineer", "software developer")


def google_page(q, level, pg=1):
    url = ("https://www.google.com/about/careers/applications/jobs/results/?location=United%20States&q=" + urllib.parse.quote(q)
           + f"&target_level={level}&sort_by=date&page={pg}")
    h = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30).read().decode("utf-8", "replace")
    m = re.search(r"AF_initDataCallback\(\{key: 'ds:1'.*?data:(\[.*?\]), sideChannel", h, re.S)
    return json.loads(m.group(1))[0] if m else []


def google(max_days):
    """Google careers: public search page embeds the job records; yields postings published within max_days"""
    import time
    seen = set()
    for q in G_QUERIES:
        for level in ("EARLY", "MID"):
            try: rows = google_page(q, level)
            except Exception: continue
            for r in rows:
                if r[0] in seen: continue
                seen.add(r[0])
                age = (time.time() - r[12][0]) / 86400 if r[12] else 999
                if age > max_days: continue
                locs = "; ".join(x[0] for x in (r[9] or [])); us = all((x[5] if len(x) > 5 else "US") == "US" for x in (r[9] or [])) or not r[9]
                if not us: continue
                parts = [r[10][1] if r[10] and len(r[10]) > 1 else "", "Responsibilities:", r[3][1] if r[3] else "", "Minimum qualifications:", r[4][1] if r[4] else "",
                         "Preferred qualifications:", r[19][1] if len(r) > 19 and r[19] else "", (r[15][1] if r[15] and len(r[15]) > 1 and r[15][1] else "")]
                yield dict(id=r[0], title=r[1], location=locs, url=f"https://www.google.com/about/careers/applications/jobs/results/{r[0]}", age=age, desc=clean(chr(10).join(parts)), country="United States", apply=r[2])


ATS = (("greenhouse", greenhouse), ("lever", lever), ("ashby", ashby))


def slugs():
    if not COMP.exists(): sys.exit(f"missing {COMP}")
    return [l.strip().split("#")[0].strip() for l in COMP.read_text(encoding="utf-8").splitlines() if l.split("#")[0].strip()]


def applied_companies():
    out = set()
    for f in JOBS.glob("*/job.json"):
        j = json.loads(f.read_text(encoding="utf-8"))
        if j.get("status") in ("applied", "applying"): out.add(re.sub(r"[^a-z0-9]", "", j["company"].lower()))
    return out


def known_urls_titles():
    seen = set()
    for f in JOBS.glob("*/job.json"):
        j = json.loads(f.read_text(encoding="utf-8"))
        seen.add((re.sub(r"[^a-z0-9]", "", j["company"].lower()), re.sub(r"[^a-z0-9]", "", j["title"].lower())))
    return seen


def us_ok(loc):
    if not loc: return True
    if NON_US.search(loc) and not re.search(r"united states|\busa?\b|u\.s\.", loc, re.I): return False
    return bool(US_HINT.search(loc)) or loc.strip().lower() in ("", "remote")


def main():
    write = "--write" in sys.argv; probe_only = "--probe" in sys.argv
    cap = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 10**6
    max_days = int(sys.argv[sys.argv.index("--days") + 1]) if "--days" in sys.argv else 7
    only_wd = "--only-workday" in sys.argv; per_co = int(sys.argv[sys.argv.index("--per-company") + 1]) if "--per-company" in sys.argv else 3
    skip_co = applied_companies(); seen = known_urls_titles()
    cands, answered, silent = [], {}, []
    for slug in ([] if only_wd else slugs()):
        norm = re.sub(r"[^a-z0-9]", "", slug.lower())
        got = None
        for name, fn in ATS:
            try:
                got = (name, list(fn(slug)))
                if got[1] or name != "greenhouse": break
            except Exception:
                got = None
        if not got or not got[1]:
            silent.append(slug); continue
        answered[slug] = (got[0], len(got[1]))
        if probe_only or norm in skip_co: continue
        for j in got[1]:
            if not INCLUDE.search(j["title"]) or EXCLUDE.search(j["title"]) or not us_ok(j["location"]): continue
            if (norm, re.sub(r"[^a-z0-9]", "", j["title"].lower())) in seen: continue
            j.update(company=slug, ats=got[0], level="entry" if ENTRY.search(j["title"]) else "open")
            cands.append(j)
    if WD.exists() and "--no-workday" not in sys.argv:
        for co, (host, tenant, site) in {k: v for k, v in json.loads(WD.read_text(encoding="utf-8")).items() if not k.startswith("_")}.items():
            norm = re.sub(r"[^a-z0-9]", "", co.lower()); got = []
            try: got = list(workday(co, host, tenant, site, max_days))
            except Exception: pass
            if not got: silent.append(co + "(workday)"); continue
            answered[co] = ("workday", len(got))
            if probe_only or norm in skip_co: continue
            keep = []
            for j in got:
                if not INCLUDE.search(j["title"]) or EXCLUDE.search(j["title"]) or not us_ok(j["location"]): continue
                if (norm, re.sub(r"[^a-z0-9]", "", j["title"].lower())) in seen: continue
                keep.append(j)
            keep.sort(key=lambda j: (not ENTRY.search(j["title"]), j["age"]))
            for j in keep[:per_co]:
                wd_detail(j)
                if len(j.get("desc", "")) < 200: continue   # description fetch failed: skip rather than create an empty job
                if j.get("country") and "united states" not in j["country"].lower(): continue
                j.update(company=co, ats="workday", level="entry" if ENTRY.search(j["title"]) else "open"); cands.append(j)
    if "--google" in sys.argv:
        try: gj = list(google(max_days))
        except Exception: gj = []
        if not gj: silent.append("google")
        else:
            answered["google"] = ("google", len(gj))
            keep = [j for j in gj if INCLUDE.search(j["title"]) and not EXCLUDE.search(j["title"])]
            keep.sort(key=lambda j: (not ENTRY.search(j["title"]), j["age"]))
            for j in keep[:per_co]:
                j.update(company="Google", ats="google", level="entry" if ENTRY.search(j["title"]) else "open"); cands.append(j)
    print("answered:", ", ".join(f"{s}({a},{n})" for s, (a, n) in answered.items()) or "none")
    print("no board found for:", ", ".join(silent) or "none")
    if probe_only: return
    cands.sort(key=lambda j: (j["level"] != "entry", j["company"]))
    per = {}; kept = []
    for j in cands:   # at most 3 open roles per company so one big company cannot flood the queue (entry-level titles always kept)
        per[j["company"]] = per.get(j["company"], 0) + 1
        if j["level"] == "entry" or per[j["company"]] <= 3: kept.append(j)
    cands = kept
    OUT.mkdir(exist_ok=True)
    (OUT / "discover_candidates.json").write_text(json.dumps([{k: v for k, v in j.items() if k != "desc"} for j in cands], indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"skipped companies already applied to: {len(skip_co)} | candidates: {len(cands)} (entry-level titled: {sum(j['level'] == 'entry' for j in cands)})")
    for j in cands[:60]: print(f"  [{j['level']:5}] {j['company']:<14} {j['title'][:56]:<56} | {j['location'][:34]}")
    if not write: return
    made = 0
    for j in cands:
        if made >= cap: break
        jid = re.sub(r"[^A-Za-z0-9_-]", "", f"{j['ats'][0]}_{j['company']}_{j['id']}")[:60]
        d = JOBS / jid
        if d.exists(): continue
        d.mkdir(parents=True)
        job = {"id": jid, "url": j["url"], "title": j["title"], "company": j["company"],
               "header_text": f"{j['company']}\n{j['title']}\n{j['location']}\nFound on the company's own careers board ({j['ats']})",
               "apply_type": "external", "apply_url": j["url"], "description": j["desc"][:12000],
               "fetched_at": datetime.now().isoformat(timespec="seconds"), "status": "new", "note": "", "source": f"careers:{j['ats']}"}
        (d / "job.json").write_text(json.dumps(job, indent=2, ensure_ascii=False), encoding="utf-8"); made += 1
    print(f"created {made} job folder(s) with status new")


if __name__ == "__main__":
    main()
