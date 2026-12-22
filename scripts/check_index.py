#!/usr/bin/env python3
"""Check whether Bing and Google return our own URLs for site:/brand queries.

Usage:  python3 scripts/check_index.py [--selftest]
Read-only: plain HTTP GETs of public result pages, stdlib only, no API keys.
A consent / captcha / JS-required page is reported as BLOCKED, never as 0.
"""
import base64
import html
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


def fetch(engine, query):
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


def b64url(s):
    s = s.replace("-", "+").replace("_", "/")
    return base64.b64decode(s + "=" * (-len(s) % 4)).decode("utf-8", "replace")


def parse(engine, body):
    """Return the result URLs on the page, one per result block (any host)."""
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


def run(selftest=False):
    print("index check run: %s" % datetime.now().astimezone().isoformat(timespec="seconds"))
    trusted = {}
    for engine in ENGINES:
        if not selftest:
            time.sleep(2)  # be a polite client
        status, body = self_fixture(engine, CONTROL) if selftest else fetch(engine, CONTROL)
        # The control must return its OWN host; ours() would never match github.com.
        n = sum(1 for u in (parse(engine, body) if status == "OK" else [])
                if "github.com" in (urllib.parse.urlsplit(u).hostname or ""))
        trusted[engine] = n > 0
        print("calibration %-6s %-20s %-22s hits=%d %s" % (
            engine, CONTROL, status, n,
            "-> operator honoured" if n else "-> zeros UNTRUSTED (decoy/blocked)"))

    print("\n%-7s %-46s %-22s %s" % ("ENGINE", "QUERY", "STATUS", "OURS/TOTAL"))
    print("-" * 100)
    for engine in ENGINES:
        for q in QUERIES:
            if not selftest:
                time.sleep(2)
            if selftest:
                status, body = self_fixture(engine, q)
            else:
                status, body = fetch(engine, q)
            urls = parse(engine, body) if status == "OK" else []
            mine = ours(urls)
            if status == "OK" and not mine:
                status = "OK:unindexed" if trusted[engine] else "BLOCKED:decoy-serp"
            print("%-7s %-46s %-22s %d/%d" % (engine, q, status, len(mine), len(urls)))
            for u in mine[:20]:
                print("    %s" % u)
            if len(mine) > 20:
                print("    (+%d more)" % (len(mine) - 20))
            if not mine:
                print("    (no URL on our hosts in %d results)" % len(urls))
    print("\nOur hosts measured: %s" % ", ".join(sorted(OUR_HOSTS)))


def self_fixture(engine, query):
    """Canned pages so --selftest proves the parser and BLOCKED path offline."""
    if engine == "bing":
        enc = base64.urlsafe_b64encode(b"https://jtnprintable.com/coastal-cottage-wall-art/").decode().rstrip("=")
        page = ('<li class="b_algo"><h2><a href="/ck/a?u=a1%s">x</a></h2></li>'
                '<li class="b_algo"><h2><a href="https://example.com/">y</a></h2></li>') % enc
        if "jtnprintable" in query:
            return "OK", page
        return "BLOCKED:captcha", "<title>Solving a puzzle</title> captcha"
    enc = urllib.parse.quote("https://slapglif.github.io/jtnprintable-site/")
    page = '<div id="search"><a href="/url?q=%s&amp;sa=U">z</a></div>' % enc
    if "slapglif" in query:
        return "OK", page
    return "BLOCKED:js-required", "<title>Google Search</title> enablejs"


def selftest():
    cases = [
        ("bing", "site:jtnprintable.com", 1, "https://jtnprintable.com/coastal-cottage-wall-art/"),
        ("bing", "site:slapglif.github.io", 0, None),
        ("google", "site:slapglif.github.io", 1, "https://slapglif.github.io/jtnprintable-site/"),
    ]
    try:
        for engine, q, n, want in cases:
            status, body = self_fixture(engine, q)
            mine = ours(parse(engine, body)) if status == "OK" else []
            assert len(mine) == n, (engine, q, status, mine)
            if want:
                assert want in mine, (want, mine)
        assert parse("google", self_fixture("google", "x")[1]) == []
        print("selftest PASS")
        return 0
    except AssertionError as e:
        print("selftest FAIL: %r" % (e,))
        return 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    run()
