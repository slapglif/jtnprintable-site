# JTN Printable — Gallery Wall Collections

Public site: https://jtnprintable.com/?utm_source=github&utm_medium=repository_readme&utm_campaign=owned_discovery_2026q3

Original printable gallery-wall collection pages with clear digital-download disclosures and direct, tagged Etsy listing links.

- Coastal Cottage Wall Art
- Tropical Aquarium Wall Art
- Printable Gallery Wall Sets

This repository contains static public site source only. It contains no credentials, browser profiles, Etsy/Pinterest session data, n8n state, or private marketing workspace material.

## Live collection routes

- [Coastal Cottage](https://jtnprintable.com/coastal-cottage-wall-art/?utm_source=github&utm_medium=repository_readme&utm_campaign=owned_discovery_2026q3)
- [Tropical Aquarium](https://jtnprintable.com/tropical-aquarium-wall-art/?utm_source=github&utm_medium=repository_readme&utm_campaign=owned_discovery_2026q3)
- [Up North Cottage](https://jtnprintable.com/up-north-cottage-printable-wall-art/?utm_source=github&utm_medium=repository_readme&utm_campaign=owned_discovery_2026q3)
- [Beach House Bathroom](https://jtnprintable.com/beach-house-bathroom-wall-art/?utm_source=github&utm_medium=repository_readme&utm_campaign=owned_discovery_2026q3)
- [Blue Hydrangea Sailboat](https://jtnprintable.com/blue-hydrangea-sailboat-wall-art/?utm_source=github&utm_medium=repository_readme&utm_campaign=owned_discovery_2026q3)

## Discovery endpoints

- [Sitemap](https://jtnprintable.com/sitemap.xml)
- [RSS collection feed](https://jtnprintable.com/feed.xml)
- [AI discovery map](https://jtnprintable.com/llms.txt)
- [AI-assistant citation probe](https://jtnprintable.com/probe/README.md) — 8 buyer prompts x 4 answer surfaces, measured 2026-12-22 (0 of 25 rows cited the shop)

- [Mahjong Game Room Wall Art Guide](https://jtnprintable.com/mahjong-game-room-wall-art/?utm_source=github&utm_medium=repository_readme&utm_campaign=owned_discovery_2026q3)

## Generating the discovery files

`scripts/update_discovery.py` regenerates `sitemap.xml`, `image-sitemap.xml`, `llms.txt` and
`robots.txt` from the pages on disk, and rebuilds the `llms.txt` catalogue from the shop's
**active Etsy listings** (Etsy v3 API, app2 credential), so the file cannot go stale.

```sh
python scripts/update_discovery.py   # ETSY_APP2_DIR=<store-framework>/tools if not at the default path
```

Idempotent: a second consecutive run is byte-identical, and the `<!-- ... -->` stamp at the top of
`llms.txt` only changes when the contents do. Exits non-zero, leaving `llms.txt` untouched, if the
catalogue fetch errors, returns zero active listings, or comes back short.

## Search-index check (Bing + Google)

`scripts/check_index.py` measures whether the engines return our own URLs. Stdlib only, no keys, read-only.
It fetches over HTTP first and retries a blocked page (Google's JS shell, a captcha) in the Camofox
browser session on `:9377`, using a fresh session per run — a plain-HTTP or headless-only measurement
reports a false zero for Google, which is why the route is printed per row.

```sh
python3 scripts/check_index.py             # live run: one row per engine x query + the raw our-host URLs
python3 scripts/check_index.py --selftest  # offline check of the parser and the BLOCKED path
```

`STATUS` values: `OK:unindexed` = the engine honoured the query and returned none of our URLs;
`BLOCKED:<reason>` = consent/captcha/JS-required page or a decoy result set, so the zero is not a
measurement; `ERROR:<code>` = transport failure. A `calibration` line per engine queries
`site:github.com` first and only trusts zeros when that control returns github.com — Bing serves
unrelated results for a site it has nothing from, which would otherwise read as a real zero.
Google answers plain HTTP with a JS-required shell, so its rows stay `BLOCKED` until fetched
through a real browser session. Exit code is 0 whenever the run completed, blocked or not.

## Redirect map and IndexNow URL list

`scripts/build_redirects.py` derives both artefacts from the pages on disk and their
`rel=canonical`, so they cannot drift from what the site serves:

```sh
python3 scripts/build_redirects.py
```

- `redirects.csv` — every retired `slapglif.github.io/jtnprintable-site/...` URL mapped to its
  `jtnprintable.com` equivalent with `status=301`. The old host already blanket-301s to the owned
  domain; this file is the reproducible record of the intended map.
- `indexnow-urls.txt` — one line per unique canonical URL (87), the batch posted to IndexNow.

It exits non-zero if any page lacks a canonical, canonicalises off the owned host, or if
`sitemap.xml` names a URL that is not a page on disk. A second run is byte-identical.


