#!/usr/bin/env python3
"""Drive one AI-answer surface through the Camofox stealth browser and save raw answers.

Usage:
    python probe/run_citation_probe.py --assistant bing_ai_mode
    python probe/run_citation_probe.py --assistant brave_ask --prompts 3-5
    python probe/run_citation_probe.py --assistant google_ai_mode --force

Nothing is inferred here: the page's own body text and every citation href are stored
exactly as served, one file per (assistant, prompt) under probe/raw/. Verdicts are computed
later by probe/build_citation_log.py so a re-run never inherits an old judgement.
"""
import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request

CAMOFOX = os.environ.get("CAMOFOX_BASE", "http://127.0.0.1:9377")
KEY = os.environ.get("CAMOFOX_KEY", "proofkey_local_only_not_a_secret_0001")
USER = "citation-probe"

ASSISTANTS = {
    "google_ai_mode": {
        "label": "Google AI Mode (signed out)",
        "model": "not disclosed",
        "url": "https://www.google.com/ai?q={q}",
        "wait": 14,
        # Google renders its source chips without href attributes, so this surface can
        # only be judged on the answer text; url_cited stays false unless a host appears in it.
        "citations_in_dom": False,
    },
    "bing_ai_mode": {
        "label": "Microsoft Bing AI Mode / Copilot (signed out)",
        "model": "not disclosed",
        "url": "https://www.bing.com/copilotsearch?q={q}&FORM=CSSCOP",
        "wait": 16,
        "citations_in_dom": True,
    },
    "brave_ask": {
        "label": "Brave Ask / Leo (signed out)",
        "model": "not disclosed",
        "url": "https://search.brave.com/ask?q={q}&source=web",
        "wait": 18,
        "citations_in_dom": True,
    },
}

INTERNAL = ("google.", "gstatic", "bing.com", "microsoft.com", "msn.com", "brave.com")


def call(method, path, payload=None, timeout=180):
    req = urllib.request.Request(
        str(CAMOFOX) + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        method=method,
        headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read().decode("utf-8", "replace")
    try:
        return json.loads(body)
    except ValueError:
        return {"raw": body[:500]}


def ev(tid, expr):
    return call("POST", "/tabs/%s/evaluate" % tid, {"userId": USER, "expression": expr}).get("result")


def parse_prompts(spec, total):
    if not spec:
        return list(range(1, total + 1))
    ids = set()
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            ids.update(range(int(a), int(b) + 1))
        elif part:
            ids.add(int(part))
    return sorted(i for i in ids if 1 <= i <= total)


def run(slug, pid, prompt, force):
    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "raw")
    os.makedirs(out_dir, exist_ok=True)
    fn = os.path.join(out_dir, "%s_p%d.json" % (slug, pid))
    if os.path.exists(fn) and not force:
        print("skip (already recorded) %s" % os.path.basename(fn))
        return
    cfg = ASSISTANTS[slug]
    tab = call("POST", "/tabs", {"userId": USER, "sessionKey": slug,
                                 "url": str(cfg["url"]).format(q=urllib.parse.quote(prompt))})
    tid = tab.get("tabId")
    if not tid:
        json.dump({"assistant": slug, "assistant_label": cfg["label"], "prompt_id": pid,
                   "prompt": prompt, "error": "tab_open_failed", "detail": tab},
                  open(fn, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
        print("p%-2d %-16s ERROR tab_open_failed" % (pid, slug))
        return
    try:
        call("POST", "/tabs/%s/wait" % tid, {"userId": USER, "timeout": 30})
        deadline = time.time() + cfg["wait"] + 25
        last = -1
        while time.time() < deadline:
            time.sleep(4)
            n = ev(tid, "document.body.innerText.length") or 0
            if n > 800 and n == last:
                break
            last = n
        body = ev(tid, "document.body.innerText") or ""
        raw = ev(tid, "JSON.stringify([...document.querySelectorAll('a[href]')].map(a=>a.getAttribute('href')))") or "[]"
        try:
            hrefs = json.loads(raw)
        except ValueError:
            hrefs = []
        urls = []
        for h in hrefs:
            if not h:
                continue
            if h.startswith("/url?q=") or h.startswith("/url?url="):
                h = urllib.parse.unquote(h.split("=", 1)[1].split("&")[0])
            if h.startswith("/") or h == "#" or any(d in h for d in INTERNAL):
                continue
            if h not in urls:
                urls.append(h)
        rec = {
            "assistant": slug,
            "assistant_label": cfg["label"],
            "assistant_model": cfg["model"],
            "citations_in_dom": cfg["citations_in_dom"],
            "prompt_id": pid,
            "prompt": prompt,
            "retrieved_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "url": ev(tid, "location.href"),
            "title": ev(tid, "document.title"),
            "answer": body,
            "cited_urls": urls,
        }
        with open(fn, "w", encoding="utf-8") as f:
            json.dump(rec, f, indent=2, ensure_ascii=False)
        print("p%-2d %-16s %5d chars %2d citation urls" % (pid, slug, len(body), len(urls)))
    finally:
        call("DELETE", "/tabs/%s" % tid, {"userId": USER})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--assistant", required=True, choices=sorted(ASSISTANTS))
    ap.add_argument("--prompts", default="", help="e.g. 1-8 or 1,3,5 (default: all)")
    ap.add_argument("--force", action="store_true", help="re-record rows that already exist")
    ap.add_argument("--gap", type=float, default=5.0, help="seconds between prompts")
    args = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    prompts = json.load(open(os.path.join(here, "prompts.json"), encoding="utf-8"))["prompts"]
    if len(prompts) != 8:
        sys.exit("prompts.json must carry exactly 8 prompts, found %d" % len(prompts))
    for pid in parse_prompts(args.prompts, len(prompts)):
        run(args.assistant, pid, next(p["text"] for p in prompts if p["id"] == pid), args.force)
        time.sleep(args.gap)


if __name__ == "__main__":
    main()
