"""Generate the old-host -> owned-host redirect map and the IndexNow URL list.

Source of truth is the pages on disk (their rel=canonical), so neither artefact
can drift from what the site actually serves. Run after any page add/rename:

    python3 scripts/build_redirects.py

Writes redirects.csv (one 301 per old URL) and indexnow-urls.txt (canonical
URLs only - 404.html is excluded because it must not be advertised).
"""

from pathlib import Path
import csv
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
# ONE copy of each host. OLD is the retired Pages project URL that blanket-301s
# to BASE; keep it here so the map is reproducible if hosting ever moves again.
BASE = "https://jtnprintable.com/"
OLD = "https://slapglif.github.io/jtnprintable-site/"

CANONICAL_RE = re.compile(r'rel="canonical" href="([^"]+)"')


def main() -> int:
    rows = []
    for page in sorted(ROOT.rglob("*.html")):
        if ".git" in page.parts:
            continue
        rel = page.relative_to(ROOT).as_posix()
        # Directory index -> directory URL; flat file -> its own name.
        old_path = rel[: -len("index.html")] if rel.endswith("index.html") else rel
        match = CANONICAL_RE.search(page.read_text(encoding="utf-8", errors="replace"))
        if not match:
            print(f"FAIL no canonical: {rel}", file=sys.stderr)
            return 1
        new_url = match.group(1)
        if not new_url.startswith(BASE):
            print(f"FAIL canonical off the owned host: {rel} -> {new_url}", file=sys.stderr)
            return 1
        rows.append((OLD + old_path, new_url, "301"))

    if not rows:
        print("FAIL no pages found", file=sys.stderr)
        return 1

    with (ROOT / "redirects.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["source", "destination", "status"])
        writer.writerows(rows)

    # One line per unique canonical: a duplicate stub page shares its target's URL.
    indexable = list(dict.fromkeys(new for _, new, _ in rows if not new.endswith("/404.html")))
    (ROOT / "indexnow-urls.txt").write_text("\n".join(indexable) + "\n", encoding="utf-8")

    # Self-check: the sitemap must agree with the pages on disk.
    sitemap = (ROOT / "sitemap.xml").read_text(encoding="utf-8")
    locs = re.findall(r"<loc>([^<]+)</loc>", sitemap)
    missing = sorted(set(locs) - set(indexable))
    if missing:
        print(f"FAIL sitemap URLs absent from the page set: {missing}", file=sys.stderr)
        return 1
    if any(u.split("/")[2] != BASE.split("/")[2] for u in locs):
        print("FAIL sitemap names a host other than the owned domain", file=sys.stderr)
        return 1

    print(f"redirects.csv: {len(rows)} rows")
    print(f"indexnow-urls.txt: {len(indexable)} URLs")
    print(f"sitemap.xml: {len(locs)} URLs, all on {BASE.split('/')[2]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
