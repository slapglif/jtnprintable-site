#!/usr/bin/env python3
"""Install the page_view pixel into every static page the guide generator does not own.

Guide pages get the pixel from build_guide_pages.py's FOOT; the hand-written and older
static pages (home, 404, collection and article pages) do not, so visits to them went
unmeasured. Same block, same host, one hit per page view, no cookie, no PII.

    python scripts/px_tag.py --apply                 # insert where missing (idempotent)
    python scripts/px_tag.py --check                 # exit 1 unless every page has one beacon
    python scripts/px_tag.py --check --only <file>   # check one file (negative control)
    python scripts/px_tag.py --verify-live <url> ...

Caveat: the site is served by GitHub Pages, which ignores _headers. If it ever moves to a
host that honours that file, its CSP must allow the pixel host and this inline script.
"""
import os
import sys
import urllib.request

from build_guide_pages import SITE, pixel

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK = "hermes.agentswith.agency/px"
BEACON = "new Image(1,1)"


def pages(root=ROOT):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in (".git", "__pycache__"))
        for name in sorted(filenames):
            if name.endswith(".html"):
                yield os.path.join(dirpath, name)


def site_path(path, root=ROOT):
    """The URL path the browser will report for this file, used for the no-JS fallback."""
    rel = os.path.relpath(path, root).replace(os.sep, "/")
    if rel == "index.html":
        return "/"
    if rel.endswith("/index.html"):
        return "/" + rel[: -len("index.html")]
    return "/" + rel


def apply(root=ROOT):
    written = []
    for path in pages(root):
        with open(path, encoding="utf-8", newline="") as fh:
            doc = fh.read()
        if MARK in doc:
            continue
        if "</body>" not in doc:
            print("skip (no </body>):", os.path.relpath(path, root))
            continue
        doc = doc.replace("</body>", pixel(SITE + site_path(path, root)) + "</body>", 1)
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(doc)
        written.append(os.path.relpath(path, root))
    print(f"pages_written={len(written)}")
    return written


def check(root=ROOT, only=None):
    bad = n = 0
    for path in only or pages(root):
        with open(path, encoding="utf-8", newline="") as fh:
            doc = fh.read()
        n += 1
        hits, beacons = doc.count(MARK), doc.count(BEACON)
        if hits == 0 or beacons != 1 or hits > 2:
            bad += 1
            print(f"FAIL {os.path.relpath(path, root)} mark={hits} beacon={beacons}")
    print(f"pages={n} failures={bad}")
    return bad == 0


def verify_live(urls):
    ok = True
    for url in urls:
        try:
            with urllib.request.urlopen(url, timeout=30) as resp:
                body = resp.read().decode("utf-8", "replace")
            hits = body.count(MARK)
            print(f"{url} {resp.status} bytes={len(body)} px={hits}")
            ok = ok and hits >= 1
        except Exception as exc:  # a dead page must fail the check, not crash it
            print(f"{url} ERROR {type(exc).__name__}: {exc}")
            ok = False
    return ok


def main(argv):
    if "--apply" in argv:
        apply()
        return 0
    if "--check" in argv:
        only = None
        if "--only" in argv:
            only = [os.path.abspath(argv[argv.index("--only") + 1])]
        return 0 if check(only=only) else 1
    if "--verify-live" in argv:
        return 0 if verify_live(argv[argv.index("--verify-live") + 1:]) else 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
