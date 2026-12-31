#!/usr/bin/env python3
"""Check whether Bing and Google return our own URLs for site:/brand queries.

Usage:  python3 scripts/check_index.py [--selftest]

Measured through a real browser session: plain HTTP gets Google's JS shell and
Bing's decoy pages, so http responses are only trusted when they carry result
markup, and BLOCKED http responses are retried through Camofox (:9377) before
any number is reported. A consent / captcha / JS-required page is reported as
BLOCKED, never as 0.
"""
import base64
import html
import json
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
        print("selftest PASS")
        return 0
    except AssertionError as e:
        print("selftest FAIL: %r" % (e,))
        return 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    run()
