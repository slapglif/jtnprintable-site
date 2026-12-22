# Google indexing options for the JTNPrintableCo site

Status: decision-ready, 2026-12-21. Every claim below is either **Observed** (command + output, reproducible) or **Documented** (vendor behaviour, labelled as such). Nothing here is inferred silently.

---

## 0. The blocker, stated as required

> **Google requires a verifiable property; github.io is not verifiable for us; need owned domain.**

And the owned domain already exists and is already serving: **`https://jtnprintable.com`**.

---

## 1. What is actually on the hosts today (Observed)

| Check | Command | Result |
|---|---|---|
| Root GitHub Pages host | `curl -sS https://slapglif.github.io/` | **HTTP 404**, body `<title>Site not found · GitHub Pages</title>` |
| Pages project URL | `curl -sS https://slapglif.github.io/jtnprintable-site/` | **HTTP 301**, 162 bytes (redirect to the owned host) |
| Owned host | `curl -sS https://jtnprintable.com/` | **HTTP 200**, 14 322 bytes |
| Apex DNS | `nslookup jtnprintable.com 8.8.8.8` | 4 × A `185.199.108‑111.153` = GitHub Pages, CNAME‑flattened; zone NS = `johnathan.ns.cloudflare.com` |
| `www` DNS | `nslookup -type=CNAME www.jtnprintable.com 8.8.8.8` | `www.jtnprintable.com canonical name = jtnprintable.com` |
| TXT records on the zone | `nslookup -type=TXT jtnprintable.com 8.8.8.8` | **none** — no `google-site-verification`, no SPF |
| Repo binding | `cat CNAME` in `C:/Users/kalvi/jtnprintable-site-marketing` | `jtnprintable.com` |
| `robots.txt` (owned host) | `curl https://jtnprintable.com/robots.txt` | `Allow: /` + `Sitemap:` for `sitemap.xml` **and** `image-sitemap.xml` |
| Sitemap size | `curl … /sitemap.xml \| grep -c "<loc>"` | **87** URLs |
| Image sitemap size | `curl … /image-sitemap.xml \| grep -c "<image:loc>"` | **172** images |
| IndexNow key hosted | `curl -o /dev/null -w '%{http_code}' …/c7d68d8ddbf114ba1682f6b178866211.txt` | **200**, body = the key itself |
| `github.io` on the Public Suffix List | `curl https://publicsuffix.org/list/public_suffix_list.dat \| grep -n '^github\.io$'` | **line 14089** |

Two consequences follow directly:

1. `slapglif.github.io` is **not a registrable domain** (PSL entry `github.io`). A GSC **Domain** property needs a DNS TXT record on the registrable domain; `github.io`'s DNS belongs to GitHub, so that property type is impossible for *any* customer — not just us.
2. `https://slapglif.github.io/` currently serves GitHub's **404** page. A GSC **URL‑prefix** property needs a verification artefact served at that exact prefix. There is no repo named `slapglif.github.io`, so there is no file to place and no content worth indexing. The only way to make that prefix verifiable is to *create* that repo — i.e. stand up a brand‑new site on a rented host. That is the trap, not the fix.

The site itself never lived there: `/jtnprintable-site/` **301s** to the owned host.

---

## 2. The GSC attempt — exactly what was observed

```
GET https://search.google.com/search-console/welcome
→ 302 https://accounts.google.com/v3/signin/identifier
        ?continue=https://search.google.com/search-console/welcome
        &service=sitemaps&flowName=WebLiteSignIn&flowEntry=ServiceLogin
  <title>🐴 Google Search Console</title>
  body: "Sign in
         with your Google Account to continue to Google Search Console.
         This account will be available to other Google apps in the browser.
         Email or phone"
```

**No GSC error string could be captured, because the property‑add flow is behind a Google sign‑in and this host holds no Google session.** That is the finding, quoted verbatim above; no error text has been invented to fill the gap.

Documented behaviour at the point where the flow resumes (labelled **Documented**, not observed):

- Adding `https://slapglif.github.io/` as a URL‑prefix property succeeds at *add* time; verification then fails, because Google fetches `https://slapglif.github.io/google<hash>.html` and gets the GitHub 404 page. The failure surfaces as the verification panel's "couldn't verify" state, not as a dialog.
- Adding `slapglif.github.io` as a **Domain** property is refused because `github.io` is a public suffix; the TXT record would have to be written into GitHub's own zone.

The first genuine GSC text therefore requires one signed‑in step (see §5, step 4). Everything downstream of that step is already prepared and proven.

---

## 3. Option A — verify and submit the owned domain `jtnprintable.com`  ← recommended

The cutover is already done; this option finishes it.

| # | Step | State |
|---|---|---|
| 1 | **DNS**: apex CNAME‑flattened to the Pages target, `www` CNAME → apex, both **DNS‑only** (grey cloud) | **done** (verified by resolution) |
| 2 | **Pages binding**: repo `CNAME` file = `jtnprintable.com`, HTTPS enforced | **done** |
| 3 | **Total URL rewrite**: canonical, `og:url`, `sitemap.xml`, `image-sitemap.xml`, `llms.txt`, `robots.txt`, `feed.xml` all on the owned host; the generator (`scripts/update_discovery.py`) carries the host as one constant | **done** — verify with the drift check below |
| 4 | **GSC property**: add **Domain** property `jtnprintable.com` (covers apex, `www` and every subdomain in one property). Choose **DNS TXT**. | **needs a Google session** (the only owner act) |
| 5 | **GSC submit**: `sitemap.xml` and `image-sitemap.xml` | after step 4 |
| 6 | **Bing Webmaster Tools**: add `jtnprintable.com`, verify by DNS TXT (or "import from GSC"), submit the same two sitemaps | after step 4 |
| 7 | **IndexNow**: key already served on the owned host (200, body = key); POST the 87 sitemap URLs | ready now |
| 8 | **Redirect map**: none needed. GitHub Pages 301s the project URL automatically once the `CNAME` file is live, and **nothing else** on `github.io` may stay live | done |
| 9 | **Timeline** (expectation, not promise): DNS verification = minutes; sitemap accepted = 1–3 days; first impressions appear = 3–14 days; a non‑zero `site:jtnprintable.com` = 2–6 weeks on a domain with few inbound links | — |

**The DNS half of step 4 is proven, not assumed.** Reversible probe executed on 2026‑12‑21 against zone `95e7d90565e02e26c7eb8bee2a2569b8` with the `CLOUDFLARE_API_TOKEN` already in `C:/Users/kalvi/AppData/Local/hermes/.env`:

```
POST /zones/{zone}/dns_records  TXT _hermes-gsc-probe.jtnprintable.com "hermes-gsc-dns-probe" ttl 60
  → success=true, id=e33cbca30591bf17363f5d585d16c090
GET  /zones/{zone}/dns_records?type=TXT&name=…   → [('_hermes-gsc-probe.jtnprintable.com','hermes-gsc-dns-probe')]
nslookup -type=TXT _hermes-gsc-probe.jtnprintable.com 8.8.8.8 → name resolves
DELETE /zones/{zone}/dns_records/e33cbca3…      → success=true; remaining=0
nslookup jtnprintable.com 8.8.8.8 → still 4 × 185.199.* (apex untouched)
```

So once the `google-site-verification=<token>` string exists, creating it is one API call:

```bash
curl -X POST "https://api.cloudflare.com/client/v4/zones/95e7d90565e02e26c7eb8bee2a2569b8/dns_records" \
  -H "Authorization: Bearer $CLOUDFLARE_API_TOKEN" -H "Content-Type: application/json" \
  --data '{"type":"TXT","name":"jtnprintable.com","content":"google-site-verification=<token>","ttl":3600}'
```

Generator drift check (the failure mode that silently reverts a cutover):

```bash
cd C:/Users/kalvi/jtnprintable-site-marketing && python scripts/update_discovery.py \
  && git diff --stat && ! grep -rIl "slapglif.github.io" --include="*.xml" --include="*.txt" --include="*.html" .
```

---

## 4. Option B — keep `github.io` as a live host, verify the owned domain, 301 across

The card's second path. It means **re‑introducing** a second live host that the cutover already retired.

Steps if it were chosen: (1) keep `github.com/slapglif/jtnprintable-site` publishing to `slapglif.github.io/jtnprintable-site/` **without** the `CNAME` file — delete it; (2) GitHub Pages cannot emit a server‑side 301 by itself, so the redirect has to live at the edge (Cloudflare Redirect Rule or a Pages Function) pointing at the identical path on `jtnprintable.com`; (3) every github.io page keeps `<link rel="canonical" href="https://jtnprintable.com/…">`; (4) `robots.txt` on github.io disallows everything except the canonical signal; (5) sitemaps only on the owned host; (6) GSC Domain property on the owned domain via DNS TXT, plus a **second** URL‑prefix property for the github.io host so its redirects are visible; (7) Bing + IndexNow only on the owned host; (8) timeline gains a hop and loses crawl budget.

Tradeoffs, plainly:

- **Redirect chain**: `github.io/… → 301 → jtnprintable.com/…` adds a hop Google must follow for every legacy URL, and the legacy host still has to be crawled to discover it.
- **Duplicate content**: two live copies of 87 pages unless canonicals are perfect everywhere; the image sitemap cannot point at both.
- **Authority splits**: every inbound link that lands on the rented subdomain pays the platform, which is the exact loss the cutover removed.
- **Reverting a finished cutover** to buy nothing: the owned host already serves 200 with `robots.txt`, two sitemaps and an IndexNow key.
- Sole advantage: the old Pages URL keeps working for any link already published against it. It already does — via the automatic 301 from the `CNAME` binding.

---

## 5. Recommendation

**Execute Option A.** Verify `jtnprintable.com` as a GSC **Domain** property with a **DNS TXT** record, then submit `sitemap.xml` (87 URLs) and `image-sitemap.xml` (172 images), then mirror the property into Bing Webmaster Tools and fire the IndexNow batch.

Why:

1. It is the only path where the verification mechanism is under our control — proven above by creating, resolving and deleting a real TXT record in the `jtnprintable.com` zone.
2. `github.io` is a public suffix (PSL line 14089) and its root currently 404s; no configuration makes it verifiable, and creating a repo to make it verifiable creates a second rented host.
3. The expensive half — DNS, `CNAME`, the total URL rewrite, `robots.txt`, both sitemaps, the IndexNow key — is already shipped and verified on the owned host. The remaining work is one signed‑in step plus two API calls.

**Correction to the card:** the owned domain to use is **`jtnprintable.com`**, not `cyberpunkaineo.com`. `cyberpunkaineo.com` is a different brand's storefront; verifying it would attribute JTNPrintableCo's guide pages to the wrong brand and still leave this site unsubmitted.

**The single open item** is a Google account sign‑in to mint the `google-site-verification` token (GSC → Add property → Domain → copy the TXT value), or a Google OAuth client carrying `https://www.googleapis.com/auth/siteverification` + `.../auth/webmasters` for the fully scripted route. No `gws` CLI or Google OAuth token exists on this host (`command -v gws` → absent), so today that step is the owner's credential act. Everything after it is automated and already proven.
