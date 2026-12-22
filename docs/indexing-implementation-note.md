# Indexing implementation note — single canonical host

Date: 2026-12-21. Task: t_221df9a4 (parent t_9a42dce8, `docs/google-indexing-options.md`).

## The card's premises were already stale — and two were wrong

The card asked for a hosting move to `cyberpunkaineo.com` plus a redirect map for "86 submitted
URLs". Neither premise holds:

- `cyberpunkaineo.com` is a different brand's Shopify store. The owned domain for this site is
  **`jtnprintable.com`**, and it was already attached before this task started (commit `d07686f`:
  CNAME + absolute-base rewrite).
- The site was **not** on `github.io` any more. `slapglif.github.io/` returns GitHub's HTTP 404
  "Site not found" and `slapglif.github.io/jtnprintable-site/...` blanket-301s to the owned host.
- The submittable URL count is **87**, not 86.

So there was no migration to perform. The real gap was the two things the card names second:
a **reproducible redirect map** and a **re-submission under the final canonical URLs**. Both are
now in place.

## What changed

| Artefact | State |
| --- | --- |
| `scripts/build_redirects.py` | new — derives the map from the pages on disk and their `rel=canonical`; fails loudly on a missing or off-host canonical |
| `redirects.csv` | new — 89 rows, one 301 per retired `slapglif.github.io/jtnprintable-site/...` URL |
| `indexnow-urls.txt` | new — 87 unique canonical URLs, the batch actually posted |
| `README.md` | Discovery-endpoint links repointed from the retired Pages host to `jtnprintable.com`; new section documenting the two artefacts |
| every page's `rel=canonical` | **already correct** — 89/89 point at `https://jtnprintable.com/...`; no edit needed |
| `sitemap.xml` / `image-sitemap.xml` / `robots.txt` | **already correct** — 87 URL / 172 image entries, all on the owned host; robots advertises both sitemaps on that host |

## Verified, live, not asserted

- Canonical spot-check: 12 URLs spread across the list — **12/12 HTTP 200 with
  `rel=canonical` equal to the URL itself**.
- Retired-host spot-check: 10 URLs spanning both directory pages and flat `.html` pages —
  **10/10 return `301` with a `Location` exactly equal to the `redirects.csv` destination**.
- Machine surfaces fetched live: `/sitemap.xml`, `/robots.txt`, `/image-sitemap.xml`, `/feed.xml`
  name only `jtnprintable.com`; `/llms.txt` names `jtnprintable.com` plus `www.etsy.com` for the
  listing links, which is correct.
- `build_redirects.py` self-check passes and a second run is byte-identical (md5 unchanged).
- IndexNow: the 87 canonical URLs were POSTed with the key file
  `c9bbeb60857f688d7563fa4dd632bdf1.txt` (served at the site root, HTTP 200) to
  `api.indexnow.org/indexnow` and `www.bing.com/indexnow` — **both returned HTTP 200**, which the
  IndexNow spec defines as key validated and URLs accepted. (202 would mean accepted-pending-key.)

## Still requires a human

Nothing about DNS: the apex A records, `www` CNAME and the Pages custom domain already resolve and
serve. Two sign-ins are the only open items, and both are the same class of blocker — they mint a
token only a logged-in owner can create:

1. **Google Search Console** — add `jtnprintable.com` as a **Domain** property and verify by DNS
   TXT. The Cloudflare zone is writable (a create/resolve/delete round trip was proved in the
   parent task), so the TXT record is a 30-second step once a Google session exists. Then submit
   `sitemap.xml` and `image-sitemap.xml`.
2. **Bing Webmaster Tools** — add the site and mint an API key. IndexNow already feeds Bing, but
   the property is what makes coverage and query data visible.

## Expected time to re-index

- **Bing / IndexNow**: hours to ~3 days. The batch was accepted (200) with the key already
  served; Bing usually re-crawls in the same day.
- **Google**: days to a few weeks. A new host with little inbound authority gets crawled slowly
  even with a perfect canonical/sitemap setup; the canonical tags and the 301s are what stop the
  retired host from competing while it waits.
- **Measure it, don't assume it**: `python3 scripts/check_index.py` (queries both hosts plus the
  brand term, with a `site:github.com` calibration so a zero is a real zero). Last measured state
  was zero indexed on Bing; a re-run after ~72h is the first meaningful read.

## Reproduce

```sh
python3 scripts/build_redirects.py   # regenerates redirects.csv + indexnow-urls.txt, self-checks
python3 scripts/check_index.py       # measures whether the engines return our URLs yet
```
