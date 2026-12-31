#!/usr/bin/env python3
"""Verify the room x collection guide data file.

Read-only. Exits non-zero on any failed check. Also runs a negative control that
injects a duplicate style_notes and an invented collection name and asserts the
checks catch both, so a passing run is evidence the checks can fail.

    python3 scripts/verify_guide_data.py [path-to-json]
"""
import html
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DATA = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "data" / "guides" / "room-collection-guides.json"

ROOMS = {
    "living room", "kitchen", "home office", "nursery", "bathroom", "entryway",
    "bedroom", "dining room", "outdoor patio", "laundry", "game room", "craft room",
}
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)


def sentences(text):
    # sentence = run of words ended by . ! or ? ; abbreviations are not used in the copy
    return [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]


def dups(values):
    seen, out = set(), set()
    for v in values:
        if v in seen:
            out.add(v)
        seen.add(v)
    return sorted(out)


def page_h1(slug):
    p = REPO / slug / "index.html"
    if not p.is_file():
        return None
    m = re.search(r"<h1[^>]*>(.*?)</h1>", p.read_text(encoding="utf-8", errors="replace"), re.S | re.I)
    return html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip() if m else ""


def validate(doc):
    """Return a list of failure strings for a parsed document."""
    errs = []
    entries = doc.get("entries") or []
    tax = doc.get("collection_taxonomy") or []

    if len(entries) < 60:
        errs.append(f"entry count {len(entries)} < 60")

    names = [t["name"] for t in tax]
    if len(set(names)) != len(names):
        errs.append(f"duplicate taxonomy names: {dups(names)}")
    for t in tax:
        h1 = page_h1(t["slug"])
        if h1 is None:
            errs.append(f"taxonomy page missing: {t['slug']}/index.html")
            continue
        if not h1:
            errs.append(f"taxonomy page has empty h1: {t['slug']}")
            continue
        have = set(re.findall(r"[a-z0-9]+", (h1 + " " + t["slug"]).lower()))
        missing = [w for w in re.findall(r"[a-z0-9]+", t["name"].lower()) if w not in have]
        if missing:
            errs.append(f"taxonomy name not anchored to page: {t['name']} ({','.join(missing)})")
        if t.get("page") != f"/{t['slug']}/":
            errs.append(f"taxonomy page path mismatch for {t['name']}")

    for key in ("style_notes", "intro_paragraph", "meta_description"):
        vals = [e[key] for e in entries]
        for d in dups(vals):
            errs.append(f"duplicate {key}: {d[:60]!r}")

    pairs = [(e["room"], e["collection"]) for e in entries]
    for p in sorted({p for p in pairs if pairs.count(p) > 1}):
        errs.append(f"duplicate room+collection pair: {p}")

    for e in entries:
        s = e["slug"]
        errs += [f"{s}: bad slug" for _ in [0] if not SLUG_RE.match(s)]
        if e["room"] not in ROOMS:
            errs.append(f"{s}: unknown room {e['room']!r}")
        if e["collection"] not in names:
            errs.append(f"{s}: collection not in taxonomy: {e['collection']!r}")
        if not e["title"].strip():
            errs.append(f"{s}: empty title")
        n = len(e["meta_description"])
        if not 120 <= n <= 160:
            errs.append(f"{s}: meta_description {n} chars")
        w = len(e["intro_paragraph"].split())
        if not 40 <= w <= 80:
            errs.append(f"{s}: intro_paragraph {w} words")
        ns = len(sentences(e["style_notes"]))
        if not 3 <= ns <= 6:
            errs.append(f"{s}: style_notes {ns} sentences")

    for t in tax:
        if t["name"] not in {e["collection"] for e in entries}:
            pass  # a collection without a guide is allowed; only entries are constrained
    return errs


doc = json.loads(DATA.read_text(encoding="utf-8"))
fails = validate(doc)

# negative controls: each mutation must be caught, or the checks prove nothing
import copy
mut = copy.deepcopy(doc)
mut["entries"][1]["style_notes"] = mut["entries"][0]["style_notes"]
if not any("duplicate style_notes" in f for f in validate(mut)):
    fails.append("negative control FAILED: duplicated style_notes was not caught")
mut = copy.deepcopy(doc)
mut["entries"][0]["collection"] = "Nonexistent Farmhouse Collection"
if not any("collection not in taxonomy" in f for f in validate(mut)):
    fails.append("negative control FAILED: invented collection was not caught")
mut = copy.deepcopy(doc)
mut["entries"][0]["meta_description"] = "too short"
if not any("meta_description" in f for f in validate(mut)):
    fails.append("negative control FAILED: short meta_description was not caught")

entries = doc["entries"]
rooms = {}
for e in entries:
    rooms[e["room"]] = rooms.get(e["room"], 0) + 1
print(f"file        : {DATA}")
print(f"entries     : {len(entries)}")
print(f"taxonomy    : {len(doc['collection_taxonomy'])} collections, "
      f"{len({e['collection'] for e in entries})} used by entries")
print(f"rooms       : {len(rooms)} -> " + ", ".join(f"{k} {v}" for k, v in sorted(rooms.items())))
print(f"unique      : slugs {len({e['slug'] for e in entries})}, "
      f"style_notes {len({e['style_notes'] for e in entries})}, "
      f"intro {len({e['intro_paragraph'] for e in entries})}, "
      f"meta {len({e['meta_description'] for e in entries})}")
print(f"meta chars  : {min(len(e['meta_description']) for e in entries)}-{max(len(e['meta_description']) for e in entries)}")
print(f"intro words : {min(len(e['intro_paragraph'].split()) for e in entries)}-{max(len(e['intro_paragraph'].split()) for e in entries)}")
print("negative controls: 3/3 caught" if not fails else "")
if fails:
    print(f"\nFAIL ({len(fails)}):")
    for f in fails:
        print("  -", f)
    sys.exit(1)
print("PASS: all checks green")
