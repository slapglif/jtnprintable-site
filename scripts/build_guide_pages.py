#!/usr/bin/env python3
"""Render the room x collection guide pages and the /guides hub from ONE data file.

The template lives here; every word a reader sees about a guide comes from
data/guides/room-collection-guides.json. Product rows resolve to the Etsy listing
each collection page already links, with its title/price/caption taken from the
live-feed catalogue in llms.txt - so a product row cannot describe a listing the
shop does not run.

    python scripts/build_guide_pages.py          # write guides/<slug>/index.html + guides/index.html
    python scripts/build_guide_pages.py --check  # render in memory, verify, write nothing

Exit 0 only when every page rendered and every emitted internal URL resolves.
"""
import json
import os
import re
import sys
import html
from urllib.parse import urlsplit, urlencode, urlunsplit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://jtnprintable.com"
DATA = os.path.join(ROOT, "data", "guides", "room-collection-guides.json")
CATALOGUE = os.path.join(ROOT, "llms.txt")
OUT = os.path.join(ROOT, "guides")
UTM = {"utm_source": "jtnprintable_site", "utm_medium": "organic",
       "utm_campaign": "100k_etsy_visitors"}

HEAD = ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">')
FOOT = ('<footer class="footer">JTN Printable &mdash; buyer guides for JTNPrintableCo '
        'digital wall art.</footer></body></html>')
NOTICE = ('<p class="notice">Digital download only. Etsy handles checkout and file delivery. '
          'No physical product is shipped.</p>')


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def esc(s):
    return html.escape(s, quote=True)


def room_slug(room):
    return re.sub(r"[^a-z0-9]+", "-", room.lower()).strip("-")


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]


def paragraphs(text, per_para=2):
    ss = sentences(text)
    return [" ".join(ss[i:i + per_para]) for i in range(0, len(ss), per_para)]


def load_catalogue():
    """listing_id -> {title, url, price, desc} from the generated Shop catalogue."""
    src = read(CATALOGUE)
    i = src.find("## Shop catalogue")
    if i < 0:
        sys.exit("llms.txt has no '## Shop catalogue' section; run scripts/update_discovery.py")
    rows = {}
    pat = re.compile(r"- \[(.+?)\]\((https://www\.etsy\.com/listing/(\d+)/[^)]*)\): "
                     r"\$([\d.]+) USD - (.+)")
    for m in pat.finditer(src[i:]):
        rows[m.group(3)] = {"title": m.group(1), "url": m.group(2),
                            "price": "$%s USD" % m.group(4), "desc": m.group(5).strip()}
    return rows


def load_collections(data):
    """collection_slug -> page facts read off its own HTML (listing id, image, alt)."""
    out = {}
    for t in data["collection_taxonomy"]:
        p = os.path.join(ROOT, t["slug"], "index.html")
        if not os.path.isfile(p):
            sys.exit("collection page missing on disk: %s/index.html" % t["slug"])
        h = read(p)
        ids = re.findall(r"etsy\.com/listing/(\d+)", h)
        img = re.search(r'<meta property="og:image" content="([^"]+)"', h)
        alt = re.search(r'<meta property="og:image:alt" content="([^"]+)"', h)
        out[t["slug"]] = {"name": t["name"], "url": t["page"],
                          "listing_id": ids[0] if ids else None,
                          "image": img.group(1) if img else None,
                          "image_alt": alt.group(1) if alt else None}
    return out


def etsy_link(url, content):
    """Add the site's four UTM tags, keeping any the catalogue URL already carries."""
    parts = urlsplit(url)
    q = dict(re.findall(r"([^=&]+)=([^&]*)", parts.query))
    q.setdefault("utm_source", UTM["utm_source"])
    q.setdefault("utm_medium", UTM["utm_medium"])
    q.setdefault("utm_campaign", UTM["utm_campaign"])
    q.setdefault("utm_content", content)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(q), parts.fragment))


def rel_prefix(depth):
    return "../" * depth


def crumbs_ld(items):
    els = ",".join(
        '{"@type":"ListItem","position":%d,"name":"%s","item":"%s"}'
        % (i + 1, esc(name), esc(url)) for i, (name, url) in enumerate(items))
    return ('<script type="application/ld+json">{"@context":"https://schema.org",'
            '"@type":"BreadcrumbList","itemListElement":[%s]}</script>' % els)


def trail(items):
    lis = []
    for i, (name, url) in enumerate(items):
        if url is None:
            lis.append('<li aria-current="page">%s</li>' % esc(name))
        else:
            lis.append('<li><a href="%s">%s</a></li>' % (esc(url), esc(name)))
    return ('<nav class="breadcrumbs" aria-label="Breadcrumb"><ol>%s</ol></nav>'
            % "".join(lis))


def header(prefix):
    return ('<header><a href="%s">JTN Printable</a><nav><a href="%sguides/">Guides</a>'
            '<a href="%sprintable-gallery-wall-sets/">Gallery wall sets</a>'
            '<a href="%show-to-print-printable-wall-art/">Printing guide</a></nav></header>'
            % (prefix, prefix, prefix, prefix))


def product_card(item, catalogue, prefix, own):
    c = catalogue[item["listing_id"]]
    src = item["image"]
    if src.startswith(SITE + "/"):
        src = prefix + src[len(SITE) + 1:]
    alt = item["image_alt"] or c["title"]
    tag = '<p class="eyebrow">This guide&rsquo;s collection</p>' if own else ""
    return ('<div class="card"><a href="%s"><img loading="lazy" decoding="async" src="%s" '
            'alt="%s" width="1000" height="1500"></a><div>%s<h3><a href="%s">%s</a></h3>'
            '<p>%s</p><p><strong>%s</strong></p></div></div>'
            % (esc(item["etsy"]), esc(src), esc(alt), tag, esc(item["etsy"]),
               esc(c["title"]), esc(c["desc"]), esc(c["price"])))


def render_guide(entry, data, coll, catalogue, room_guides):
    slug, depth = entry["slug"], 2
    prefix = rel_prefix(depth)
    room_anchor = "guides/#%s" % room_slug(entry["room"])
    room_url = SITE + "/" + room_anchor
    page_url = "%s/guides/%s/" % (SITE, slug)
    crumbs = [("Home", prefix), ("Guides", prefix + "guides/"),
              (entry["room"].capitalize(), prefix + room_anchor),
              (entry["collection"], prefix + entry["collection_slug"] + "/"),
              (entry["title"], None)]
    ld = [("Home", SITE + "/"), ("Guides", SITE + "/guides/"),
          (entry["room"].capitalize(), room_url),
          (entry["collection"], SITE + entry["collection_url"]),
          (entry["title"], page_url)]
    own = coll[entry["collection_slug"]]
    items = [dict(own, etsy=etsy_link(catalogue[own["listing_id"]]["url"],
                                       "guide_%s_%s" % (slug, own["listing_id"])))]
    for sib in [g["collection_slug"] for g in room_guides if g["collection_slug"] != entry["collection_slug"]]:
        c = coll.get(sib)
        if c and c["listing_id"] in catalogue and c["image"]:
            items.append(dict(c, etsy=etsy_link(
                catalogue[c["listing_id"]]["url"],
                "guide_%s_%s" % (slug, c["listing_id"]))))
    if len(items) < 3:
        sys.exit("guide %s has only %d product links (need 3-6)" % (slug, len(items)))
    items = items[:6]
    cards = "".join(product_card(it, catalogue, prefix, i == 0) for i, it in enumerate(items))
    siblings = "".join('<li><a href="../%s/">%s</a></li>' % (g["slug"], esc(g["title"]))
                       for g in room_guides if g["slug"] != slug)
    body = ("<main><article class=\"prose\">%s<p class=\"eyebrow\">%s &middot; %s</p><h1>%s</h1>"
            "<p class=\"lede\">%s</p><p>%s</p><h2>Style notes</h2>%s"
            "<h2>Pieces from this collection</h2><div class=\"grid\">%s</div>"
            "<h2>More %s guides</h2><ul class=\"link-list\">%s</ul>%s</article></main>"
            % (trail(crumbs), esc(entry["room"]), esc(entry["collection"]), esc(entry["title"]),
               esc(entry["meta_description"]), esc(entry["intro_paragraph"]),
               "".join("<p>%s</p>" % esc(p) for p in paragraphs(entry["style_notes"])),
               cards, esc(entry["room"]), siblings, NOTICE))
    head = (HEAD + "<title>%s | JTN Printable</title>"
            "<meta name=\"description\" content=\"%s\">"
            "<link rel=\"canonical\" href=\"%s\">"
            "<meta property=\"og:type\" content=\"article\">"
            "<meta property=\"og:title\" content=\"%s\">"
            "<meta property=\"og:description\" content=\"%s\">"
            "<meta property=\"og:url\" content=\"%s\">"
            % (esc(entry["title"]), esc(entry["meta_description"]), page_url,
               esc(entry["title"]), esc(entry["meta_description"]), page_url))
    if own["image"]:
        head += ("<meta property=\"og:image\" content=\"%s\">"
                 "<meta property=\"og:image:alt\" content=\"%s\">"
                 "<meta name=\"twitter:image\" content=\"%s\">"
                 % (esc(own["image"]), esc(own["image_alt"] or entry["title"]), esc(own["image"])))
    head += '<link rel="stylesheet" href="%sstyles.css">%s</head>' % (prefix, crumbs_ld(ld))
    return head + "<body>" + header(prefix) + body + FOOT


def render_hub(data, room_guides):
    prefix = rel_prefix(1)
    page_url = SITE + "/guides/"
    rooms = list(room_guides)
    crumbs = [("Home", prefix), ("Guides", None)]
    ld = [("Home", SITE + "/"), ("Guides", page_url)]
    index = "".join('<li><a href="#%s">%s</a></li>' % (room_slug(r), esc(r.capitalize()))
                    for r in rooms)
    sections = "".join(
        '<section id="%s"><h2>%s</h2><ul class="link-list">%s</ul></section>'
        % (room_slug(r), esc(r.capitalize()),
           "".join('<li><a href="%s/">%s</a></li>' % (g["slug"], esc(g["title"]))
                   for g in room_guides[r]))
        for r in rooms)
    body = ("<main><article class=\"prose\">%s<p class=\"eyebrow\">Buyer guides</p>"
            "<h1>Room and collection wall-art guides</h1>"
            "<p>Every room below pairs a layout brief with the JTNPrintableCo collection it "
            "suits: where the frames go, which pieces to choose, how to hang them, and the "
            "listing each guide is about. Pick the room first, then the collection.</p>"
            "<nav aria-label=\"Rooms\"><ul class=\"term-grid\">%s</ul></nav>%s%s</article></main>"
            % (trail(crumbs), index, sections, NOTICE))
    head = (HEAD + "<title>Room and collection wall-art guides | JTN Printable</title>"
            "<meta name=\"description\" content=\"Printable wall-art guides by room: layout, "
            "palette and hanging advice for every JTNPrintableCo collection.\">"
            "<link rel=\"canonical\" href=\"%s\">"
            "<meta property=\"og:type\" content=\"website\">"
            "<meta property=\"og:title\" content=\"Room and collection wall-art guides\">"
            "<meta property=\"og:url\" content=\"%s\">"
            "<link rel=\"stylesheet\" href=\"%sstyles.css\">%s</head>"
            % (page_url, page_url, prefix, crumbs_ld(ld)))
    return head + "<body>" + header(prefix) + body + FOOT


def render_all():
    data = json.loads(read(DATA))
    catalogue = load_catalogue()
    coll = load_collections(data)
    by_room = {}
    for e in data["entries"]:
        by_room.setdefault(e["room"], []).append(e)
    files = {}
    for room, entries in by_room.items():
        for e in entries:
            files[os.path.join("guides", e["slug"], "index.html")] = render_guide(
                e, data, coll, catalogue, entries)
    files[os.path.join("guides", "index.html")] = render_hub(data, by_room)
    return data, files


def check(files):
    """Structural checks that need no network: counts, uniqueness, link resolution."""
    bad = []
    rendered = {rel.replace(os.sep, "/") for rel in files}
    for rel, body in files.items():
        page_dir = os.path.dirname(rel)
        for attr, url in re.findall(r'(href|src)="([^"]+)"', body):
            if re.match(r"https?://", url) or url.startswith("#") or url.startswith("mailto:"):
                continue
            path = url.split("#")[0]
            target = os.path.normpath(os.path.join(page_dir, path)).replace(os.sep, "/")
            if path.endswith("/"):
                target = target + "/index.html"
            if target in rendered or os.path.isfile(os.path.join(ROOT, target)):
                continue
            bad.append("%s -> %s" % (rel, url))
    guides = [r for r in files if r.replace(os.sep, "/").count("/") == 2]
    hub = files[os.path.join("guides", "index.html")]
    style_bodies = []
    for rel in guides:
        m = re.search(r"<h2>Style notes</h2>((?:<p>.*?</p>)+)", files[rel], re.S)
        if not m:
            bad.append("%s: no style-notes paragraphs" % rel)
        else:
            style_bodies.append(m.group(1))
    anchors = set(re.findall(r'<section id="([^"]+)"', hub))
    for rel, body in files.items():
        for a in re.findall(r'href="[^"]*#([^"]+)"', body):
            if a not in anchors:
                bad.append("%s: anchor #%s not on the hub" % (rel, a))
    if len(guides) != len(files) - 1:
        bad.append("guide count %d != %d" % (len(guides), len(files) - 1))
    if len(set(style_bodies)) != len(style_bodies):
        bad.append("duplicate style-notes body across pages")
    return bad


def main():
    data, files = render_all()
    bad = check(files)
    if "--check" in sys.argv:
        for rel, body in files.items():
            p = os.path.join(ROOT, rel)
            if not os.path.isfile(p):
                bad.append("missing on disk: %s" % rel)
            elif read(p) != body:
                bad.append("stale on disk: %s" % rel)
        print("%d pages, %d problems" % (len(files), len(bad)))
        for b in bad[:40]:
            print(" -", b)
        return 1 if bad else 0
    if bad:
        for b in bad[:40]:
            print(" -", b)
        return 1
    for rel, body in files.items():
        p = os.path.join(ROOT, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(body)
    print("wrote %d pages (%d guides + hub)" % (len(files), len(files) - 1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
