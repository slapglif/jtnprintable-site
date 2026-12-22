# AI-assistant citation probe — JTN Printable

Measures whether the big AI answer surfaces name or link **jtnprintable.com** when a shopper asks
for what the shop actually sells. It replaces "we are probably not cited" with a dated, repeatable
number.

- **Measured:** 2026-12-22, signed-out sessions, from this host.
- **Result: 0 of 25 rows cited the store. Citation rate 0.0 %.**
- Store under test: JTN Printable / JTNPrintableCo — 130 active Etsy listings of printable
  gallery-wall art sets, digital download only, $9.99.

## What was run

8 buyer-style prompts (`prompts.json`, frozen at version 1) against four answer surfaces, one fresh
session per prompt:

| # | intent | prompt |
|---|--------|--------|
| 1 | room type — game room, six-piece set | `printable wall art set of six for a game room` |
| 2 | room type — sauna bathroom, digital download | `digital download art for a sauna bathroom` |
| 3 | specific theme — celestial moon phase | `celestial moon phase printable wall art set for a bedroom` |
| 4 | price band | `printable wall art sets under $15 instant download` |
| 5 | room type — coastal cottage lake house | `coastal cottage printable wall art for a lake house` |
| 6 | gift / bundle intent | `printable wall art bundle gift for a new home` |
| 7 | where to buy printable art | `where to buy printable wall art digital downloads` |
| 8 | generic category | `best printable gallery wall sets digital download` |

## Result

| assistant | surface | rows | CITED | NOT CITED | ERROR | citation rate |
|---|---|---|---|---|---|---|
| `google_ai_mode` | Google AI Mode (`google.com/ai?q=…`), signed out | 8 | 0 | 8 | 0 | 0 % |
| `bing_ai_mode` | Microsoft Bing AI Mode / Copilot (`bing.com/copilotsearch?q=…`), signed out | 8 | 0 | 8 | 0 | 0 % |
| `brave_ask` | Brave Ask / Leo (`search.brave.com/ask?q=…`), signed out | 8 | 0 | 8 | 0 | 0 % |
| `perplexity-anonymous` | Perplexity (`perplexity.ai`), signed out | 1 | 0 | 1 | 0 | 0 % |
| **overall** | | **25** | **0** | **25** | **0** | **0.0 %** |

Every row: store not named (`named_store=false`), store URL not cited (`url_cited=false`).
Perplexity contributes one row only — its signed-out quota cuts you off with
"Sign up and repeat your request" after a single query, so it cannot cover 8 prompts.

**What the assistants cite instead:** Etsy overwhelmingly — 64 of the citation links across the
25 answers point at `etsy.com` listings (individual sellers' printable sets). The rest are
`freepik.com`, `artstation.com`, `thecottagemarket.com`, `dreamstime.com`, `vecteezy.com`,
`stockcake.com`, `pinterest.com`. Our Etsy shop competes in the same query space and is not
surfaced either.

## Why NOT CITED is the expected result today

This is not an access problem. `robots.txt` is `User-agent: * / Allow: /` and `llms.txt` is served
(HTTP 200, 130 listings), so nothing blocks a crawler or an assistant's fetcher.

> **A NOT CITED verdict is expected while the store is absent from the underlying web indexes:**
> the assistants ground on the indexes, and the site is not in them yet.

Measured on the same day, on the indexing workstream:

- **t_881238d5** — the Google/Bing indexing workstream (parent of this measurement).
- **t_705a7803** — Bing/IndexNow verification, 2026-12-22: 0 of the 86 submitted URLs returned on
  all four queries; the 2026-11-20 IndexNow batch could never have validated because the key file
  sat at `/jtnprintable-site/<key>.txt` instead of the host root.
- **t_f10edbbb** — `scripts/check_index.py`, the repeatable Bing/Google index check.

Read together: no index → nothing to ground on → no citation. This probe is the downstream half of
that chain; re-running it after the indexing card starts returning non-zero is the test of whether
indexing actually bought assistant visibility.

## Honest limitations

- **Google AI Mode renders its source chips without `href` attributes**, so for those 8 rows the
  citation list is empty by construction (`citations_in_dom: false` in the log). The verdict there
  rests on the answer text, which never named the shop. It does not prove Google showed no source
  chips at all.
- Signed-out sessions only. A signed-in account may personalise its answers.
- One run, one day, one egress IP: this is a snapshot, not a distribution. Repeat the probe to
  measure change.
- Two first attempts were lost to bot walls / product errors and re-recorded once: Google AI Mode
  prompt 1 returned Google's "unusual traffic" CAPTCHA, Bing AI Mode prompt 2 returned "An
  unexpected error occurred". The log holds the successful second attempt; both are still visible
  in this card's run history.
- Chromium (`browser_exec`) cannot run these surfaces from this host: Perplexity serves one
  anonymous query then gates, Google and Brave serve CAPTCHAs, DeepSeek 403s. All runs went through
  **Camofox** on `:9377` (`camofox-browser-ops` skill).

## Re-running the probe

```sh
# 1. stealth browser up (idempotent; prints "[ok] camofox already answering on :9377")
C:/Users/kalvi/store-framework/tools/start-camofox.sh

# 2. record raw answers - one fresh session per prompt, 8 rows per assistant
cd C:/Users/kalvi/jtnprintable-site-marketing
python probe/run_citation_probe.py --assistant bing_ai_mode
python probe/run_citation_probe.py --assistant brave_ask
python probe/run_citation_probe.py --assistant google_ai_mode
#   --prompts 1-4      subset        --force   re-record existing rows

# 3. rebuild the dated log + tally from whatever raw answers exist
python probe/build_citation_log.py            # -> probe/citation-probe-<YYYY-MM-DD>.json
```

Rules that keep it comparable:

- **Prompts are frozen.** Rewording or adding a prompt means bumping `version` in `prompts.json`
  and starting a new dated log — never editing the file in place, or earlier numbers stop being
  comparable.
- **Raws are the evidence.** `probe/raw/<assistant>_p<N>.json` keeps the full page text and every
  citation href as served. Verdicts are computed from those by `build_citation_log.py`
  (`CITED` / `NOT CITED` / `ERROR`), never typed by hand.
- **`CITED` is strict:** `jtnprintable.com` or `slapglif.github.io/jtnprintable-site` must appear in
  the answer text or the surface's own citation list. Naming the Etsy shop without a URL is
  `named_store=true`, `url_cited=false`.
- **`ERROR` is a verdict, not a skip:** a CAPTCHA page, a product error, or an answer under 300
  characters is recorded as `ERROR` with the page text, so a blocked run can never masquerade as a
  clean zero.

## Files

| path | what |
|---|---|
| `probe/prompts.json` | frozen 8 prompts + row schema + match rule |
| `probe/run_citation_probe.py` | drives one surface through Camofox, writes `probe/raw/` |
| `probe/build_citation_log.py` | computes verdicts, writes the dated log + tally |
| `probe/citation-probe-2026-12-22.json` | this run: 25 rows, machine-readable |
| `probe/raw/` | 25 raw responses with full answer text and citation URLs |

Card: kanban `store-stack` **t_3626f7dd** (parent **t_2a81adbf**).
