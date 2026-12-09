"""Application outcomes from email (rejections, interview steps, actions needed), stored per job and in output/outcomes.json.

  python pipeline/outcomes.py merge <file.json>   merge a list of found emails into the jobs (written by the INBOX CHECK task or by hand)
  python pipeline/outcomes.py list                 print every recorded outcome
  python pipeline/outcomes.py alerts               print what is new since the last call (new outcomes + new accepted connections)

Each found email: {"company": "...", "title_hint": "...", "type": "rejected|interview|action_needed|received|offer",
                   "date": "YYYY-MM-DD", "subject": "...", "summary": "one line", "thread_url": "...", "thread_id": "..."}
The job's status stays 'applied'; job.json gets "outcome", "outcome_at", "outcome_note", "outcome_url" (latest meaningful one wins:
offer > interview/action_needed > rejected > received).
"""
import json, re, sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JOBS = ROOT / "jobs"
STORE = ROOT / "output" / "outcomes.json"
SEEN = ROOT / "output" / "alerts_seen.json"
RANK = {"received": 0, "rejected": 1, "action_needed": 2, "interview": 3, "offer": 4}
ALIAS = {"irc": "international rescue committee", "usehatchapp": "hatch", "fullstack labs": "fullstack", "fullstacklabs": "fullstack"}


def norm(s):
    s = (s or "").lower()
    for k, v in ALIAS.items(): s = s.replace(k, v)
    return re.sub(r"[^a-z0-9]", "", s)


def load(p, default):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def find_job(company, hint=""):
    """applied job whose company matches; if several, the one whose title shares most words with the hint"""
    c = norm(company); best = None
    for f in JOBS.glob("*/job.json"):
        j = json.loads(f.read_text(encoding="utf-8"))
        if j.get("status") not in ("applied", "ready_to_submit"): continue
        jc = norm(j.get("company"))
        if not jc or not (jc == c or jc in c or c in jc): continue
        score = len(set(re.findall(r"[a-z]+", (hint or "").lower())) & set(re.findall(r"[a-z]+", j.get("title", "").lower())))
        if best is None or score > best[0]: best = (score, f, j)
    return (best[1], best[2]) if best else (None, None)


def merge(path):
    found = json.loads(Path(path).read_text(encoding="utf-8"))
    store = load(STORE, []); have = {(x.get("thread_id"), x.get("type")) for x in store}
    added = unmatched = 0
    for e in found:
        if (e.get("thread_id"), e.get("type")) in have: continue
        f, j = find_job(e.get("company", ""), e.get("title_hint", ""))
        e["job_id"] = j["id"] if j else None
        e["recorded_at"] = datetime.now().isoformat(timespec="minutes")
        store.append(e); added += 1
        if not j: unmatched += 1; continue
        if j.get("status") == "ready_to_submit":  # an email from the employer means the user submitted it
            j["status"], j["applied_at"] = "applied", j.get("applied_at") or (e.get("date", "") + "T00:00")
        cur = j.get("outcome")
        if cur is None or RANK.get(e["type"], 0) >= RANK.get(cur, 0):
            j["outcome"], j["outcome_at"] = e["type"], e.get("date", "")
            j["outcome_note"], j["outcome_url"] = e.get("summary", "")[:200], e.get("thread_url", "")
            f.write_text(json.dumps(j, indent=2, ensure_ascii=False), encoding="utf-8")
    STORE.parent.mkdir(exist_ok=True); STORE.write_text(json.dumps(store, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"added": added, "unmatched": unmatched, "total": len(store)}))


def list_all():
    for x in load(STORE, []): print(f"{x.get('date', '')} | {x['type']:<13} | {x.get('company', '')} | {x.get('summary', '')[:90]}")


def alerts():
    """new outcomes and newly accepted connections since the last call (for the chat report)"""
    seen = load(SEEN, {"outcomes": [], "accepts": []})
    out = [x for x in load(STORE, []) if x.get("thread_id") not in seen["outcomes"] and x["type"] != "received"]
    sent_p = ROOT / "output" / "outreach" / "sent.json"
    sent = json.loads(sent_p.read_bytes().decode("utf-8", "replace")) if sent_p.exists() else []
    acc = [x for x in sent if x.get("accepted") and x.get("profile_url") not in seen["accepts"]]
    print(json.dumps({"outcomes": out, "accepted": [{k: x.get(k) for k in ("name", "company", "title", "profile_url", "accepted_at")} for x in acc]}, ensure_ascii=False, indent=1))
    if "--mark" in sys.argv:
        seen["outcomes"] += [x.get("thread_id") for x in out]; seen["accepts"] += [x.get("profile_url") for x in acc]
        SEEN.write_text(json.dumps(seen, indent=1), encoding="utf-8")


if __name__ == "__main__":
    c = sys.argv[1] if len(sys.argv) > 1 else ""
    if c == "merge": merge(sys.argv[2])
    elif c == "list": list_all()
    elif c == "alerts": alerts()
    else: print(__doc__)
