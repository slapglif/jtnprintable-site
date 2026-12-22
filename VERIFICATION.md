# VERIFICATION - llms.txt matches the live active-listing count

Date: 2026-12-22 (UTC)
URL: https://jtnprintable.com/llms.txt
Generator: `python scripts/update_discovery.py` (repo `jtnprintable-site-marketing`, HEAD `f55945f`)
Verifier: `verify_llms.py` (this run, exit 0) - fetches the public file and the live catalogue
through the same path the generator uses (`store-framework/tools/etsy_app2.py`,
`shop_listings(state="active")`).

## Result

| Check | Value |
| --- | --- |
| HTTP status of the public URL | 200 |
| Body bytes | 47280 |
| sha256 of served body | `27603338944edcf4f7e04b693ac41e895775745f2488202e5ec02a64a21e26e0` |
| sha256 of repo `llms.txt` | `27603338944edcf4f7e04b693ac41e895775745f2488202e5ec02a64a21e26e0` (identical) |
| Link bullets in the file | 172 (42 owned-site pages + 130 listings) |
| Listing bullets (`etsy.com/listing/<id>`) | 130 |
| Live active listings - API `count` field | 130 |
| Live active listings - rows returned | 130 |
| Ids in the file missing from the live set | 0 |
| Ids in the live set missing from the file | 0 |
| Per-entry title / price / URL mismatches | 0 of 130 |
| Header stamp stated count (`active listings: N`) | 130 |
| `## Shop catalogue - N active Etsy listings` heading | 130 |

Counts are equal on both sides, and the file's own two count statements (stamp and heading)
both equal the 130 entries.

Running the generator again changed nothing: `llms.txt unchanged: 130 active listings`,
exit 0, sha256 identical before and after - so the served file is the freshly generated one and
no redeploy was required. (The generator's only side effect was a `sitemap.xml` `lastmod`
date bump from 2026-12-21 to 2026-12-22, which was reverted to keep this change scoped.)

## Spot checks (3 seeded-random listings)

Seed `20261221`, `random.Random(20261221).sample(sorted(live_ids), 3)`.

| listing_id | title matches API | price matches API | URL matches API | destination HTTP | live per API |
| --- | --- | --- | --- | --- | --- |
| 4537309523 | yes | yes ($9.99 USD) | yes | 403 | state=active |
| 4537322076 | yes | yes ($9.99 USD) | yes | 403 | state=active |
| 4598999586 | yes | yes ($9.99 USD) | yes | 403 | state=active |

**On the 403:** Etsy answers scripted `curl` requests *and* a real headless-browser navigation
of `https://www.etsy.com/listing/<id>` with its bot wall (page title `🐴 etsy.com`, empty body) -
it is not a dead link. Liveness for each spot-checked listing is therefore proven through the
public v3 API read `GET /v3/application/listings/{id}`: the listing exists, is `state=active`,
and its `url` field is byte-identical to the URL published in `llms.txt`.

## Canonical URL

Unchanged: `https://jtnprintable.com/llms.txt` (same path served before this task; no redirect,
no new host, no 404).
