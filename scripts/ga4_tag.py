#!/usr/bin/env python3
"""GA4 tag: one constant, one snippet, applied to every page.

The measurement id lives in data/analytics.json and nowhere else. The snippet is
emitted immediately after the opening <head> tag, which is the only shared head
this static site has; scripts/build_guide_pages.py calls snippet() too so a
regenerated guide page cannot lose the tag.

    python scripts/ga4_tag.py --check           # repo-wide assertions (exit 0 = pass)
    python scripts/ga4_tag.py --apply           # insert/replace the tag on every page
    python scripts/ga4_tag.py --verify-live     # fetch the served pages and re-assert
    python scripts/ga4_tag.py --selftest        # prove --check can fail (negative control)

Exit codes: 0 pass, 1 assertion failed, 2 no measurement id configured.
"""
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "data", "analytics.json")
HOST = "https://jtnprintable.com"
LIVE_PAGES = ["/", "/coastal-cottage-wall-art/", "/guides/bathroom-beach-house-bathroom/"]

ID_RE = re.compile(r"^G-[A-Z0-9]{6,12}$")
BLOCK_RE = re.compile(
    r"<!-- Google tag \(gtag\.js\) -->"
    r".*?"
    r"gtag\('config', 'G-[A-Z0-9]{6,12}', \{ send_page_view: true \}\);"
    r"\s*</script>", re.S)
FORBIDDEN = ("user_id", "custom_map", "linker", "send_to", "allow_ad_personalization",
             "currency", "country")


def measurement_id():
    try:
        with open(CONFIG, encoding="utf-8") as f:
            return (json.load(f).get("ga4_measurement_id") or "").strip()
    except FileNotFoundError:
        return ""


def snippet(mid):
    """The standard gtag.js block, or '' when no id is configured."""
    if not mid:
        return ""
    if not ID_RE.match(mid):
        raise ValueError("bad measurement id: %r" % mid)
    return (
        "<!-- Google tag (gtag.js) -->"
        '<script async src="https://www.googletagmanager.com/gtag/js?id=%s"></script>'
        "<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}"
        "gtag('js',new Date());gtag('config', '%s', { send_page_view: true });</script>"
        % (mid, mid))


def pages():
    out = []
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in (".git", "assets", "pins", "node_modules")]
        for f in files:
            if f.endswith(".html"):
                out.append(os.path.join(base, f))
    return sorted(out)


def read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def write(p, s):
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write(s)


def strip(doc):
    return BLOCK_RE.sub("", doc)


def apply(root=ROOT, mid=None):
    mid = measurement_id() if mid is None else mid
    block = snippet(mid)
    touched = 0
    for p in pages():
        doc = read(p)
        new = strip(doc)
        if block:
            if "<head>" not in new:
                raise SystemExit("no <head> in %s" % p)
            new = new.replace("<head>", "<head>" + block, 1)
        if new != doc:
            write(p, new)
            touched += 1
    return touched


def check_page(p, doc, mid):
    """Return a list of failure strings for one page.

    The canonical snippet carries the id twice on purpose (script src + config call),
    so the assertion is: exactly one tag block, and the id never appears outside it.
    """
    bad = []
    block = snippet(mid)
    blocks = BLOCK_RE.findall(doc)
    if len(blocks) != 1:
        bad.append("%s: found %d tag blocks (want 1)" % (p, len(blocks)))
    outside = doc.replace(block, "").count(mid) if blocks else doc.count(mid)
    if outside:
        bad.append("%s: id appears %d times outside the tag block" % (p, outside))
    i = doc.find("<head>")
    if i < 0:
        bad.append("%s: no <head>" % p)
        return bad
    if not doc.startswith(block, i + len("<head>")):
        bad.append("%s: snippet is not immediately after <head>" % p)
    for tok in FORBIDDEN:
        if tok in block:
            bad.append("%s: forbidden config token %r in snippet" % (p, tok))
    return bad


def check(root=ROOT, mid=None):
    mid = measurement_id() if mid is None else mid
    if not mid:
        print("FAIL: no ga4_measurement_id in %s" % CONFIG)
        return 2
    bad = []
    ps = pages()
    for p in ps:
        bad += check_page(os.path.relpath(p, root), read(p), mid)
    print("pages=%d id=%s failures=%d" % (len(ps), mid, len(bad)))
    for b in bad[:20]:
        print("  ", b)
    return 0 if not bad else 1


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 ga4-verify"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.getcode(), r.read().decode("utf-8", "replace")


def verify_live(mid=None):
    mid = measurement_id() if mid is None else mid
    if not mid:
        print("FAIL: no ga4_measurement_id configured")
        return 2
    bad = []
    for path in LIVE_PAGES:
        url = HOST + path
        try:
            code, doc = fetch(url)
        except Exception as e:
            bad.append("%s: fetch failed %s" % (url, e))
            continue
        if code != 200:
            bad.append("%s: HTTP %s" % (url, code))
            continue
        bad += check_page(url, doc, mid)
        print("  %-48s HTTP %s bytes=%d blocks=%d id_occurrences=%d"
              % (url, code, len(doc), len(BLOCK_RE.findall(doc)), doc.count(mid)))
    print("live failures=%d" % len(bad))
    for b in bad:
        print("  ", b)
    return 0 if not bad else 1


def selftest():
    """Negative control: the checker must reject missing, duplicated and misplaced tags."""
    mid = "G-TEST12345"
    good = "<!doctype html><html lang=\"en\"><head>" + snippet(mid) + "<title>t</title></head><body></body></html>"
    cases = {
        "clean": (good, True),
        "missing": (good.replace(snippet(mid), ""), False),
        "twice": (good.replace("</head>", snippet(mid) + "</head>"), False),
        "misplaced": (good.replace("<head>" + snippet(mid), "<head>") .replace(
            "</head>", snippet(mid) + "</head>"), False),
    }
    ok = True
    for name, (doc, want_pass) in cases.items():
        got = not check_page("case:" + name, doc, mid)
        ok &= (got == want_pass)
        print("  selftest %-10s expected=%s got=%s %s"
              % (name, want_pass, got, "OK" if got == want_pass else "MISMATCH"))
    print("selftest:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "--check"
    if arg == "--apply":
        n = apply()
        print("pages rewritten:", n)
    elif arg == "--check":
        sys.exit(check())
    elif arg == "--verify-live":
        sys.exit(verify_live())
    elif arg == "--selftest":
        sys.exit(selftest())
    else:
        print(__doc__)
        sys.exit(64)
