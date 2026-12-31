#!/usr/bin/env python3
"""Check whether Bing and Google return our own URLs for site:/brand queries.

Usage:  python3 scripts/check_index.py [--selftest | --measure [--rung N] | --via harness]

Measured through a real browser session: plain HTTP gets Google's JS shell and
Bing's decoy pages, so http responses are only trusted when they carry result
markup, and BLOCKED http responses are retried through Camofox (:9377) before
any number is reported. A consent / captcha / JS-required page is reported as
BLOCKED, never as 0.
"""
import base64
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

# Both hosts are ours: slapglif.github.io is the Pages project URL that 301s to
# the owned domain, so a bare site: query against either one answers a
# different question. Report them side by side or a zero reads as "invisible".
OUR_HOSTS = {"slapglif.github.io", "www.slapglif.github.io",
             "jtnprintable.com", "www.jtnprintable.com"}

QUERIES = [
    "site:slapglif.github.io",
    "site:slapglif.github.io/jtnprintable-site/",
    "site:jtnprintable.com",
    "JTN Printable",
]
# Control: an engine that honours site: returns github.com URLs for this. When it
# does not, the engine is serving a decoy SERP and its zeros mean nothing.
CONTROL = "site:github.com"

ENGINES = {
    "bing": "https://www.bing.com/search?q={q}&setlang=en&cc=us",
    "google": "https://www.google.com/search?q={q}&hl=en&num=20",
}

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

BLOCK_MARKERS = [
    ("captcha", r"captcha|unusual traffic|/sorry/index|challenge-form|"
                r"verify you are (a )?human"),
    ("consent", r"consent\.(google|bing)\.com"),
    ("js-required", r"enablejs"),
]
# A 200 with no result containers is still a block, not an empty index.
RESULT_MARKER = {"bing": r"class=\"?b_algo", "google": r"/url\?q=|id=\"?search"}

# Camofox: the fingerprint-spoofing browser on this host. Firefox-based, so a
# real document (and a real SERP) comes back where Chromium gets a challenge.
CAMOFOX = {"base": "http://127.0.0.1:9377",
           "key": "proofkey_local_only_not_a_secret_0001",
           "user": "indexcheck"}
# Extract only the result hrefs in the page, as JSON, so the body stays small.
CAMOFOX_JS = {
    # Google's result anchors carry an opaque google.com/goto URL, so read each
    # result's display cite instead - host is exact, a deep path may be truncated.
    "google": ("JSON.stringify(Array.from(document.querySelectorAll('#search a h3'))"
               ".map(function(h){var c=h.closest('div'),e=null;while(c&&!(e=c.querySelector('cite'))){c=c.parentElement;}"
               "return {t:h.innerText.trim(),c:e?e.innerText.trim():''};})"
               ".filter(function(r){return r.c;}))"),
    "bing": ("JSON.stringify(Array.from(document.querySelectorAll('li.b_algo'))"
             ".map(function(b){var a=b.querySelector('h2 a');return a&&a.href;})"
             ".filter(Boolean))"),
}
_camo_up = []


def camofox_up():
    if not _camo_up:
        try:
            req = urllib.request.Request(CAMOFOX["base"] + "/",
                                         headers={"Authorization": "Bearer " + CAMOFOX["key"]})
            with urllib.request.urlopen(req, timeout=3) as r:
                _camo_up.append(r.status == 200)
        except Exception:
            _camo_up.append(False)
    return _camo_up[0]


def camofox_call(method, path, payload=None, timeout=60):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        CAMOFOX["base"] + path, data=data, method=method,
        headers={"Authorization": "Bearer " + CAMOFOX["key"],
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def fetch_camofox(engine, query):
    """Read the SERP in a real browser session. Returns (status, body) like fetch()."""
    tab = None
    try:
        url = ENGINES[engine].format(q=urllib.parse.quote(query))
        tab = camofox_call("POST", "/tabs", {"userId": CAMOFOX["user"],
                                           "sessionKey": "s1", "url": url})["tabId"]
        try:
            camofox_call("POST", "/tabs/%s/wait" % tab,
                         {"userId": CAMOFOX["user"], "timeout": 25}, timeout=40)
        except Exception:
            pass
        # The wait endpoint returns at load-complete, before the result list renders,
        # and a tall promo/AI block pushes results below the fold - scroll to wake them.
        res = "[]"
        for y in (0, 1200, 2600):
            if y:
                camofox_call("POST", "/tabs/%s/evaluate" % tab,
                             {"userId": CAMOFOX["user"],
                              "expression": "window.scrollTo(0,%d)" % y})
                time.sleep(2)
            else:
                time.sleep(4)
            res = camofox_call("POST", "/tabs/%s/evaluate" % tab,
                               {"userId": CAMOFOX["user"],
                                "expression": CAMOFOX_JS[engine]}).get("result") or "[]"
            if res != "[]":
                break
        if not res.startswith("["):
            return "BLOCKED:no-result-markup", ""
        if res == "[]":  # zero anchors: a real empty SERP only if the page says so
            says_zero = camofox_call("POST", "/tabs/%s/evaluate" % tab,
                                     {"userId": CAMOFOX["user"],
                                      "expression": "String(/did not match any documents|"
                                                    "no results found|nothing found/i"
                                                    ".test(document.body.innerText))"}).get("result") or ""
            if "true" in says_zero.lower():
                return "OK", "[]"
            blocked = camofox_call("POST", "/tabs/%s/evaluate" % tab,
                                   {"userId": CAMOFOX["user"],
                                    "expression": "String(/captcha|unusual traffic|"
                                                  "verify you are/i.test(document.body.innerText))"}).get("result") or ""
            return ("BLOCKED:captcha" if "true" in blocked.lower()
                    else "BLOCKED:no-result-markup"), ""
        return "OK", res
    except Exception as e:
        return "BLOCKED:" + type(e).__name__, ""
    finally:
        if tab:
            try:
                camofox_call("DELETE", "/tabs/%s" % tab, {"userId": CAMOFOX["user"]})
            except Exception:
                pass


def fetch_http(engine, query):
    """Return (status, body). status is OK or BLOCKED:<reason> or ERROR:<code>."""
    url = ENGINES[engine].format(q=urllib.parse.quote(query))
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml",
        "Accept-Language": "en-US,en;q=0.9",
    })
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            body = r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace") if e.fp else ""
        for name, pat in BLOCK_MARKERS:
            if re.search(pat, body, re.I):
                return "BLOCKED:" + name, body
        return "ERROR:HTTP%d" % e.code, body
    except Exception as e:  # timeouts, DNS, TLS - never crash the run
        return "ERROR:" + type(e).__name__, ""

    for name, pat in BLOCK_MARKERS:
        if re.search(pat, body, re.I):
            return "BLOCKED:" + name, body
    if not re.search(RESULT_MARKER[engine], body, re.I):
        return "BLOCKED:no-result-markup", body
    return "OK", body


def fetch(engine, query):
    """HTTP first; a blocked HTTP page is retried in the real browser session."""
    status, body = fetch_http(engine, query)
    if status.startswith("BLOCKED") and camofox_up():
        cstatus, cbody = fetch_camofox(engine, query)
        if cstatus == "OK":
            return cstatus, cbody, "browser"
        return status + "+browser-" + cstatus.split(":", 1)[-1], body, "browser"
    return status, body, "http"


def b64url(s):
    s = s.replace("-", "+").replace("_", "/")
    return base64.b64decode(s + "=" * (-len(s) % 4)).decode("utf-8", "replace")


def parse(engine, body):
    """Return the result URLs on the page, one per result (any host)."""
    if body[:1] == "[":  # browser route: hrefs (bing) or display cites (google) from the live DOM
        out = []
        for item in json.loads(body):
            if isinstance(item, dict):  # {"t": title, "c": display cite}
                cite = re.sub(r"\s*›\s*", "/", (item.get("c") or "").strip())
                if cite:
                    out.append(cite if re.match(r"https?://", cite) else "https://" + cite.lstrip("/"))
                continue
            href = item
            enc = re.search(r"[?&]u=a1([A-Za-z0-9_+/=-]+)", href)
            if engine == "bing" and enc:
                try:
                    out.append(b64url(enc.group(1)))
                    continue
                except Exception:
                    pass
            parts = urllib.parse.urlsplit(href)
            # Google keeps result links wrapped in its own /url?q= redirect in the DOM.
            if (parts.hostname or "").endswith("google.com") and parts.path == "/url":
                q = urllib.parse.parse_qs(parts.query).get("q")
                if q:
                    out.append(q[0])
                    continue
            out.append(href)
        return [u for u in out if re.match(r"https?://", u)]
    body = html.unescape(body)
    urls = []
    if engine == "bing":
        # Each result is an <li class="b_algo"> whose link is /ck/a?...&u=a1<base64url>.
        for block in re.split(r'class="?b_algo', body)[1:]:
            enc = re.search(r"[?&]u=a1([A-Za-z0-9_+/=-]+)", block)
            if enc:
                try:
                    urls.append(b64url(enc.group(1)))
                    continue
                except Exception:
                    pass
            direct = re.search(r'href="(https?://[^"]+)"', block)
            if direct:
                urls.append(direct.group(1))
    else:
        for enc in re.findall(r"/url\?q=([^&\"']+)", body):
            urls.append(urllib.parse.unquote(enc))
    return [u for u in urls if re.match(r"https?://", u)]


def ours(urls):
    out = []
    for u in urls:
        host = urllib.parse.urlsplit(u).hostname or ""
        if host in OUR_HOSTS and u not in out:
            out.append(u)
    return out


def classify(query, urls, trusted_engine):
    """A site: query whose whole result set is off the queried host is a decoy, not a zero."""
    mine = ours(urls)
    if mine:
        return "OK", mine
    q = query.lower()
    if q.startswith("site:"):
        target = q.split(":", 1)[1].split("/")[0]
        off_host = [u for u in urls
                    if not (urllib.parse.urlsplit(u).hostname or "").lower().endswith(target)]
        if len(off_host) == len(urls) and urls:
            return "BLOCKED:decoy-serp", mine
        return ("OK:unindexed" if trusted_engine else "BLOCKED:decoy-serp"), mine
    return ("OK:unindexed" if trusted_engine else "BLOCKED:decoy-serp"), mine


def run(selftest=False):
    print("index check run: %s" % datetime.now().astimezone().isoformat(timespec="seconds"))
    # A fresh browser session per run: a warmed Camofox jar was served a results-less
    # Google page while a new jar got the real SERP for the same query.
    CAMOFOX["user"] = "idx-" + datetime.now().strftime("%Y%m%d%H%M%S")
    trusted = {}
    for engine in ENGINES:
        if not selftest:
            time.sleep(2)  # be a polite client
        status, body, route = self_fixture(engine, CONTROL) if selftest else fetch(engine, CONTROL)
        # The control must return its OWN host; ours() would never match github.com.
        n = sum(1 for u in (parse(engine, body) if status == "OK" else [])
                if "github.com" in (urllib.parse.urlsplit(u).hostname or ""))
        trusted[engine] = n > 0
        print("calibration %-6s %-20s %-22s hits=%d %s" % (
            engine, CONTROL, status, n,
            "-> operator honoured" if n else "-> zeros UNTRUSTED (decoy/blocked)"))

    print("\n%-7s %-46s %-8s %-22s %s" % ("ENGINE", "QUERY", "ROUTE", "STATUS", "OURS/TOTAL"))
    print("-" * 100)
    for engine in ENGINES:
        for q in QUERIES:
            if not selftest:
                time.sleep(2)
            if selftest:
                status, body, route = self_fixture(engine, q)
            else:
                status, body, route = fetch(engine, q)
            urls = parse(engine, body) if status == "OK" else []
            # A jar that already met a captcha answers later site: queries with a
            # results-less "did not match any documents" page. That is a poisoned
            # session, not an empty index (measured 2026-12-31: the same query got
            # 10 of our URLs seconds later in a fresh jar), so re-ask exactly once
            # in a new jar - a genuine zero answers the same way twice.
            if not selftest and not urls and route == "browser":
                CAMOFOX["user"] = "idx-" + datetime.now().strftime("%Y%m%d%H%M%S%f")
                status, body, route = fetch(engine, q)
                urls = parse(engine, body) if status == "OK" else []
            if status == "OK":
                status, mine = classify(q, urls, trusted[engine])
            else:
                mine = []
            print("%-7s %-46s %-8s %-22s %d/%d" % (engine, q, route, status, len(mine), len(urls)))
            for u in mine[:20]:
                print("    %s" % u)
            if len(mine) > 20:
                print("    (+%d more)" % (len(mine) - 20))
            if not mine:
                print("    (no URL on our hosts in %d results)" % len(urls))
    print("\nOur hosts measured: %s" % ", ".join(sorted(OUR_HOSTS)))
    try:  # drop this run's browser session so its jar cannot warm into a variant SERP
        camofox_call("DELETE", "/sessions/%s" % CAMOFOX["user"], {"userId": CAMOFOX["user"]})
    except Exception:
        pass


def self_fixture(engine, query):
    """Canned pages so --selftest proves the parsers, the decoy rule and BLOCKED offline."""
    if engine == "bing":
        enc = base64.urlsafe_b64encode(b"https://jtnprintable.com/coastal-cottage-wall-art/").decode().rstrip("=")
        page = ('<li class="b_algo"><h2><a href="/ck/a?u=a1%s">x</a></h2></li>'
                '<li class="b_algo"><h2><a href="https://example.com/">y</a></h2></li>') % enc
        if "jtnprintable" in query:
            return "OK", page, "http"
        return "BLOCKED:captcha", "<title>Solving a puzzle</title> captcha", "http"
    enc = urllib.parse.quote("https://slapglif.github.io/jtnprintable-site/")
    page = '<div id="search"><a href="/url?q=%s&amp;sa=U">z</a></div>' % enc
    if "slapglif" in query:
        return "OK", page, "http"
    return "BLOCKED:js-required", "<title>Google Search</title> enablejs", "http"


def selftest():
    cases = [
        ("bing", "site:jtnprintable.com", 1, "https://jtnprintable.com/coastal-cottage-wall-art/"),
        ("bing", "site:slapglif.github.io", 0, None),
        ("google", "site:slapglif.github.io", 1, "https://slapglif.github.io/jtnprintable-site/"),
    ]
    try:
        for engine, q, n, want in cases:
            status, body, _ = self_fixture(engine, q)
            mine = ours(parse(engine, body)) if status == "OK" else []
            assert len(mine) == n, (engine, q, status, mine)
            if want:
                assert want in mine, (want, mine)
        assert parse("google", self_fixture("google", "x")[1]) == []

        # Browser route: a JSON href array must parse, and Bing's /ck/a wrapper decode.
        enc = base64.urlsafe_b64encode(b"https://jtnprintable.com/x").decode().rstrip("=")
        body = json.dumps(["https://www.bing.com/ck/a?u=a1" + enc])
        assert ours(parse("bing", body)) == ["https://jtnprintable.com/x"], parse("bing", body)
        body = json.dumps(["https://jtnprintable.com/a", "https://example.com/b"])
        assert ours(parse("google", body)) == ["https://jtnprintable.com/a"]
        body = json.dumps(["https://www.google.com/url?q=https://jtnprintable.com/b&sa=U"])
        assert ours(parse("google", body)) == ["https://jtnprintable.com/b"], parse("google", body)
        body = json.dumps([{"t": "JTN Printable", "c": "jtnprintable.com › maximalist-gallery-wall-art"}])
        assert ours(parse("google", body)) == ["https://jtnprintable.com/maximalist-gallery-wall-art"], parse("google", body)
        body = json.dumps([{"t": "home", "c": "https://jtnprintable.com"}])
        assert ours(parse("google", body)) == ["https://jtnprintable.com"], parse("google", body)

        # A site: SERP made entirely of other hosts is a decoy, not an index zero;
        # an empty SERP is a real zero only on a calibrated engine.
        assert classify("site:jtnprintable.com", ["https://www.microsoft.com/"], True)[0] == "BLOCKED:decoy-serp"
        assert classify("site:jtnprintable.com", [], True)[0] == "OK:unindexed"
        assert classify("site:jtnprintable.com", [], False)[0] == "BLOCKED:decoy-serp"
        assert classify("site:jtnprintable.com", ["https://jtnprintable.com/a"], True)[0] == "OK"

        # The negative control must be able to FAIL: a hit on the bogus host scores
        # above zero, while the exact-host filter drops any foreign URL.
        assert NEG_CONTROL_HOST not in OUR_HOSTS
        assert _rec("x", 1, ["https://%s/anything" % NEG_CONTROL_HOST], [], "OK", True)["count"] == 1
        assert _key("https://example.com/")[0] != NEG_CONTROL_HOST

        # measure(): the control is reported separately, rung 4 never supplies the
        # site: count, and an all-blocked ladder answers None - never a false 0.
        global LADDER, negative_control
        saved_l, saved_c = LADDER, negative_control
        try:
            negative_control = lambda: {"host": NEG_CONTROL_HOST, "per_engine": {}, "count": 0,
                                         "queried": [], "records": []}
            blocked = lambda h, u: [_rec("fx", 1, [], u, "BLOCKED:HTTP429", False)]
            titled = lambda h, u: [{"engine": "title-search", "rung": 4, "count": 1,
                                    "per_url_hits": {u[0]: True}, "status": "OK", "usable": True}]
            LADDER = ((1, blocked), (4, titled))
            m = measure("jtnprintable.com", ["https://jtnprintable.com/a"])
            assert m["indexed_pages"] is None and m["answered"] is False, m["indexed_pages"]
            assert m["title_total"] == 1 and m["title_hits"] and m["control_count"] == 0
            LADDER = ((1, lambda h, u: [_rec("fx", 1, ["https://jtnprintable.com/a"], u, "OK", True)]),)
            m = measure("jtnprintable.com", ["https://jtnprintable.com/a"])
            assert m["indexed_pages"] == 1 and m["answered"] is True, m
        finally:
            LADDER, negative_control = saved_l, saved_c
        # --via harness: an answered rung gives an int count and a source label;
        # an all-blocked ladder gives NO count key at all and a non-zero exit.
        import contextlib
        import io

        def via():
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = harness_mode("jtnprintable.com")
            return rc, json.loads(buf.getvalue())

        ok = lambda h, u: [_rec("fx", 1, ["https://jtnprintable.com/a"], u, "OK", True)]
        dead = lambda h, u: [_rec("fx", 1, [], u, "BLOCKED:HTTP429", False)]
        zero_control = {"host": NEG_CONTROL_HOST, "per_engine": {}, "count": 0,
                        "queried": [], "records": []}
        saved = LADDER, negative_control
        try:
            negative_control, LADDER = (lambda: zero_control), ((1, ok),)
            rc, out = via()
            assert rc == 0 and out["indexed_pages"] == 1 and out["rung"] == 1, (rc, out)
            assert out["source"] == "harness-web_search:rung1:fx", out["source"]
            assert out["control_count"] == 0 and isinstance(out["indexed_pages"], int), out
            # A zero from a usable engine is a measurement: still exit 0, int kept.
            LADDER = ((1, lambda h, u: [_rec("fx", 1, [], u, "OK:HTTP200 returned=0", True)]),)
            rc, out = via()
            assert rc == 0 and out["indexed_pages"] == 0, (rc, out)
            # Nothing answered: no count key, never a null and never a string.
            LADDER = ((1, dead),)
            rc, out = via()
            assert rc == 2 and "indexed_pages" not in out, (rc, out)
            assert out["not_usable"] == ["fx"] and "no rung answered" in out["error"], out
            # A positive negative control invalidates the run even if a rung answered.
            negative_control = lambda: dict(zero_control, per_engine={"fx": 1}, count=1)
            LADDER = ((1, ok),)
            rc, out = via()
            assert rc == 2 and "negative control" in out["error"], (rc, out)
        finally:
            LADDER, negative_control = saved
        # Rung 1 walks the harness keyless ring: a refusing vendor is skipped and
        # not re-probed within the run; the next one answers and both are recorded.
        global RING1, _DEAD
        saved_r1, saved_dead = RING1, dict(_DEAD)
        calls = []

        def _refuse(h, n):
            calls.append("refuse")
            return None, "BLOCKED:HTTP429"

        def _answer(h, n):
            calls.append("answer")
            return ["https://jtnprintable.com/a"], "OK:HTTP200 returned=1"

        try:
            RING1 = (("dead", _refuse), ("live", _answer))
            recs = rung1_harness("jtnprintable.com", ["https://jtnprintable.com/a"])
            assert [(r["engine"], r["count"], r["usable"]) for r in recs] == \
                [("dead", 0, False), ("live", 1, True)], recs
            rung1_harness("jtnprintable.com", [])
            assert calls == ["refuse", "answer", "answer"], calls
        finally:
            RING1, _DEAD = saved_r1, saved_dead
        print("selftest PASS")
        return 0
    except AssertionError as e:
        import traceback
        traceback.print_exc()
        print("selftest FAIL: %r" % (e,))
        return 1


# --- index measurement ladder -------------------------------------------------
# The site: probes above are answered by a decoy SERP from this host, so
# indexed_pages stayed unmeasurable. Each rung below is an INDEPENDENT access
# path; every rung returns integer counts (0 is a measurement, never null) and
# names its engine, so a ledger row can record which rung answered. Scope is
# counts only: a URL returned here is not a claim about its ranking position.
TARGET_HOST = "jtnprintable.com"
# Keyless Firecrawl REST - the backend the harness web_search tool itself falls
# back to when its configured provider cannot answer client-side (a tool call on
# 2026-12-31 carried served_by=firecrawl). No auth, and no google/bing SERP.
FIRECRAWL_SEARCH = "https://api.firecrawl.dev/v2/search"
INDEXNOW = "https://api.indexnow.org/indexnow"
INDEXNOW_KEY = "c7d68d8ddbf114ba1682f6b178866211"
HTML_ENGINES = {
    "duckduckgo": ("https://html.duckduckgo.com/html/?q={q}",
                   r'result__a[^>]+href="([^"]+)"'),
    "startpage": ("https://www.startpage.com/sp/search?query={q}",
                  r'class="[^"]*(?:result-link|w-gl__result-title)[^"]*"[^>]+href="([^"]+)"'),
}
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _req(url, data=None, timeout=60, headers=None):
    """(status, body). transport failures come back as status 'ERROR:<Exc>'."""
    hdr = {"User-Agent": UA, "Accept": "application/json, text/html",
           "Accept-Language": "en-US,en;q=0.9"}
    hdr.update(headers or {})
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        hdr["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=hdr)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, (e.read().decode("utf-8", "replace") if e.fp else "")
    except Exception as e:  # noqa: BLE001 - timeouts/DNS/TLS are unreachable, not zero
        return "ERROR:" + type(e).__name__, ""


def _key(url):
    """Host+path with the trailing slash dropped: the identity a count compares."""
    p = urllib.parse.urlsplit(url)
    return ((p.hostname or "").lower(), p.path.rstrip("/"))


def _rec(engine, rung, found, urls, status, usable):
    """One adapter's result. count is always an int; usable means 'engine answered'."""
    keys = {_key(u) for u in found}
    return {"engine": engine, "rung": int(rung), "count": int(len(keys)),
            "per_url_hits": {u: _key(u) in keys for u in urls},
            "status": status, "usable": bool(usable)}


def target_urls(path=None):
    """The canonical URL set being measured: indexnow-urls.txt, else sitemap locs."""
    path = path or os.path.join(REPO_ROOT, "indexnow-urls.txt")
    try:
        with open(path, encoding="utf-8") as f:
            return [ln.strip() for ln in f if ln.strip().startswith("http")]
    except OSError:
        return []


KEENABLE_SEARCH = "https://api.keenable.ai/v1/search/public"
# Rung 1 IS the harness web_search, and the harness resolves that to a RING of
# keyless vendors, not one vendor (agent/web_search_registry._KEYLESS_PREFERENCE
# = exa, parallel, firecrawl, keenable). Measured 2026-12-31: the tool itself
# answered served_by=keenable minutes after firecrawl's free tier 429'd with
# retry_after=68917 (19h), so a rung 1 pinned to firecrawl alone reports a block
# while the harness can still measure. exa and parallel are deliberately NOT in
# this ring: both answer 200 while DROPPING the site: operator (exa says so in
# its own payload), so an exact-host filter would turn their off-host results
# into a manufactured 0 - the one defect this ladder exists to prevent.
def _firecrawl_site(host, limit):
    status, body = _req(FIRECRAWL_SEARCH, {"query": "site:" + host, "limit": limit})
    if status != 200:
        # surface the keyless-quota wake time so a blocked run is explainable
        try:
            wait = json.loads(body).get("retry_after_seconds")
        except (ValueError, AttributeError):
            wait = None
        return None, "BLOCKED:HTTP%s%s" % (status, " retry_after=%ss" % wait if wait else "")
    try:
        web = (json.loads(body).get("data") or {}).get("web") or []
    except ValueError:
        return None, "BLOCKED:unparseable"
    return ([w.get("url") or "" for w in web
             if _key(w.get("url") or "")[0] == host.lower()],
            "OK:HTTP200 returned=%d" % len(web))


def _keenable_site(host, limit):
    # max_results is 1..50 at the vendor, so a full page of 50 is a FLOOR.
    n = max(1, min(int(limit), 50))
    status, body = _req(KEENABLE_SEARCH, {"query": "site:" + host, "max_results": n},
                        headers={"X-Keenable-Title": "hermes-agent"})
    if status != 200:
        return None, "BLOCKED:HTTP%s" % status
    try:
        rows = json.loads(body).get("results") or []
    except ValueError:
        return None, "BLOCKED:unparseable"
    return ([r.get("url") or "" for r in rows
             if _key(r.get("url") or "")[0] == host.lower()],
            "OK:HTTP200 returned=%d%s" % (len(rows),
                                          " (vendor cap 50: floor)" if len(rows) >= n else ""))


RING1 = (("firecrawl-keyless", _firecrawl_site), ("keenable", _keenable_site))
_DEAD = {}  # vendor -> refusal status this run: a walled tier is never re-probed


def rung1_harness(host, urls, limit=100):
    """Rung 1: the harness web_search ring; the first vendor that answers counts."""
    recs = []
    for name, probe in RING1:
        if name in _DEAD:
            recs.append(_rec(name, 1, [], urls, _DEAD[name], False))
            continue
        found, status = probe(host, limit)
        if found is None:
            _DEAD[name] = status
        recs.append(_rec(name, 1, found or [], urls, status, found is not None))
        if found is not None:
            break
    return recs


def rung2_indexnow(host, urls):
    """Rung 2: IndexNow key-file + submit-echo. Engine STATUS only, never a count."""
    ks, kb = _req("https://%s/%s.txt" % (host, INDEXNOW_KEY))
    target = urllib.parse.quote(urls[0], safe="") if urls else urllib.parse.quote("https://" + host + "/", safe="")
    es, _ = _req("%s?url=%s&key=%s" % (INDEXNOW, target, INDEXNOW_KEY))
    status = "STATUS keyfile=%s key_match=%s submit_echo=%s" % (ks, kb.strip() == INDEXNOW_KEY, es)
    return [_rec("indexnow", 2, [], urls, status, False)]


def rung3_html_engines(host, urls):
    """Rung 3: DuckDuckGo html + Startpage, exact-host matches only."""
    out = []
    for name, (tpl, pat) in HTML_ENGINES.items():
        status, body = _req(tpl.format(q=urllib.parse.quote("site:" + host)))
        if status != 200:
            # DuckDuckGo answers its bot wall with 202, not a 4xx.
            kind = "BLOCKED:bot-wall" if status == 202 else "ERROR:HTTP%s" % status
            out.append(_rec(name, 3, [], urls, kind, False))
            continue
        if "BLOCKED:decoy-serp" in body or re.search(
                r"anomaly|captcha|challenge-form|enablejs|JavaScript is required", body, re.I):
            out.append(_rec(name, 3, [], urls, "BLOCKED:bot-wall", False))
            continue
        links = [u if u.startswith("http") else "https:" + u
                 for u in (urllib.parse.unquote(m) for m in re.findall(pat, body))]
        if not links:
            out.append(_rec(name, 3, [], urls, "BLOCKED:no-result-markup", False))
            continue
        found = [u for u in links if _key(u)[0] == host.lower()]
        out.append(_rec(name, 3, found, urls, "OK:HTTP200 returned=%d" % len(links), True))
    return out


def _local_title(url):
    """The page's own <title> from the repo on disk - the unique string rung 4 searches."""
    path = urllib.parse.urlsplit(url).path or "/"
    fp = os.path.join(REPO_ROOT, path.lstrip("/"))
    if path.endswith("/") or not os.path.splitext(fp)[1]:
        fp = os.path.join(fp, "index.html")
    try:
        with open(fp, encoding="utf-8", errors="replace") as f:
            m = re.search(r"<title[^>]*>(.*?)</title>", f.read(), re.S | re.I)
    except OSError:
        return ""
    return html.unescape(m.group(1)).strip() if m else ""


def rung4_titles(host, urls, limit=5, max_urls=8):
    """Rung 4: search each page's unique title; hit = that exact URL came back."""
    # shortcut: 8 URLs per run to stay inside the keyless tier; raise max_urls
    # when the engine tolerates 87 title queries in one pass.
    hits, statuses = {}, []
    for u in urls[:max_urls]:
        title = _local_title(u)
        if not title:
            statuses.append("skip")
            continue
        status, body = _req(FIRECRAWL_SEARCH, {"query": title, "limit": limit})
        if status != 200:
            statuses.append("http%s" % status)
            continue
        try:
            web = (json.loads(body).get("data") or {}).get("web") or []
        except ValueError:
            statuses.append("unparseable")
            continue
        found = {_key(w.get("url") or "") for w in web}
        hits[u] = _key(u) in found
        statuses.append("ok")
    answered = "ok" in statuses
    return [{"engine": "title-search", "rung": 4, "count": int(sum(1 for v in hits.values() if v)),
             "per_url_hits": hits,
             "status": ("OK" if answered else "ERROR:no-title-query-answered")
                       + " queries=%s" % ",".join(sorted(set(statuses))),
             "usable": answered}]


# Negative control: a host that cannot exist, so every engine must return 0.
# A hit here means the adapter over-matches (substring, redirect, cached decoy)
# and every real count in the same run is untrustworthy. Probed on EVERY run.
NEG_CONTROL_HOST = "zzz-nonexistent-control-host.invalid"


def negative_control():
    """Bogus host through the counting adapters (never IndexNow: no submit for it)."""
    recs = rung1_harness(NEG_CONTROL_HOST, []) + rung3_html_engines(NEG_CONTROL_HOST, [])
    per = {r["engine"]: int(r["count"]) for r in recs}
    return {"host": NEG_CONTROL_HOST, "per_engine": per,
            "count": sum(per.values()),
            "queried": [r["engine"] for r in recs if r["usable"]],
            "records": recs}


LADDER = ((1, rung1_harness), (2, rung2_indexnow),
          (3, rung3_html_engines), (4, rung4_titles))


def measure(host=TARGET_HOST, urls=None, force_rung=None):
    """Climb the ladder; the first rung with a usable response answers.

    A rung that returns 0 for every URL is a measurement and stops the climb;
    only a rung where NO engine responded at all (transport error) lets the
    climb continue. Rung 2 is engine status by construction, so it never answers.
    """
    urls = list(urls) if urls is not None else target_urls()
    control = negative_control()  # before any count in this run is trusted
    records, answered = [], None
    for rung, fn in LADDER:
        if force_rung and rung != force_rung:
            continue
        got = fn(host, urls)
        records.extend(got)
        if answered is None:
            # Rung 4 counts URLs whose own title came back, not pages the site:
            # query returned - supplementary evidence, never the site: count.
            answered = next((r for r in got if r["usable"] and r["rung"] != 4), None)
        if answered is not None and not force_rung:
            break
    answered = answered or {}
    title = next((r for r in records if r["rung"] == 4), None)
    return {"host": host, "urls": len(urls),
            "rung": int(answered.get("rung", 0)), "engine": answered.get("engine"),
            # None, never 0, when no site: rung answered - a block is not a zero
            "indexed_pages": int(answered["count"]) if answered else None,
            "answered": bool(answered),
            # the bogus host is measured on its own and never in indexed_pages
            "control": control, "control_count": control["count"],
            "control_broken": control["count"] > 0,
            "title_hits": title["per_url_hits"] if title else {},
            "title_total": int(title["count"]) if title else 0,
            "per_engine": {r["engine"]: int(r["count"]) for r in records},
            "records": records}


# Rung 1 IS the harness web_search path, and that path is a ring of keyless
# vendors - so the ledger label names the rung AND the vendor that answered.
# A stable 'harness-web_search:rung1' prefix keeps the rung comparable week to
# week while the vendor suffix keeps a vendor switch from reading as the site's
# index growing (2 today from keenable vs 26 from firecrawl is recall, not rank).
RUNG_LABEL = {1: "harness-web_search"}


def harness_mode(host=TARGET_HOST):
    """--via harness: one JSON object, no other context needed to consume it.

    indexed_pages is an int whenever the key is present. A run where no site:
    rung answered has measured NOTHING, so it exits non-zero and carries no
    count at all - a block is not a zero (see the ladder's own rule), and a
    null or a 'BLOCKED:...' string in that column is what this card removes.
    """
    m = measure(host)
    blocked = sorted({r["engine"] for r in m["records"] if not r["usable"]})
    if m["control_broken"] or not m["answered"]:
        print(json.dumps({
            "host": m["host"], "answered": False,
            "error": ("negative control returned %d - every count in this run is untrustworthy"
                      % m["control_count"]) if m["control_broken"]
                     else "no rung answered: %s" % (", ".join(blocked) or "no engine reached"),
            "per_engine": m["per_engine"], "not_usable": blocked,
            "control_count": int(m["control_count"])}, indent=2))
        return 2
    print(json.dumps({
        "host": m["host"], "urls_measured": m["urls"],
        "rung": int(m["rung"]), "engine": m["engine"],
        "indexed_pages": int(m["indexed_pages"]),
        "source": ":".join(filter(None, [RUNG_LABEL.get(m["rung"]),
                                         "rung%d" % m["rung"], m["engine"]])),
        "per_engine": m["per_engine"],
        "per_url": m["title_hits"],  # rung 4's map; {} when the title rung did not run
        "not_usable": blocked,       # a walled engine's 0 in per_engine is not an index zero
        "control_count": int(m["control_count"])}, indent=2))
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    if "--via" in sys.argv:
        i = sys.argv.index("--via") + 1
        via = sys.argv[i] if len(sys.argv) > i else ""
        if via != "harness":
            sys.exit("unknown --via mode %r - only 'harness'" % via)
        sys.exit(harness_mode())
    if "--measure" in sys.argv:
        force = None
        if "--rung" in sys.argv:
            force = int(sys.argv[sys.argv.index("--rung") + 1])
        host = [a for a in sys.argv[1:] if not a.startswith("-")
                and not a.isdigit()]
        print(json.dumps(measure(host[0] if host else TARGET_HOST, force_rung=force),
                         indent=2))
        sys.exit(0)
    run()



