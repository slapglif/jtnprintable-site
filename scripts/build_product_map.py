#!/usr/bin/env python3
"""Build the guide-entry -> real product-page URL mapping.

Every URL is one of the site's own product pages: a page that carries exactly one
Etsy listing id and an <h1> naming that listing. An entry's first product is its
own collection page ("collection"); the rest are the other collections already
authored for the same room ("same-room"), ordered by a rotation so no two entries
of a room lead with the same product. Products are de-duplicated by listing id -
two pages backed by one listing are the same product and would be a fake second
link.

Only a room's own 6 collections are candidates, so a page can never be linked
from a room it was not authored for.

Writes data/guides/room-collection-product-map.json. Idempotent: a second run is
byte-identical.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "guides", "room-collection-guides.json")
OUT = os.path.join(ROOT, "data", "guides", "room-collection-product-map.json")
BASE = "https://jtnprintable.com"
MAX_PRODUCTS = 6
MIN_PRODUCTS = 3

# Why each extra product is worth a second slot; the product's own H1 supplies the
# subject, so the caption stays specific.
SLOT_REASON = [
    "the set this guide is built around",
    "same room, different subject - pairs with the hero set without repeating the motif",
    "a darker wall to balance the lighter pieces",
    "a quieter option for the wall opposite",
    "for the secondary wall or a shorter run of frames",
    "to anchor the first wall while the hero set takes the second",
]


def page_facts(slug):
    path = os.path.join(ROOT, slug, "index.html")
    if not os.path.exists(path):
        raise SystemExit(f"missing page: {path}")
    html = open(path, encoding="utf-8", errors="replace").read()
    m = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S)
    h1 = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", m.group(1) if m else "")).strip()
    ids = sorted(set(re.findall(r"etsy\.com/listing/(\d+)", html)))
    if not h1:
        raise SystemExit(f"empty h1: {slug}")
    if len(ids) != 1:
        raise SystemExit(f"{slug}: expected exactly 1 Etsy listing id, found {len(ids)}")
    return h1, ids[0]


def main():
    data = json.load(open(SRC, encoding="utf-8"))
    entries = data["entries"]
    taxonomy = {t["slug"] for t in data["collection_taxonomy"]}

    by_room = {}
    for e in entries:
        by_room.setdefault(e["room"], []).append(e)

    out = []
    for e in entries:
        room = by_room[e["room"]]
        i = room.index(e)
        # own collection first, then the room's other collections in rotation
        order = [room[(i + k) % len(room)] for k in range(len(room))]
        products, seen = [], set()
        for cand in order:
            slug = cand["collection_slug"]
            if slug not in taxonomy:
                raise SystemExit(f"{slug}: not a product page (missing from collection_taxonomy)")
            h1, lid = page_facts(slug)
            if lid in seen:
                continue
            seen.add(lid)
            products.append(
                {
                    "url": f"{BASE}/{slug}/",
                    "page_slug": slug,
                    "title": h1,
                    "listing_id": lid,
                    "relation": "collection" if slug == e["collection_slug"] else "same-room",
                    "caption": f"{h1} - {SLOT_REASON[len(products)]}.",
                }
            )
            if len(products) == MAX_PRODUCTS:
                break
        if len(products) < MIN_PRODUCTS:
            raise SystemExit(
                f"{e['slug']}: only {len(products)} distinct products in room '{e['room']}'"
            )
        out.append(
            {
                "slug": e["slug"],
                "room": e["room"],
                "collection_slug": e["collection_slug"],
                "products": products,
            }
        )

    doc = {
        "schema": 1,
        "base_url": BASE,
        "source": "data/guides/room-collection-guides.json",
        "rules": {
            "url_type": "own-host product page (one Etsy listing per page), never a hub or category page",
            "first_product": "the entry's own collection page, relation=collection",
            "filler": "other collections authored for the same room, relation=same-room",
            "dedupe": "by Etsy listing id - one listing yields one link",
            "count": f"{MIN_PRODUCTS}-{MAX_PRODUCTS} per entry",
        },
        "entries": out,
    }
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    n = sum(len(e["products"]) for e in out)
    print(f"wrote {OUT}: {len(out)} entries, {n} product links, "
          f"{len({p['listing_id'] for e in out for p in e['products']})} distinct listings")
    return 0


if __name__ == "__main__":
    sys.exit(main())
