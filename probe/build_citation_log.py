#!/usr/bin/env python3
"""Build the dated citation log from probe/raw/*.json.

Usage: python probe/build_citation_log.py [--date YYYY-MM-DD]

Verdicts are computed here, never typed by hand:
  ERROR      the surface returned no usable answer (tab failure, block page, < 300 chars)
  CITED      a store URL appears in the answer text or in the surface's own citation list
  NOT CITED  a real answer came back with no store URL
Writes probe/citation-probe-<date>.json and prints the per-assistant tally.
"""
import argparse
import glob
import json
import os
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

STORE_HOSTS = ("jtnprintable.com", "slapglif.github.io/jtnprintable-site")
NAMED = re.compile(r"jtn\s*printable|jtnprintable", re.I)
MIN_ANSWER = 300
# A bot-wall or product error is an ERROR row even when the block page is long.
BLOCK = ("unusual traffic", "our systems have detected", "just a moment", "performing security verification",
         "verifying you're not a bot", "an unexpected error occurred", "sign up and repeat your request",
         "sign in to continue using", "captcha")


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=datetime.now(ZoneInfo("America/New_York")).strftime("%Y-%m-%d"))
    args = ap.parse_args()

    prompts = {p["id"]: p for p in json.load(open(os.path.join(here, "prompts.json"), encoding="utf-8"))["prompts"]}
    raws = sorted(glob.glob(os.path.join(here, "raw", "*.json")))
    rows = []
    for path in raws:
        try:
            rec = json.load(open(path, encoding="utf-8"))
        except ValueError:
            print("unreadable raw file, skipped:", path)
            continue
        pid = rec.get("prompt_id")
        if pid not in prompts:
            print("raw file with unknown prompt id, skipped:", os.path.basename(path))
            continue
        answer = rec.get("answer") or ""
        urls = rec.get("cited_urls") or []
        hits = [u for u in urls if any(h in u for h in STORE_HOSTS)]
        in_text = any(h in answer for h in STORE_HOSTS)
        low = answer.lower()
        blocked = any(m in low for m in BLOCK)
        if rec.get("error") or blocked or len(answer.strip()) < MIN_ANSWER:
            verdict = "ERROR"
        elif hits or in_text:
            verdict = "CITED"
        else:
            verdict = "NOT CITED"
        rows.append({
            "date": datetime.fromisoformat(rec["retrieved_utc"].replace("Z", "+00:00"))
                            .astimezone(ZoneInfo("America/New_York"))
                            .strftime("%Y-%m-%d"),
            "assistant": rec["assistant"],
            "assistant_label": rec.get("assistant_label", ""),
            "assistant_model": rec.get("assistant_model", "not disclosed"),
            "prompt_id": pid,
            "prompt": rec.get("prompt") or prompts[pid]["text"],
            "answer": answer if len(answer) <= 4000 else answer[:4000] + " [...truncated, full text in raw_file]",
            "raw_file": os.path.relpath(path, os.path.dirname(here)).replace("\\", "/"),
            "retrieved_utc": rec.get("retrieved_utc"),
            "named_store": bool(NAMED.search(answer)),
            "url_cited": bool(hits or in_text),
            "cited_url": hits[0] if hits else (next((h for h in STORE_HOSTS if h in answer), None)),
            "cited_urls_all": [u for u in urls if u and u != "#"][:25],
            "citations_in_dom": rec.get("citations_in_dom", True),
            "verdict": verdict,
        })

    rows.sort(key=lambda r: (r["assistant"], r["prompt_id"]))
    out = {
        "probe": "jtnprintable-ai-citation-probe",
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "date_local": args.date,
        "store_under_test": "jtnprintable.com (JTNPrintableCo, printable gallery-wall art, digital download)",
        "match_rule": "CITED only when jtnprintable.com or slapglif.github.io/jtnprintable-site appears in the answer text or the surface's citation list",
        "row_count": len(rows),
        "rows": rows,
    }
    dest = os.path.join(here, "citation-probe-%s.json" % args.date)
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)

    tally = defaultdict(Counter)
    for r in rows:
        tally[r["assistant"]][r["verdict"]] += 1
    print("wrote", dest, "rows:", len(rows))
    for a in sorted(tally):
        c = tally[a]
        valid = c["CITED"] + c["NOT CITED"]
        rate = "%.0f%%" % (100.0 * c["CITED"] / valid) if valid else "n/a"
        print("  %-16s CITED %d  NOT CITED %d  ERROR %d  citation rate %s" % (a, c["CITED"], c["NOT CITED"], c["ERROR"], rate))
    tot = Counter(r["verdict"] for r in rows)
    valid = tot["CITED"] + tot["NOT CITED"]
    print("  OVERALL        CITED %d  NOT CITED %d  ERROR %d  citation rate %s  (rows %d)"
          % (tot["CITED"], tot["NOT CITED"], tot["ERROR"],
             "%.1f%%" % (100.0 * tot["CITED"] / valid) if valid else "n/a", len(rows)))


if __name__ == "__main__":
    main()
