#!/usr/bin/env python3
"""Check that every source URL in venues.json is still live.

Deliberately NOT part of CI. External restaurant sites are flaky, rate-limited
and behind bot walls; a permanently red CI that everyone learns to ignore is
worse than no CI. Run this by hand before publishing and paste the result.

The interesting failure is not a 404. It is a menu PDF that now redirects to the
site's homepage -- the classic signature of a happy hour that was quietly pulled.

    python3 scripts/check_links.py
"""

import json
import os
import sys
import urllib.error
import urllib.request
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENUES_PATH = os.path.join(ROOT, "data", "venues.json")

USER_AGENT = "Mozilla/5.0 (compatible; austin-happy-hours-linkcheck/1.0)"
TIMEOUT = 20


def probe(url):
    """Return (status, final_url, error)."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.status, response.geturl(), None
    except urllib.error.HTTPError as exc:
        return exc.code, url, None
    except Exception as exc:  # network, TLS, DNS, timeouts
        return None, url, str(exc)


def looks_like_homepage_redirect(original, final):
    """A deep link that lands on the bare domain means the page is gone."""
    start, end = urlparse(original), urlparse(final)
    original_deep = len(start.path.rstrip("/").split("/")) > 1 and start.path.rstrip("/") != ""
    return original_deep and end.path.rstrip("/") in ("", "/") and start.netloc == end.netloc


def main():
    with open(VENUES_PATH, encoding="utf-8") as handle:
        payload = json.load(handle)

    problems = 0
    checked = 0
    for venue in payload.get("venues", []):
        for source in venue.get("sources", []):
            url = source.get("url")
            if not url:
                continue
            checked += 1
            status, final, error = probe(url)
            label = "%s [%s]" % (venue["name"], source.get("claim", "?"))

            if error:
                problems += 1
                print("ERROR  %-42s %s\n         %s" % (label, url, error))
            elif status and status >= 400:
                problems += 1
                print("HTTP%-3s %-42s %s" % (status, label, url))
            elif looks_like_homepage_redirect(url, final):
                problems += 1
                print("PULLED %-42s %s\n         redirects to %s" % (label, url, final))
            else:
                print("ok     %-42s %s" % (label, url))

    print("\n%d URLs checked, %d problem(s)" % (checked, problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
