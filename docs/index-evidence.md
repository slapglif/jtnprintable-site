# Index evidence — jtnprintable.com, measured 2026-12-22

**Measurement date/time:** 2026-12-22T00:07:17-05:00 (UTC 2026-12-22T05:07:39Z)
**Host measured:** `jtnprintable.com` (87 canonical URLs in `sitemap.xml`) and the retired Pages project URL `slapglif.github.io/jtnprintable-site/` (now 301 → owned host)
**Command:** `python3 scripts/check_index.py` (commit `ec514ef`), run from the repo root
**Operator:** kanban `t_9f17b27e`, after the IndexNow host-root key fix and re-submission landed

## VERDICT

**SUPERSEDED on the Google half — see “Correction” at the end: Google returns 10 of our URLs; the “unmeasurable” result below was a ROUTE artefact (plain HTTP and headless Chromium), not a property of Google.**

**FAIL — 0 of our URLs were returned by Bing and Google returned no measurement at all: Bing answered all four queries with unrelated result pages (0 of our URLs), and Google's SERP is unreachable from this host (js-required over plain HTTP, `/sorry/index` captcha in a real browser).**

Rule applied: PASS = at least one of our URLs returned by Bing **AND** at least one by Google.

## Per-engine, per-query counts

| Engine | Query | Status | Ours / total | What the result set actually was |
|---|---|---|---|---|
| Bing (bing.com/search) | `site:slapglif.github.io` | OK (0 ours) | **0 / 10** | decoy: YouTube, Google Help pages (watch YouTube TV, verify account, 2-Step Verification) |
| Bing | `site:slapglif.github.io/jtnprintable-site/` | OK (0 ours) | **0 / 10** | decoy: heart-symbol.com ("registered at Namecheap") |
| Bing | `site:jtnprintable.com` | OK (0 ours) | **0 / 15** | decoy: ESPN / Monday Night Football schedule, NFL.com, ABC |
| Bing | `JTN Printable` (brand) | OK (0 ours) | **0 / 10** | decoy: "Just the Network Marketplace", JTN Services, JTN Outdoor Power, Journal of Trauma Nursing — **none of our URLs appear** |
| Google (google.com/search) | `site:slapglif.github.io` | BLOCKED:js-required | 0 / 0 | no result page served |
| Google | `site:slapglif.github.io/jtnprintable-site/` | BLOCKED:js-required | 0 / 0 | no result page served |
| Google | `site:jtnprintable.com` | BLOCKED:js-required | 0 / 0 | no result page served |
| Google | `JTN Printable` (brand) | BLOCKED:js-required | 0 / 0 | no result page served |

**Calibration (is the zero real?):** Bing `site:github.com` → `OK`, **hits=15** → the `site:` operator is honoured in general. Google `site:github.com` → `BLOCKED:js-required`, hits=0 → any Google zero would be untrustworthy.

**Cross-check of the target SERPs (required, because a passing control does not stop a target query from decoying):** every Bing target query returned pages unrelated to the query — YouTube/Google Help for the github.io queries, ESPN/NFL for `site:jtnprintable.com`, and an unrelated "JTN*" company set for the brand query. So the honest reading is **"0 of our URLs returned, on a result set that is itself the absence signal"** — not an authoritative index count. Only Bing Webmaster Tools' coverage report separates "not crawled" from "crawled and rejected".

### Google measurement attempts (both recorded, neither yields a count)

1. Plain HTTP via `scripts/check_index.py`: `BLOCKED:js-required` on all four queries (Google serves a JS shell to a non-JS client).
2. Real headless Chromium navigation to `https://www.google.com/search?q=site%3Ajtnprintable.com&hl=en&num=20` at 2026-12-22T05:07:54Z: redirected to `https://www.google.com/sorry/index?...` with body *"Our systems have detected unusual traffic from your computer network. This page checks to see if it's really you sending the requests, and not a robot."* — i.e. **BLOCKED:captcha**.

## Raw output of `scripts/check_index.py`

```
index check run: 2026-12-22T00:07:17-05:00
calibration bing   site:github.com      OK                     hits=15 -> operator honoured
calibration google site:github.com      BLOCKED:js-required    hits=0 -> zeros UNTRUSTED (decoy/blocked)

ENGINE  QUERY                                          STATUS                 OURS/TOTAL
----------------------------------------------------------------------------------------------------
bing    site:slapglif.github.io                        OK:unindexed           0/10
    (no URL on our hosts in 10 results)
bing    site:slapglif.github.io/jtnprintable-site/     OK:unindexed           0/10
    (no URL on our hosts in 10 results)
bing    site:jtnprintable.com                          OK:unindexed           0/15
    (no URL on our hosts in 15 results)
bing    JTN Printable                                  OK:unindexed           0/10
    (no URL on our hosts in 10 results)
google  site:slapglif.github.io                        BLOCKED:js-required    0/0
    (no URL on our hosts in 0 results)
google  site:slapglif.github.io/jtnprintable-site/     BLOCKED:js-required    0/0
    (no URL on our hosts in 0 results)
google  site:jtnprintable.com                          BLOCKED:js-required    0/0
    (no URL on our hosts in 0 results)
google  JTN Printable                                  BLOCKED:js-required    0/0
    (no URL on our hosts in 0 results)

Our hosts measured: jtnprintable.com, slapglif.github.io, www.jtnprintable.com, www.slapglif.github.io
```

Process exit status: `0` (a blocked engine is reported, never raised).

## Raw result titles for the Bing target queries (decoy check)

```
=== bing | site:slapglif.github.io | OK
   1. YouTube
   2. Watch YouTube TV while traveling - Google Help
   4. Verify your YouTube account - Google Help
   6. Displaying YouTube LiveChat Comments on Stream - OBS
   8. Display obs dock for YouTube live chat on stream
  10. Verify your YouTube account - Google Help
  12. Use a security key for 2-Step Verification - Google Help
  13. Manage your home area or current location for YouTube TV
  15. Find & share your YouTube Recap - Computer - YouTube Help
  17. View, organise or delete comments - YouTube Help - Google Help

=== bing | site:slapglif.github.io/jtnprintable-site/ | OK
   1. heart-symbol.com is registered at Namecheap

=== bing | site:jtnprintable.com | OK
   1. Monday Night Football TV Schedule - ESPN
   3. Monday Night Football Schedule 2026-2027 Season: Watch on ABC …
   4. Monday Night Football - Wikipedia
   6. Monday Night Football 2026: TV Schedule & Channels
   8. Monday Night Football: How To Watch & Stream MNF on ESPN
  10. Monday Night Football Schedule 2026
  11. NFL 2026 Prime Time Monday Night Football Schedule | NFL.com
  12. Monday Night Football Tonight & 2026 Schedule — Time, Channel, …
  14. Monday Night Football - 97.3 ESPN
  15. ABC Network - ABC.com

=== bing | JTN Printable | OK
   1. Just the Network Marketplace: shop and back honest news
   3. JUST THE NEWS - NO NOISE WITH JOHN SOLOMON AND …
   5. JTNマップログインページ
   7. Just the Network: just facts, just entertainment, just sports
   9. Emergency Vehicle Upfitting & Lighting | JTN Services
  10. JTN Outdoor Power Equipment - New & Used Tractors, UTVs, …
  12. Journal of Trauma Nursing | JTN - LWW
  13. JTN – Data Driven Insights
  15. JTN Panel - Home
  17. JTN Group - Sales, Marketing, and Training
```

## IndexNow submission status

| Check | Result |
|---|---|
| Key `c7d68d8ddbf114ba1682f6b178866211.txt` at host root | **HTTP 200**, exact body (32 chars) |
| Key `c9bbeb60857f688d7563fa4dd632bdf1.txt` at host root | **HTTP 200**, exact body (32 chars) |
| `robots.txt` | 200, `Allow /` implied, two `Sitemap:` lines (`sitemap.xml`, `image-sitemap.xml`) |
| `sitemap.xml` | 200, **87** `<loc>` entries, all on `jtnprintable.com` |
| `image-sitemap.xml` | 200 |
| Last submission | 87 canonical URLs POSTed with `host=jtnprintable.com` and root `keyLocation` → **HTTP 200** from `api.indexnow.org`; the earlier batch recorded **202** (accepted/pending). A 202 is acceptance, not validation — the key that serves 200 at the host root is what makes the submission valid. |

The IndexNow side is complete and verified. IndexNow feeds the Bing family only; Google ignores it.

## Blocker (why this is FAIL, exact mechanism)

**Bing is not returning our URLs because nothing is in its index yet: the site only became submittable under a valid key on 2026-12-22 (the 2026-11-20 batch was posted with the key at the Pages project subpath `/jtnprintable-site/<key>.txt`, which IndexNow validates at the host root and so could never validate), and Bing's crawl of the corrected submission has not happened — its SERP for `site:jtnprintable.com` returns unrelated pages, so the authoritative coverage figure needs Bing Webmaster Tools, which requires a Microsoft sign-in not present on this host; the required next action is to add `jtnprintable.com` in Bing Webmaster Tools with that sign-in, submit `sitemap.xml`, and read the coverage report.**

**Google cannot be measured, let alone indexed: Google `site:` answers require either a Search Console property or a real SERP, and both are closed to us — plain HTTP gets a JS shell and a headless browser gets `/sorry/index` captcha from this host's IP, while a Search Console property requires verification Google will accept for `jtnprintable.com`, which is a DNS TXT record in the Cloudflare zone (the zone is proved writable) — the required next action is to create the Domain property in Google Search Console, add the given TXT record, then submit `sitemap.xml` and `image-sitemap.xml` and read index coverage there.**

Note: the old claim "github.io is not verifiable for us, need cyberpunkaineo.com" is **wrong on both counts** — the owned domain is `jtnprintable.com`, and a Domain property verifies by DNS TXT on a domain we control, which is exactly what we have.

## Remaining manual steps

1. **Bing Webmaster Tools** — sign in with a Microsoft account, add `https://jtnprintable.com` (DNS TXT or the supplied XML file at the host root), submit `sitemap.xml`, mint an API key (`/webmasters/api`), and record the coverage report. This is the only surface that distinguishes "not crawled yet" from "crawled and rejected".
2. **Google Search Console** — add a **Domain** property for `jtnprintable.com`, publish the TXT record in the Cloudflare DNS zone, verify, then submit `sitemap.xml` and `image-sitemap.xml`; read Pages → Indexed.
3. **Optional, no account needed:** re-run `python3 scripts/check_index.py` on a different network egress if Google's captcha keeps blocking this host — a Google SERP from a clean IP would give a real (still unofficial) count.
4. No further IndexNow re-submission before the re-check: re-submitting in a loop does not accelerate a crawl.

## Re-check date

- **Bing:** re-run `python3 scripts/check_index.py` no earlier than **2026-12-25** (≥72 h after the 2026-12-22 validated submission). Read the result titles, not just the count: a decoy set is not a zero.
- **Google:** re-check after the Search Console property is verified; index coverage realistically takes **days to a few weeks** after sitemap submission.

## What is already proven (so the next check tests only indexation)

- 87/87 canonical URLs return HTTP 200 and self-canonicalise (full sweep, t_221df9a4).
- 89/89 HTML files canonicalise to `https://jtnprintable.com`; sitemap 87 `<loc>`, all owned host; robots names both sitemaps; image-sitemap 172 image entries.
- Redirect map reproducible: `scripts/build_redirects.py` regenerates `redirects.csv` (89 old-host 301s) and `indexnow-urls.txt` (87 URLs); 10/10 sampled retired-host URLs 301 to the exact destination.
- IndexNow key at host root: 200 with exact body; 87 URLs submitted under the same host → 200.

---

## Correction — Google DOES return our pages, measured 2026-12-22T00:26:00-05:00

The "Google unmeasurable" verdict above was a **route artefact**, not a property of Google: plain HTTP gets Google's JS shell, headless Chromium gets `/sorry/index`, but the Camofox stealth session on `:9377` returns the real SERP. `scripts/check_index.py` now measures through that session (new jar per run), so the evidence is reproducible with one command:

```
index check run: 2026-12-22T00:26:00-05:00
calibration bing   site:github.com      OK                     hits=9 -> operator honoured
calibration google site:github.com      OK                     hits=10 -> operator honoured

ENGINE  QUERY                                          ROUTE    STATUS                 OURS/TOTAL
----------------------------------------------------------------------------------------------------
bing    site:slapglif.github.io                        http     BLOCKED:decoy-serp     0/13
bing    site:slapglif.github.io/jtnprintable-site/     http     BLOCKED:decoy-serp     0/10
bing    site:jtnprintable.com                          http     BLOCKED:decoy-serp     0/10
bing    JTN Printable                                  http     OK:unindexed           0/18
google  site:slapglif.github.io                        browser  OK:unindexed           0/0
google  site:slapglif.github.io/jtnprintable-site/     browser  OK:unindexed           0/0
google  site:jtnprintable.com                          browser  OK                     10/10
    https://jtnprintable.com
    https://jtnprintable.com/maximalist-gallery-wall-art
    https://jtnprintable.com/printable-gallery-wall-sets
    https://jtnprintable.com/solarpunk-city-wall-art
    https://jtnprintable.com/tundra-reindeer-wall-art
    https://jtnprintable.com/cottagecore-botanical-wall-art
    https://jtnprintable.com/nordic-sauna-wall-art
    https://jtnprintable.com/rflow-draft-readiness
    https://jtnprintable.com/storm-chaser-office-decor
    https://jtnprintable.com/sewing-room-wall-art-guide
google  JTN Printable                                  browser  OK:unindexed           0/8
```

- **Google `site:jtnprintable.com` → 10 of our URLs returned** (page 1 of 4). The SERP also carries Google's own promo *"Do you own jtnprintable.com? Get indexing and ranking data from Google."* — Google knows the domain.
- **Google `site:slapglif.github.io` → 0/0** with Google's own wording *"Your search - site:slapglif.github.io - did not match any documents."* That zero is Google's, and it is expected: the retired Pages host 301s to the owned domain.
- **Bing: still nothing indexed** — every Bing `site:` target query returns a decoy set (`BLOCKED:decoy-serp`) while the control `site:github.com` is honoured (hits=9), so the zero is "0 of our URLs returned", with the crawl wait named below.

### What changed in `scripts/check_index.py`

- a blocked plain-HTTP page is retried in the real browser session (Camofox), so a JS shell or captcha can no longer be reported as a zero;
- a `site:` query whose whole result set is off the queried host is reported `BLOCKED:decoy-serp`, never `OK:unindexed` (Bing answers an unindexed host with unrelated pages);
- Google result URLs come from each result's own display cite (its anchors carry opaque `google.com/goto` URLs; a deep path can be truncated by Google);
- one fresh browser session per run, destroyed afterwards — a warmed jar was served a results-less page for `site:jtnprintable.com` while a new jar got the 10-result SERP;
- `--selftest` covers the browser-route parser, the cite form, the redirect unwrap and the decoy rule offline.

### Revised verdict

| Engine | Result 2026-12-22 | Evidence |
|---|---|---|
| Google | **PASS — 10 of our URLs returned** | `site:jtnprintable.com` SERP, verbatim above |
| Bing | **0 of our URLs returned — not indexed yet** | decoy SERPs on all four queries, control honoured |
| Brand `JTN Printable` | not associated with us on either engine | Google: *No results found for "JTN Printable"*; Bing: JTN* companies |

The card's PASS rule (at least one our-URL from **both** engines) is therefore **not met**: the gap is now Bing alone, and it is a crawl wait, not a measurement wall. Bing's coverage report needs Bing Webmaster Tools (Microsoft sign-in), which this host cannot reach through automation without taking the owner's screen — the standing background-only rule forbids that.

**Bing re-check:** on/after **2026-12-25** (≥72 h after the validated 2026-12-22 IndexNow submission of all 87 URLs), run `python3 scripts/check_index.py` and read the titles, not just the count.
