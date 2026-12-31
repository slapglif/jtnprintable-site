#!/usr/bin/env python3
"""Render the room x collection guide pages and the /guides hub from the guide data.

Two data files, both owned upstream, are the only sources of copy:
  data/guides/room-collection-guides.json   - every word about a guide (H1, meta, intro, style notes)
  data/guides/room-collection-product-map.json - the 3-6 real product pages each guide links

Prices come from the live-feed catalogue section of llms.txt, keyed by the listing id
the product page itself carries, so a card cannot quote a price the shop does not run.

    python scripts/build_guide_pages.py          # write guides/<slug>/index.html + guides/index.html
    python scripts/build_guide_pages.py --check  # render in memory, verify, write nothing

Exit 0 only when every page rendered and every emitted internal URL resolves.
"""
import html
import json
import os
import re
import sys
from urllib.parse import urlsplit, urlencode, urlunsplit, parse_qsl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://jtnprintable.com"
DATA = os.path.join(ROOT, "data", "guides", "room-collection-guides.json")
PRODUCT_MAP = os.path.join(ROOT, "data", "guides", "room-collection-product-map.json")
ARTICLES = os.path.join(ROOT, "data", "guides", "print-and-hang-guides.json")
CATALOGUE = os.path.join(ROOT, "llms.txt")
# Guide cards link straight to Etsy, so Etsy Shop Stats' "Direct and referral" line is
# attributable to the guide page the visit came from. The campaign is one shared value so
# Etsy's report rolls up per channel; the page slug rides in utm_content for per-page detail.
UTM = {"utm_source": "jtnprintable", "utm_medium": "guide",
       "utm_campaign": "guide_placements_2026"}

# The GA4 tag rides in the shared head so a regenerated guide page cannot drop it.
from ga4_tag import measurement_id, snippet  # noqa: E402  (same directory, stdlib only)
GA4_TAG = snippet(measurement_id())

HEAD = ('<!doctype html><html lang="en"><head>' + GA4_TAG + '<meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">')
FOOT = ('<footer class="footer">JTN Printable &mdash; buyer guides for JTNPrintableCo '
        'digital wall art.</footer>%s</body></html>')
# One hit per page view. GET /px is served by the Hermes origin: jtnprintable.com is static
# GitHub Pages, which cannot answer a server-side path. The tag is built from the visitor's own
# location, so the page path AND any utm_* the visit arrived with reach the log; the noscript
# form keeps the hit when JS is off. No cookie, no third party, nothing that blocks render.
PIXEL_HOST = "https://hermes.agentswith.agency"


def pixel(page_url):
    return ('<noscript><img src="%s/px?p=%s" width="1" height="1" '
            'style="position:absolute;left:-9999px" alt="" loading="eager" decoding="async">'
            '</noscript><script>(function(){var q=new URLSearchParams(location.search),'
            'u="%s/px?p="+encodeURIComponent(location.pathname);'
            '["utm_source","utm_medium","utm_campaign"].forEach(function(k){var v=q.get(k);'
            'if(v)u+="&"+k+"="+encodeURIComponent(v)});'
            'if(q.get("utm_source"))u+="&s="+encodeURIComponent(q.get("utm_source"));'
            'var i=new Image(1,1);i.alt="";i.style.cssText="position:absolute;left:-9999px";'
            'i.src=u;document.body.appendChild(i)})()</script>'
            % (PIXEL_HOST, urlsplit(page_url).path, PIXEL_HOST))
NOTICE = ('<p class="notice">Digital download only. Etsy handles checkout and file delivery. '
          'No physical product is shipped.</p>')
MIN_PRODUCTS, MAX_PRODUCTS = 3, 6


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
    """listing_id -> {title, url, price} from the generated Shop catalogue in llms.txt."""
    src = read(CATALOGUE)
    i = src.find("## Shop catalogue")
    if i < 0:
        sys.exit("llms.txt has no '## Shop catalogue' section; run scripts/update_discovery.py")
    rows = {}
    pat = re.compile(r"- \[(.+?)\]\((https://www\.etsy\.com/listing/(\d+)/[^)]*)\): "
                     r"\$([\d.]+) USD - (.+)")
    for m in pat.finditer(src[i:]):
        rows[m.group(3)] = {"title": m.group(1), "url": m.group(2),
                            "price": "$%s USD" % m.group(4)}
    return rows


def load_product_pages(data):
    """page slug -> facts read off that product page's own HTML (listing id, og:image, H1)."""
    out = {}
    for t in data["collection_taxonomy"]:
        p = os.path.join(ROOT, t["slug"], "index.html")
        if not os.path.isfile(p):
            sys.exit("product page missing on disk: %s/index.html" % t["slug"])
        h = read(p)
        ids = re.findall(r"etsy\.com/listing/(\d+)", h)
        img = re.search(r'<meta property="og:image" content="([^"]+)"', h)
        alt = re.search(r'<meta property="og:image:alt" content="([^"]+)"', h)
        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S)
        out[t["slug"]] = {"listing_id": ids[0] if ids else None,
                          "image": img.group(1) if img else None,
                          "image_alt": alt.group(1) if alt else None,
                          "name": t["name"],
                          "title": (h1.group(1).strip() if h1 else t["name"])}
    return out


def make_products(page_slugs, coll):
    """Product rows for a derived page: de-duplicated by Etsy listing id, in the given order.

    Two collection pages backed by one listing are the same product, so linking both would
    be a fake second link (the product map's rule, applied here too).
    """
    rows, seen = [], set()
    for slug in page_slugs:
        facts = coll.get(slug)
        if not facts or facts["listing_id"] in seen:
            continue
        seen.add(facts["listing_id"])
        rows.append({"page_slug": slug, "listing_id": facts["listing_id"],
                     "title": facts["name"],
                     "caption": "%s printable wall-art set." % facts["name"]})
    return rows



def etsy_link(url, campaign):
    """Add this guide page's UTM tags, keeping any query the catalogue URL already carries."""
    parts = urlsplit(url)
    q = dict(parse_qsl(parts.query))
    q.setdefault("utm_source", UTM["utm_source"])
    q.setdefault("utm_medium", UTM["utm_medium"])
    q.setdefault("utm_campaign", UTM["utm_campaign"])
    q.setdefault("utm_content", campaign)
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
    for name, url in items:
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


def product_card(product, pages, catalogue, prefix, campaign):
    page = pages[product["page_slug"]]
    row = catalogue.get(product["listing_id"] or "")
    src = (page["image"] or "").replace(SITE + "/", "", 1)
    meta = ('<p><strong>%s</strong> on Etsy</p>' % esc(row["price"])) if row else ""
    own = product.get("relation") == "collection"
    tag = '<p class="eyebrow">This guide&rsquo;s collection</p>' if own else ""
    # Etsy handles checkout, so the card goes straight to the listing, tagged for Shop Stats.
    href = etsy_link(row["url"], campaign) if row else "%s%s/" % (prefix, product["page_slug"])
    return ('<div class="card"><a href="%s"><img loading="lazy" decoding="async" src="%s%s" '
            'alt="%s" width="1000" height="1500"></a><div>%s<h3><a href="%s">%s</a></h3>'
            '<p>%s</p>%s</div></div>'
            % (esc(href), prefix, esc(src), esc(page["image_alt"] or product["title"]), tag,
               esc(href), esc(product["title"]), esc(product["caption"]), meta))


def render_guide(entry, coll, catalogue, room_guides, products):
    slug, prefix = entry["slug"], rel_prefix(2)
    room_anchor = "guides/#%s" % room_slug(entry["room"])
    page_url = "%s/guides/%s/" % (SITE, slug)
    trail_items = [("Home", prefix), ("Guides", prefix + "guides/"),
                   (entry["room"].capitalize(), prefix + room_anchor),
                   (entry["collection"], prefix + entry["collection_slug"] + "/"),
                   (entry["title"], None)]
    ld_items = [("Home", SITE + "/"), ("Guides", SITE + "/guides/"),
                (entry["room"].capitalize(), SITE + "/" + room_anchor),
                (entry["collection"], SITE + entry["collection_url"]),
                (entry["title"], page_url)]
    cards = "".join(product_card(p, coll, catalogue, prefix, slug) for p in products)
    siblings = "".join('<li><a href="../%s/">%s</a></li>' % (g["slug"], esc(g["title"]))
                       for g in room_guides if g["slug"] != slug)
    body = ("<main><article class=\"prose\">%s<p class=\"eyebrow\">%s &middot; %s</p><h1>%s</h1>"
            "<p class=\"lede\">%s</p><p>%s</p><h2>Style notes</h2>%s"
            "<h2>Pieces from this collection</h2><div class=\"grid\">%s</div>"
            "<h2><a href=\"../%s/\">More %s guides</a></h2><ul class=\"link-list\">%s</ul>%s</article></main>"
            % (trail(trail_items), esc(entry["room"]), esc(entry["collection"]),
               esc(entry["title"]), esc(entry["meta_description"]),
               esc(entry["intro_paragraph"]),
               "".join("<p>%s</p>" % esc(p) for p in paragraphs(entry["style_notes"])),
               cards, room_slug(entry["room"]), esc(entry["room"]), siblings, NOTICE))
    own = coll[entry["collection_slug"]]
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
                 % (esc(own["image"]), esc(own["image_alt"] or entry["title"]),
                    esc(own["image"])))
    head += '<link rel="stylesheet" href="%sstyles.css">%s</head>' % (prefix, crumbs_ld(ld_items))
    return head + "<body>" + header(prefix) + body + FOOT % pixel(page_url)


def page_shell(title, meta, page_url, prefix, trail_items, ld_items, body, og_type):
    head = (HEAD + "<title>%s | JTN Printable</title>"
            "<meta name=\"description\" content=\"%s\">"
            "<link rel=\"canonical\" href=\"%s\">"
            "<meta property=\"og:type\" content=\"%s\">"
            "<meta property=\"og:title\" content=\"%s\">"
            "<meta property=\"og:description\" content=\"%s\">"
            "<meta property=\"og:url\" content=\"%s\">"
            % (esc(title), esc(meta), page_url, og_type, esc(title), esc(meta), page_url))
    head += '<link rel="stylesheet" href="%sstyles.css">%s</head>' % (prefix, crumbs_ld(ld_items))
    return head + "<body>" + header(prefix) + body + FOOT % pixel(page_url)


def render_room(room, entries, coll, catalogue, products, all_rooms):
    """One page per room: its layout guides plus the collections authored for that room."""
    slug = room_slug(room)
    prefix = rel_prefix(2)
    page_url = "%s/guides/%s/" % (SITE, slug)
    label = room.capitalize()
    title = "%s wall art: collections and layout guides" % label
    meta = ("Printable wall art for the %s: %d JTNPrintableCo collections, what suits the room, "
            "and a layout guide for each." % (room, len(entries)))
    intro = ("%d collections are authored for the %s. Each one has its own layout brief below: "
             "where the frames go, which pieces to choose, and how to hang them. Read the guide "
             "first, then open the set it is about."
             % (len(entries), room))
    cards = "".join(product_card(p, coll, catalogue, prefix, slug) for p in products)
    guides = "".join('<li><a href="../%s/">%s</a></li>' % (g["slug"], esc(g["title"]))
                     for g in entries)
    others = "".join('<li><a href="../%s/">%s</a></li>' % (room_slug(r), esc(r.capitalize()))
                     for r in all_rooms if r != room)
    body = ("<main><article class=\"prose\">%s<p class=\"eyebrow\">Room guide</p><h1>%s</h1>"
            "<p class=\"lede\">%s</p><p>%s</p>"
            "<h2>%s layout guides</h2><ul class=\"link-list\">%s</ul>"
            "<h2>Pieces for the %s</h2><div class=\"grid\">%s</div>"
            "<h2>Other rooms</h2><ul class=\"link-list\">%s</ul>%s</article></main>"
            % (trail([("Home", prefix), ("Guides", prefix + "guides/"), (label, None)]),
               esc(title), esc(meta), esc(intro), esc(label), guides, esc(room), cards,
               others, NOTICE))
    return page_shell(title, meta, page_url, prefix,
                      [("Home", prefix), ("Guides", prefix + "guides/"), (label, None)],
                      [("Home", SITE + "/"), ("Guides", SITE + "/guides/"), (label, page_url)],
                      body, "article")


def render_article(entry, coll, catalogue, products, siblings):
    """One page per print-and-hang guide, rendered from data/guides/print-and-hang-guides.json."""
    slug, prefix = entry["slug"], rel_prefix(2)
    page_url = "%s/guides/%s/" % (SITE, slug)
    cards = "".join(product_card(p, coll, catalogue, prefix, slug) for p in products)
    sections = "".join("<h2>%s</h2>%s" % (esc(s["h2"]),
                                         "".join("<p>%s</p>" % esc(p) for p in s["paragraphs"]))
                       for s in entry["sections"])
    more = "".join('<li><a href="../%s/">%s</a></li>' % (o["slug"], esc(o["title"]))
                   for o in siblings if o["slug"] != slug)
    body = ("<main><article class=\"prose\">%s<p class=\"eyebrow\">Print, hang and frame</p>"
            "<h1>%s</h1><p class=\"lede\">%s</p><p>%s</p>%s"
            "<h2>Pieces that suit this wall</h2><div class=\"grid\">%s</div>"
            "<h2>More print and hang guides</h2><ul class=\"link-list\">%s</ul>%s</article></main>"
            % (trail([("Home", prefix), ("Guides", prefix + "guides/"), (entry["title"], None)]),
               esc(entry["title"]), esc(entry["meta_description"]),
               esc(entry["intro_paragraph"]), sections, cards, more, NOTICE))
    return page_shell(entry["title"], entry["meta_description"], page_url, prefix,
                      [("Home", prefix), ("Guides", prefix + "guides/"), (entry["title"], None)],
                      [("Home", SITE + "/"), ("Guides", SITE + "/guides/"),
                       (entry["title"], page_url)],
                      body, "article")


def render_hub(room_guides, articles):
    prefix = rel_prefix(1)
    page_url = SITE + "/guides/"
    rooms = list(room_guides)
    index = "".join('<li><a href="#%s">%s</a></li>' % (room_slug(r), esc(r.capitalize()))
                    for r in rooms)
    sections = "".join(
        '<section id="%s"><h2>%s</h2><ul class="link-list">%s</ul></section>'
        % (room_slug(r), esc(r.capitalize()),
           "".join('<li><a href="%s/">%s</a></li>' % (g["slug"], esc(g["title"]))
                   for g in room_guides[r]))
        for r in rooms)
    room_nav = "".join('<li><a href="%s/">%s wall art</a></li>' % (room_slug(r), esc(r.capitalize()))
                       for r in rooms)
    article_nav = "".join('<li><a href="%s/">%s</a></li>' % (a["slug"], esc(a["title"]))
                          for a in articles)
    body = ("<main><article class=\"prose\">%s<p class=\"eyebrow\">Buyer guides</p>"
            "<h1>Room and collection wall-art guides</h1>"
            "<p>Every room below pairs a layout brief with the JTNPrintableCo collection it "
            "suits: where the frames go, which pieces to choose, how to hang them, and the "
            "listing each guide is about. Pick the room first, then the collection.</p>"
            "<h2>Rooms</h2><nav aria-label=\"Rooms\"><ul class=\"term-grid\">%s</ul></nav>"
            "<nav aria-label=\"Rooms anchors\"><ul class=\"term-grid\">%s</ul></nav>%s"
            "<h2>Print, hang and frame</h2><ul class=\"link-list\">%s</ul>%s</article></main>"
            % (trail([("Home", prefix), ("Guides", None)]), room_nav, index, sections,
               article_nav, NOTICE))
    head = (HEAD + "<title>Room and collection wall-art guides | JTN Printable</title>"
            "<meta name=\"description\" content=\"Printable wall-art guides by room: layout, "
            "palette and hanging advice for every JTNPrintableCo collection.\">"
            "<link rel=\"canonical\" href=\"%s\">"
            "<meta property=\"og:type\" content=\"website\">"
            "<meta property=\"og:title\" content=\"Room and collection wall-art guides\">"
            "<meta property=\"og:url\" content=\"%s\">"
            "<link rel=\"stylesheet\" href=\"%sstyles.css\">%s</head>"
            % (page_url, page_url, prefix, crumbs_ld([("Home", SITE + "/"), ("Guides", page_url)])))
    return head + "<body>" + header(prefix) + body + FOOT % pixel(page_url)


def render_all():
    data = json.loads(read(DATA))
    pmap = {e["slug"]: e for e in json.loads(read(PRODUCT_MAP))["entries"]}
    articles = json.loads(read(ARTICLES))["entries"]
    catalogue = load_catalogue()
    coll = load_product_pages(data)
    by_room = {}
    for e in data["entries"]:
        by_room.setdefault(e["room"], []).append(e)
    files = {}
    for room, entries in by_room.items():
        for e in entries:
            products = pmap.get(e["slug"], {}).get("products", [])
            if not MIN_PRODUCTS <= len(products) <= MAX_PRODUCTS:
                sys.exit("guide %s maps %d products (need %d-%d); run build_product_map.py"
                         % (e["slug"], len(products), MIN_PRODUCTS, MAX_PRODUCTS))
            files[os.path.join("guides", e["slug"], "index.html")] = render_guide(
                e, coll, catalogue, entries, products)
        room_products = make_products([e["collection_slug"] for e in entries], coll)
        if not MIN_PRODUCTS <= len(room_products) <= MAX_PRODUCTS:
            sys.exit("room %s resolves %d products (need %d-%d)"
                     % (room, len(room_products), MIN_PRODUCTS, MAX_PRODUCTS))
        files[os.path.join("guides", room_slug(room), "index.html")] = render_room(
            room, entries, coll, catalogue, room_products, list(by_room))
    for a in articles:
        products = make_products(a["products"], coll)
        if not MIN_PRODUCTS <= len(products) <= MAX_PRODUCTS:
            sys.exit("article %s resolves %d products (need %d-%d); fix its products[] in "
                     "print-and-hang-guides.json" % (a["slug"], len(products),
                                                     MIN_PRODUCTS, MAX_PRODUCTS))
        files[os.path.join("guides", a["slug"], "index.html")] = render_article(
            a, coll, catalogue, products, articles)
    files[os.path.join("guides", "index.html")] = render_hub(by_room, articles)
    data["_articles"] = articles
    return data, files


def check(data, files):
    """Checks that need no network: link resolution, counts, uniqueness, no shared copy."""
    bad = []
    rendered = {rel.replace(os.sep, "/") for rel in files}
    for rel, body in files.items():
        page_dir = os.path.dirname(rel)
        for _attr, url in re.findall(r'(href|src)="([^"]+)"', body):
            if re.match(r"https?://", url) or url.startswith(("#", "mailto:")):
                continue
            path = url.split("#")[0]
            target = os.path.normpath(os.path.join(page_dir, path)).replace(os.sep, "/")
            if path.endswith("/"):
                target += "/index.html"
            if target in rendered or os.path.isfile(os.path.join(ROOT, target)):
                continue
            bad.append("%s -> %s" % (rel, url))
    guide_slugs = {e["slug"] for e in data["entries"]}
    room_slugs = {room_slug(r) for r in {e["room"] for e in data["entries"]}}
    article_slugs = {a["slug"] for a in data["_articles"]}
    if guide_slugs & room_slugs or guide_slugs & article_slugs or room_slugs & article_slugs:
        bad.append("slug collision between page families")
    guides = [r for r in files if r.replace(os.sep, "/").count("/") == 2
              and r.replace(os.sep, "/").split("/")[1] in guide_slugs]
    hub = files[os.path.join("guides", "index.html")]
    anchors = set(re.findall(r'<section id="([^"]+)"', hub))
    for rel, body in files.items():
        for a in re.findall(r'href="[^"]*#([^"]+)"', body):
            if a not in anchors:
                bad.append("%s: anchor #%s not on the hub" % (rel, a))
    if len(guides) != len(data["entries"]):
        bad.append("guide page count %d != %d entries" % (len(guides), len(data["entries"])))
    hub_hrefs = set(re.findall(r'<li><a href="([a-z0-9-]+)/"', hub))
    for family, slugs in (("guide", guide_slugs), ("room", room_slugs),
                          ("article", article_slugs)):
        missing = sorted(slugs - hub_hrefs)
        if missing:
            bad.append("hub does not link %d %s pages: %s"
                       % (len(missing), family, ", ".join(missing[:5])))
    bodies = [re.search(r"<h2>Style notes</h2>((?:<p>.*?</p>)+)", files[r], re.S) for r in guides]
    texts = [b.group(1) for b in bodies if b]
    if len(texts) != len(bodies):
        bad.append("a page has no style-notes paragraphs")
    elif len(set(texts)) != len(texts):
        bad.append("two pages share identical style-notes body")
    for e in data["entries"]:
        page = files[os.path.join("guides", e["slug"], "index.html")]
        for field in ("title", "meta_description", "intro_paragraph"):
            if esc(e[field]) not in page:
                bad.append("%s: %s not rendered" % (e["slug"], field))
    # Every page: unique meta description, one H1, 3-6 real product cards.
    metas = {}
    for rel, body in files.items():
        m = re.search(r'<meta name="description" content="([^"]*)"', body)
        if not m:
            bad.append("%s: no meta description" % rel)
            continue
        metas.setdefault(m.group(1), []).append(rel)
        if len(re.findall(r"<h1[^>]*>", body)) != 1:
            bad.append("%s: expected exactly one <h1>" % rel)
        if rel.replace(os.sep, "/") != "guides/index.html":
            cards = len(re.findall(r'<div class="card">', body))
            if not MIN_PRODUCTS <= cards <= MAX_PRODUCTS:
                bad.append("%s: %d product cards (need %d-%d)"
                           % (rel, cards, MIN_PRODUCTS, MAX_PRODUCTS))
    for meta, where in metas.items():
        if len(where) > 1:
            bad.append("duplicate meta description on %s" % ", ".join(where[:3]))
    for rel, body in files.items():
        for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', body, re.S):
            for item in re.findall(r'"item":"([^"]+)"', block):
                if not item.startswith(SITE + "/"):
                    bad.append("%s: JSON-LD item is not an absolute site URL: %s" % (rel, item))
    return bad


def main():
    data, files = render_all()
    bad = check(data, files)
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
