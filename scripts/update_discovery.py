from pathlib import Path
import html
import os
import re
import sys
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parents[1]
# ONE copy of the canonical host. Every page canonicals to this host, so a
# stale value here silently empties discover_slugs() and reverts every feed.
BASE = "https://jtnprintable.com/"
TODAY = date.today().isoformat()

CATEGORY_MAP = {
    "Foundational collection pages": [
        "coastal-cottage-wall-art/",
        "tropical-aquarium-wall-art/",
        "printable-gallery-wall-sets/",
        "digital-download-help/",
        "how-to-print-printable-wall-art/",
    ],
    "Coastal, cottage, and lake-house decorating guides": [
        "up-north-cottage-printable-wall-art/",
        "beach-house-bathroom-wall-art/",
        "blue-hydrangea-sailboat-wall-art/",
        "nautical-studio-wall-art/",
        "river-species-cabin-wall-art/",
    ],
    "Kitchen and dining printable-art guides": [
        "retro-cherry-kitchen-wall-art/",
        "tinned-sardine-kitchen-wall-art/",
        "heirloom-tomato-kitchen-wall-art/",
        "cozy-bakery-kitchen-wall-art/",
        "moody-dining-room-wall-art/",
    ],
    "Game room, office, and study wall-art guides": [
        "mahjong-game-room-wall-art/",
        "preppy-mahjong-game-room-decor/",
        "minimalist-chess-game-room-wall-art/",
        "preppy-croquet-game-room-wall-art/",
        "brutalist-home-office-wall-art/",
        "cyberpunk-japan-gaming-room-wall-art/",
        "horse-lover-home-office-decor/",
        "retro-bowling-game-room-wall-art/",
        "moody-city-bedroom-wall-art/",
    ],
    "Science, nature, and atmosphere wall-art guides": [
        "storm-supercell-plains-wall-art/",
        "storm-chaser-office-decor/",
        "moody-weather-room-wall-art/",
        "deep-space-nebula-wall-art/",
        "celestial-moon-phase-bedroom-wall-art/",
        "desert-observatory-wall-art/",
        "fossil-paleontology-wall-art/",
        "mineral-crystal-geology-wall-art/",
        "solarpunk-city-wall-art/",
        "volcano-glass-workshop-wall-art/",
        "tundra-reindeer-wall-art/",
        "redwood-forest-fog-canopy-wall-art/",
    ],
    "Soft rooms and specialty gallery-wall guides": [
        "nordic-sauna-wall-art/",
        "dark-academia-library-wall-art/",
        "cottagecore-botanical-wall-art/",
        "equestrian-tack-room-wall-art/",
        "woodland-nursery-gallery-wall/",
        "medieval-castle-wall-art/",
    ],
}


def read(p):
    return p.read_text(encoding="utf-8")


def write(p, s):
    p.write_text(s, encoding="utf-8", newline="\n")


def meta_for(slug):
    p = ROOT / slug / "index.html" if slug else ROOT / "index.html"
    s = read(p)
    title = re.search(r"<title>(.*?)</title>", s, re.I | re.S)
    desc = re.search(r'<meta name="description" content="(.*?)"', s, re.I | re.S)
    canonical = re.search(r'<link rel="canonical" href="(.*?)"', s, re.I | re.S)
    robots = re.search(r'<meta name="robots" content="(.*?)"', s, re.I | re.S)
    return {
        "slug": slug,
        "path": p,
        "title": html.unescape(title.group(1)).strip() if title else slug,
        "description": html.unescape(desc.group(1)).strip() if desc else "",
        "canonical": canonical.group(1) if canonical else BASE + slug,
        "robots": robots.group(1).lower() if robots else "",
    }

def discover_slugs():
    """Every self-canonical, indexable page on disk - the real page set.

    The sitemap must cover the pages that actually exist, not a hand-kept list:
    a sitemap URL with no page behind it is a 404, and a page missing from it
    is invisible to search engines.
    """
    out = []
    for p in sorted(ROOT.rglob("*.html")):
        rel = p.relative_to(ROOT).as_posix()
        if rel.startswith(".") or "/.git/" in rel:
            continue
        s = read(p)
        robots = re.search(r'<meta name="robots" content="(.*?)"', s, re.I | re.S)
        if robots and "noindex" in robots.group(1).lower():
            continue
        canonical = re.search(r'<link rel="canonical" href="(.*?)"', s, re.I | re.S)
        if not canonical:
            continue
        if rel == "index.html":
            expected = BASE
        elif rel.endswith("/index.html"):
            expected = BASE + rel[: -len("index.html")]
        else:
            expected = BASE + rel
        if canonical.group(1) != expected:
            continue
        out.append(expected)
    return out


# --- live catalogue --------------------------------------------------------
# The shop's ACTIVE listings are the source of truth for the catalogue section;
# a hand-kept list goes stale the moment a listing is published or deactivated.
ETSY_TOOLS = Path(os.environ.get("ETSY_APP2_DIR", r"C:/Users/kalvi/store-framework/tools"))


def active_listings():
    """Every ACTIVE listing in the shop, paged out of the Etsy v3 API.

    Refuses to return an empty/short set: an errored catalogue must fail the
    run loudly rather than quietly publish an llms.txt with no products.
    """
    sys.path.insert(0, str(ETSY_TOOLS))
    try:
        import etsy_app2  # store-framework/tools: app2 token + refresh-on-401
    except ImportError as e:
        raise SystemExit(f"catalogue fetch failed: {e} (set ETSY_APP2_DIR)")
    listings, offset, total = [], 0, None
    while True:
        page = etsy_app2.shop_listings(state="active", limit=100, offset=offset)
        batch = page.get("results") or []
        total = page.get("count", total)
        listings += batch
        offset += len(batch)
        if len(batch) < 100 or total is None or offset >= total:
            break
    if not listings:
        raise SystemExit("catalogue fetch returned ZERO active listings - refusing to write an empty llms.txt")
    if total is not None and len(listings) != total:
        raise SystemExit(f"catalogue fetch incomplete: {len(listings)} of {total} active listings")
    return sorted(listings, key=lambda r: r["listing_id"])


def oneline(desc):
    """First sentence of the listing description, de-tagged and bounded."""
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", desc or ""))).strip()
    first = re.split(r"(?<=[.!?])\s", text)[0]
    if len(first) > 160:
        first = first[:157].rsplit(" ", 1)[0].rstrip(",;:") + "..."
    return first


def money(price):
    return "$%.2f %s" % (price["amount"] / price.get("divisor", 100), price.get("currency_code", "USD"))


all_slugs = ["", *[slug for slugs in CATEGORY_MAP.values() for slug in slugs]]
# Keep only self-canonical, indexable pages in discovery feeds. Excludes redirect/noindex duplicates.
pages = []
seen = set()
for slug in all_slugs:
    m = meta_for(slug)
    expected = BASE + slug
    if "noindex" in m["robots"] or m["canonical"] != expected or expected in seen:
        continue
    pages.append(m)
    seen.add(expected)

# sitemap.xml with the full current indexable page set (discovered from disk).
urlset = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
for canonical in discover_slugs():
    url = ET.SubElement(urlset, "url")
    ET.SubElement(url, "loc").text = canonical
    ET.SubElement(url, "lastmod").text = TODAY
    ET.SubElement(url, "changefreq").text = "daily" if canonical == BASE else "weekly"
    ET.SubElement(url, "priority").text = (
        "1.0" if canonical == BASE else
        "0.8" if canonical in {BASE + s for s in ("printable-gallery-wall-sets/", "how-to-print-printable-wall-art/", "digital-download-help/")}
        else "0.7")
ET.indent(urlset, space="  ")
write(ROOT / "sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(urlset, encoding="unicode"))

# image-sitemap.xml: every artwork image URL paired with the page that shows it.
IMG_NS = "http://www.google.com/schemas/sitemap-image/1.1"
image_root = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
ET.register_namespace("", "http://www.sitemaps.org/schemas/sitemap/0.9")
ET.register_namespace("image", IMG_NS)


def page_images(html_text, page_url):
    """(absolute image URL, alt text) for each <img> on a page."""
    out = []
    for tag in re.findall(r"<img\b[^>]*>", html_text):
        src = re.search(r'src="([^"]+)"', tag)
        if not src:
            continue
        alt = re.search(r'\balt="([^"]*)"', tag)
        alt_text = html.unescape(alt.group(1)) if alt else ""
        u = src.group(1)
        if not u.startswith("http"):
            u = urljoin(page_url, u)
        if not any(u == x[0] for x in out):
            out.append((u, alt_text))
    return out


image_count = 0
for canonical in discover_slugs():
    rel = canonical[len(BASE):]
    p = (ROOT / "index.html") if canonical == BASE else (ROOT / rel / "index.html") if rel.endswith("/") else (ROOT / rel)
    if not p.exists():
        continue
    imgs = page_images(read(p), canonical)
    if not imgs:
        continue
    url = ET.SubElement(image_root, "url")
    ET.SubElement(url, "loc").text = canonical
    for u, alt_text in imgs:
        im = ET.SubElement(url, f"{{{IMG_NS}}}image")
        ET.SubElement(im, f"{{{IMG_NS}}}loc").text = u
        ET.SubElement(im, f"{{{IMG_NS}}}title").text = alt_text[:150]
        ET.SubElement(im, f"{{{IMG_NS}}}caption").text = alt_text[:300]
        image_count += 1
ET.indent(image_root, space="  ")
write(ROOT / "image-sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(image_root, encoding="unicode"))

# llms.txt: concise owned-site map for AI/crawler discovery without inventing claims.
lines = [
    "# JTN Printable",
    "",
    "> Original printable gallery-wall collections and room-by-room printable wall-art guides. Digital downloads only; no physical prints or frames are shipped.",
    "",
    "## Canonical site",
    f"- Primary and canonical public URL: {BASE}",
    "",
    # Dated by hand on purpose: TODAY would change the body every day and break
    # the byte-identical-rerun invariant (and therefore every meaningful diff).
    "## About ai.txt",
    "- 2026-12-22 status: https://jtnprintable.com/ai.txt returns 404; no ai.txt is published, by the decision below.",
    "- What it would add: Spawning's ai.txt (https://site.spawning.ai/spawning-ai-txt) is a root-level, robots.txt-style declaration of whether a site's text and images may be used to TRAIN AI models, read when media is downloaded rather than when the page is crawled. It is a training-permission file only: robots.txt (RFC 9309) governs crawl access and this file is a discovery map, so it would duplicate neither.",
    "- Decision: DO NOT ADD. This shop wants AI assistants to find and cite it, and ai.txt expresses only training permission - the opposite. No reader is documented either: OpenAI's and Google's crawler docs and RFC 9309 mention robots.txt 86 times between them and ai.txt 0 (checked 2026-12-22), so publishing one would change no assistant's behaviour while adding a file that must itself be generated and kept in sync.",
    "- If revisited: generate /ai.txt from scripts/update_discovery.py in the same run as llms.txt (never by hand), body 'User-Agent: *' plus 'Allow: /' with per-type Allow for *.jpg, *.png, *.txt and *.html, listed under Discovery endpoints below, with the same policy mirrored in robots.txt where documented crawlers actually look.",
    "",
]
lookup = {m["slug"]: m for m in pages}
for heading, slugs in CATEGORY_MAP.items():
    lines.append(f"## {heading}")
    for slug in slugs:
        m = lookup.get(slug)
        if not m:
            continue
        desc = m["description"] or m["title"]
        lines.append(f"- [{m['title'].replace(' | JTN Printable','')}]({m['canonical']}): {desc}")
    lines.append("")
listings = active_listings()
lines += [
    f"## Shop catalogue - {len(listings)} active Etsy listings",
    "",
    "Every active listing in the shop, regenerated from the Etsy v3 API. Prices shown are the current Etsy price; Etsy handles checkout and file delivery.",
    "",
]
for r in listings:
    title = r["title"].replace("[", "(").replace("]", ")")
    lines.append(f"- [{title}]({r['url']}): {money(r['price'])} - {oneline(r.get('description'))}")
lines += [
    "",
    "## Discovery endpoints",
    f"- Sitemap: {BASE}sitemap.xml",
    f"- Image sitemap: {BASE}image-sitemap.xml",
    f"- Robots: {BASE}robots.txt",
    f"- RSS feed: {BASE}feed.xml",
    "- Etsy shop: https://www.etsy.com/shop/JTNPrintableCo",
    "",
    "Etsy listing CTAs on collection and guide pages use owned-organic UTM links. Etsy handles checkout and file delivery.",
]

# The stamp is refreshed only when the body changes, so a second consecutive
# run is byte-identical (diffs stay meaningful).
body = "\n".join(lines) + "\n"
target = ROOT / "llms.txt"
prev = read(target) if target.exists() else ""
prev_stamp = re.match(r"<!--.*?-->\n", prev, re.S)
stamp = (
    f"<!-- auto-generated by scripts/update_discovery.py; do not edit. "
    f"Regenerate: python scripts/update_discovery.py | active listings: {len(listings)} "
    f"| generated: {datetime.now(timezone.utc).isoformat(timespec='seconds')} -->\n"
)
new = (prev_stamp.group(0) if prev_stamp and prev[prev_stamp.end():] == body else stamp) + body
if new != prev:
    write(target, new)
    print(f"llms.txt rewritten: {len(listings)} active listings")
else:
    print(f"llms.txt unchanged: {len(listings)} active listings")

# robots.txt: unrestricted crawling plus every sitemap we publish.
write(ROOT / "robots.txt",
      f"User-agent: *\nAllow: /\nSitemap: {BASE}sitemap.xml\nSitemap: {BASE}image-sitemap.xml\n")

# Add stronger home and gallery hubs so sitemap-only pages become normal internal links.
def link_list(slugs, prefix=""):
    out = ["<ul class=\"link-list\">"]
    for slug in slugs:
        m = lookup.get(slug)
        if not m:
            continue
        out.append(f'<li><a href="{prefix}{slug}">{html.escape(m["title"].replace(" | JTN Printable", ""))}</a></li>')
    out.append("</ul>")
    return "".join(out)

home_hub = "".join([
    '<section class="prose discovery-hub"><h2>Browse printable wall-art guides by room and theme</h2>',
    '<p>Use these owner-written decorating guides to compare rooms, layouts, print ratios, frame finishes, and digital-download details before opening a specific Etsy listing.</p>',
    link_list(["printable-gallery-wall-sets/", "how-to-print-printable-wall-art/", "digital-download-help/", "coastal-cottage-wall-art/", "tropical-aquarium-wall-art/", "mahjong-game-room-wall-art/", "nordic-sauna-wall-art/", "deep-space-nebula-wall-art/", "storm-supercell-plains-wall-art/", "cottagecore-botanical-wall-art/"], ""),
    '</section>'
])
idx = read(ROOT / "index.html")
idx = re.sub(r'<section class="prose discovery-hub">.*?</section>', '', idx, flags=re.S)
idx = idx.replace('<p class="notice">Digital download only.', home_hub + '<p class="notice">Digital download only.')
write(ROOT / "index.html", idx)

gallery_sections = ['<section class="discovery-hub"><h2>More printable wall-art guides</h2><p>These guides are grouped as discovery hubs rather than one-off doorway pages; each page adds room-specific layout, framing, print, and digital-download guidance.</p>']
for heading, slugs in list(CATEGORY_MAP.items())[1:]:
    gallery_sections.append(f"<h3>{html.escape(heading)}</h3>")
    gallery_sections.append(link_list(slugs, "../"))
gallery_sections.append('</section>')
gallery_hub = ''.join(gallery_sections)
gal = read(ROOT / "printable-gallery-wall-sets" / "index.html")
gal = re.sub(r'<section class="discovery-hub">.*?</section>', '', gal, flags=re.S)
gal = gal.replace('<p class="notice">Digital download only.', gallery_hub + '<p class="notice">Digital download only.')
write(ROOT / "printable-gallery-wall-sets" / "index.html", gal)

# cache headers for llms/feed/image-sitemap discovery endpoint freshness.
hdr = read(ROOT / "_headers")
for block in ["/llms.txt\n  Cache-Control: public, max-age=3600\n",
              "/feed.xml\n  Cache-Control: public, max-age=3600\n",
              "/image-sitemap.xml\n  Cache-Control: public, max-age=3600\n"]:
    if block.split("\n",1)[0] not in hdr:
        hdr = hdr.rstrip() + "\n\n" + block
write(ROOT / "_headers", hdr)

print(f"Updated {len(discover_slugs())} indexable URLs, {image_count} image entries")
