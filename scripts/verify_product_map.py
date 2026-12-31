#!/usr/bin/env python3
"""Verify data/guides/room-collection-product-map.json.

Offline (default) re-derives every product page from disk and fails on: an entry
missing or duplicated, a product count outside 3-6, a first product that is not
the entry's own collection, two products backed by one Etsy listing, a URL that
does not match its page slug, a page that is not a product page, a page whose
live H1/listring id disagrees with the map, or a caption that names nothing.

--live additionally GETs every unique URL and requires HTTP 200.

Three negative controls run on every invocation: a hub-page URL, a dropped
product and a duplicated listing id must each be rejected.

Exit 0 only when everything passes.
"""
import copy
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "guides", "room-collection-guides.json")
MAP = os.path.join(ROOT, "data", "guides", "room-collection-product-map.json")
BASE = "https://jtnprintable.com"
UA = "Mozilla/5.0 (compatible; jtnprintable-map-verifier/1.0)"


def page_facts(slug):
    html = open(os.path.join(ROOT, slug, "index.html"), encoding="utf-8", errors="replace").read()
    m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
    h1 = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", m.group(1) if m else "")).strip()
    return h1, sorted(set(re.findall(r"etsy\.com/listing/(\d+)", html)))


def check(doc, guides):
    """Raise AssertionError on the first structural defect."""
    tax = {t["slug"] for t in guides["collection_taxonomy"]}
    want = [e["slug"] for e in guides["entries"]]
    got = [e["slug"] for e in doc["entries"]]
    assert got == want, f"entry list mismatch: {len(got)} vs {len(want)}"
    assert len(set(got)) == len(got), "duplicate entry slug"

    by_slug = {e["slug"]: e for e in guides["entries"]}
    for e in doc["entries"]:
        g = by_slug[e["slug"]]
        assert e["room"] == g["room"], e["slug"]
        assert e["collection_slug"] == g["collection_slug"], e["slug"]
        ps = e["products"]
        assert 3 <= len(ps) <= 6, f"{e['slug']}: {len(ps)} products"
        assert ps[0]["relation"] == "collection", f"{e['slug']}: first is not the collection"
        assert ps[0]["page_slug"] == g["collection_slug"], f"{e['slug']}: first is not its own collection"
        ids = [p["listing_id"] for p in ps]
        assert len(set(ids)) == len(ids), f"{e['slug']}: duplicate listing id -> same product twice"
        for p in ps:
            slug = p["page_slug"]
            assert slug in tax, f"{e['slug']}: {slug} is not a product page"
            assert p["url"] == f"{BASE}/{slug}/", f"{p['url']} != canonical page URL"
            h1, lids = page_facts(slug)
            assert lids == [p["listing_id"]], f"{slug}: listing id {lids} != {p['listing_id']}"
            assert p["title"] == h1, f"{slug}: H1 drift"
            assert p["caption"].startswith(h1), f"{slug}: caption names no subject"
            assert 20 <= len(p["caption"]) <= 200, f"{slug}: caption length"
    return True


def negative_controls(doc, guides):
    caught = 0
    bad = copy.deepcopy(doc)
    bad["entries"][0]["products"][1] = dict(
        bad["entries"][0]["products"][1],
        page_slug="printable-wall-art-by-room",
        url=f"{BASE}/printable-wall-art-by-room/",
    )
    try:
        check(bad, guides)
    except (AssertionError, FileNotFoundError):
        caught += 1
    bad = copy.deepcopy(doc)
    del bad["entries"][0]["products"][2:]  # leave 2 -> below the 3 minimum
    try:
        check(bad, guides)
    except AssertionError:
        caught += 1
    bad = copy.deepcopy(doc)
    bad["entries"][0]["products"][1]["listing_id"] = bad["entries"][0]["products"][0]["listing_id"]
    try:
        check(bad, guides)
    except AssertionError:
        caught += 1
    assert caught == 3, f"negative controls: {caught}/3 caught"
    return caught


def live(urls):
    import urllib.request

    def one(u):
        req = urllib.request.Request(u, method="GET", headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return u, r.getcode(), len(r.read())
        except Exception as exc:  # noqa: BLE001 - status is the evidence
            code = getattr(exc, "code", None) or type(exc).__name__
            return u, code, 0

    with ThreadPoolExecutor(max_workers=8) as pool:
        return sorted(pool.map(one, urls))


def main():
    live_mode = "--live" in sys.argv[1:]
    guides = json.load(open(SRC, encoding="utf-8"))
    doc = json.load(open(MAP, encoding="utf-8"))
    check(doc, guides)
    controls = negative_controls(doc, guides)
    per_entry = [len(e["products"]) for e in doc["entries"]]
    print(f"offline OK: {len(doc['entries'])} entries, "
          f"{sum(per_entry)} links ({min(per_entry)}-{max(per_entry)} per entry), "
          f"3/3 negative controls caught")

    if live_mode:
        urls = sorted({p["url"] for e in doc["entries"] for p in e["products"]})
        rows = live(urls)
        bad = [(u, c) for u, c, _ in rows if c != 200]
        for u, c, n in rows:
            print(f"  {c}  {u}  ({n} bytes)")
        print(f"live: {len(rows) - len(bad)}/{len(rows)} URLs returned 200")
        assert not bad, f"non-200: {bad}"
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
