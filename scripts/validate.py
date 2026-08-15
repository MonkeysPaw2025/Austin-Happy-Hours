#!/usr/bin/env python3
"""Validate data/venues.json and data/rejected.json.

Standard library only, no pip install. Exits 1 if any venue breaks a rule, and
names the offending venue and field so the failure is actionable.

The checks that matter most are #4 (a venue must actually have a weekend evening
happy hour, which is the entire premise of this guide) and #5-#6 (the hours must
be backed by a first-party source carrying a verbatim quote, which is what stops
plausible-but-invented hours from shipping).

    python3 scripts/validate.py
"""

import datetime
import json
import os
import re
import sys
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import rules  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENUES_PATH = os.path.join(ROOT, "data", "venues.json")
REJECTED_PATH = os.path.join(ROOT, "data", "rejected.json")

# A quote that establishes hours has to look like it names a day and a time.
# This is what catches a placeholder or a fabricated snippet.
DAY_TOKEN_RE = re.compile(
    r"\b(mon|tues?|wed|thur?s?|fri|sat|sun|daily|everyday|every(\s+single)?\s*day|"
    r"weekend|weekday|all\s?week|7\s?days|seven\s?days)",
    re.IGNORECASE,
)
TIME_TOKEN_RE = re.compile(
    r"(\d{1,2}\s*[:.]\s*\d{2}|\d{1,2}\s*(a\.?m\.?|p\.?m\.?)|"
    r"\b\d{1,2}\s*[-–—]\s*\d{1,2}\b|"
    r"\bclose\b|\bclosing\b|\bmidnight\b)",
    re.IGNORECASE,
)

REQUIRED_TOP_LEVEL = [
    "id", "name", "neighborhood", "category", "address", "cuisine", "price_tier",
    "hh_schedule", "hh_deal_summary", "discounts", "hh_area", "bar_seating",
    "dress_code", "scene", "solo_friendly", "reservations", "website", "sources",
    "last_verified", "confidence", "verification_notes", "anchor_similarity",
]


class Report:
    def __init__(self):
        self.errors = []
        self.warnings = []

    def error(self, where, message):
        self.errors.append("%s: %s" % (where, message))

    def warn(self, where, message):
        self.warnings.append("%s: %s" % (where, message))


def parse_date(value):
    try:
        return datetime.date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def bare_host(url):
    host = (urlparse(url or "").netloc or "").lower()
    return host[4:] if host.startswith("www.") else host


def check_enum(report, where, field, value, allowed):
    if value not in allowed:
        report.error(where, "%s is %r, expected one of %s" % (field, value, sorted(allowed)))


def check_schedule(report, where, venue):
    schedule = venue.get("hh_schedule")
    if not isinstance(schedule, list) or not schedule:
        report.error(where, "hh_schedule must be a non-empty list")
        return

    for index, window in enumerate(schedule):
        window_where = "%s hh_schedule[%d]" % (where, index)
        if not isinstance(window, dict):
            report.error(window_where, "must be an object")
            continue

        if window.get("day") not in rules.DAYS:
            report.error(window_where, "day is %r, expected one of %s"
                         % (window.get("day"), rules.DAYS))
            continue

        check_enum(report, window_where, "scope", window.get("scope"), rules.WINDOW_SCOPES)

        try:
            start = rules.to_minutes(window.get("start"))
            end = rules.to_minutes(window.get("end"))
        except ValueError as exc:
            report.error(window_where, str(exc))
            continue

        if start == end:
            report.error(window_where, "start and end are both %s" % window.get("start"))

    # Check 4 -- the premise of the whole guide.
    try:
        if not rules.qualifies(venue):
            report.error(
                where,
                "no qualifying window: needs at least one Fri/Sat/Sun window still "
                "running after %s (or crossing midnight). This venue does not belong "
                "in the guide." % rules.format_time("18:00"),
            )
    except (ValueError, KeyError):
        pass  # already reported above


def check_sources(report, where, venue):
    sources = venue.get("sources")
    if not isinstance(sources, list) or not sources:
        report.error(where, "sources must be a non-empty list")
        return

    hours_sources = []
    for index, source in enumerate(sources):
        source_where = "%s sources[%d]" % (where, index)
        if not isinstance(source, dict):
            report.error(source_where, "must be an object")
            continue

        check_enum(report, source_where, "tier", source.get("tier"), rules.SOURCE_TIERS)
        check_enum(report, source_where, "claim", source.get("claim"), rules.SOURCE_CLAIMS)

        url = source.get("url")
        parsed = urlparse(url or "")
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            report.error(source_where, "url is not an absolute http(s) URL: %r" % (url,))

        if not parse_date(source.get("accessed")):
            report.error(source_where, "accessed is not an ISO date: %r" % (source.get("accessed"),))

        if source.get("claim") == "hours" and source.get("tier") not in rules.HOURS_TIERS:
            report.error(
                source_where,
                "tier %s may never establish hours -- listings, editorial and community "
                "sources go stale and are corroboration at best" % source.get("tier"),
            )

        if source.get("tier") in rules.HOURS_TIERS and source.get("claim") == "hours":
            hours_sources.append((source_where, source))

    # Check 5 -- hours provenance.
    if not hours_sources:
        report.error(
            where,
            "no first-party source with claim=hours. Hours must come from the venue's own "
            "site, menu, Instagram or ordering page -- recalled hours count as absent.",
        )
        return

    # Check 5b -- only a source we opened ourselves can make a venue "verified".
    # A search-index snippet is genuinely the venue's own words, but it is a
    # snippet of unknown age, so it caps the venue at "likely".
    if venue.get("confidence") == "verified":
        if not any(s.get("tier") in rules.VERIFIED_TIERS for _, s in hours_sources):
            report.error(
                where,
                "confidence is 'verified' but the only hours evidence is tier S "
                "(search-index snippet, never opened directly). Downgrade to 'likely'.",
            )

    website_host = bare_host(venue.get("website"))
    for source_where, source in hours_sources:
        quote = (source.get("quote") or "").strip()
        # Check 6 -- quote sanity.
        if not quote:
            report.error(source_where, "tier A hours source has an empty quote")
            continue
        if not DAY_TOKEN_RE.search(quote):
            report.error(source_where, "quote names no day: %r" % quote)
        if not TIME_TOKEN_RE.search(quote):
            report.error(source_where, "quote names no time: %r" % quote)

        # Check 9 -- host match. Catches an editorial listicle mislabelled tier A.
        source_host = bare_host(source.get("url"))
        first_party = (
            source_host == website_host
            or (website_host and source_host.endswith("." + website_host))
            or source_host in rules.FIRST_PARTY_HOSTS
            or ("www." + source_host) in rules.FIRST_PARTY_HOSTS
        )
        if not first_party:
            report.error(
                source_where,
                "claims tier A but host %r is neither the venue's own host %r nor a "
                "known first-party host" % (source_host, website_host),
            )


def check_freshness(report, where, venue, today):
    verified = parse_date(venue.get("last_verified"))
    if not verified:
        report.error(where, "last_verified is not an ISO date: %r" % (venue.get("last_verified"),))
        return
    if verified > today:
        report.error(where, "last_verified %s is in the future" % verified)
        return

    age = (today - verified).days
    if age > rules.STALE_FAIL_DAYS:
        report.error(where, "last_verified %s is %d days old; re-verify or reject" % (verified, age))
    elif age > rules.STALE_WARN_DAYS:
        report.warn(where, "last_verified %s is %d days old" % (verified, age))


def check_venue(report, venue, index, seen_ids, today):
    name = venue.get("name") or "<unnamed>"
    where = "venue[%d] %s" % (index, name)

    missing = [field for field in REQUIRED_TOP_LEVEL if field not in venue]
    if missing:
        report.error(where, "missing required fields: %s" % ", ".join(missing))

    venue_id = venue.get("id")
    expected_id = rules.slugify(name)
    if venue_id != expected_id:
        report.error(where, "id is %r but slug(name) is %r" % (venue_id, expected_id))
    if venue_id in seen_ids:
        report.error(where, "duplicate id %r" % (venue_id,))
    seen_ids.add(venue_id)

    check_enum(report, where, "neighborhood", venue.get("neighborhood"), rules.NEIGHBORHOODS)
    check_enum(report, where, "category", venue.get("category"), rules.VENUE_CATEGORIES)
    check_enum(report, where, "price_tier", venue.get("price_tier"), rules.PRICE_TIERS)
    check_enum(report, where, "hh_area", venue.get("hh_area"), rules.HH_AREAS)
    check_enum(report, where, "dress_code", venue.get("dress_code"), rules.DRESS_CODES)
    check_enum(report, where, "confidence", venue.get("confidence"), rules.CONFIDENCE_LEVELS)

    address = venue.get("address") or {}
    if address.get("city") != "Austin":
        report.error(where, "address.city is %r, expected 'Austin'" % (address.get("city"),))
    if not address.get("street"):
        report.error(where, "address.street is empty")

    scene = venue.get("scene") or {}
    check_enum(report, where, "scene.noise_level", scene.get("noise_level"), rules.NOISE_LEVELS)
    if not (scene.get("crowd_profile") or "").strip():
        report.error(where, "scene.crowd_profile is empty")

    solo = venue.get("solo_friendly") or {}
    rating = solo.get("rating")
    if not isinstance(rating, int) or not 1 <= rating <= 5:
        report.error(where, "solo_friendly.rating is %r, expected int 1-5" % (rating,))

    reservations = venue.get("reservations") or {}
    check_enum(report, where, "reservations.needed",
               reservations.get("needed"), rules.RESERVATION_NEEDS)

    similarity = venue.get("anchor_similarity")
    if not isinstance(similarity, int) or not 0 <= similarity <= 5:
        report.error(where, "anchor_similarity is %r, expected int 0-5" % (similarity,))

    seats = (venue.get("bar_seating") or {}).get("seats_estimate")
    if seats is not None and (not isinstance(seats, int) or not 1 <= seats <= 60):
        report.warn(where, "bar_seating.seats_estimate is %r, which looks implausible" % (seats,))

    # Check 8 -- a "likely" venue has to say what is unresolved about it.
    if venue.get("confidence") == "likely" and not (venue.get("verification_notes") or "").strip():
        report.error(where, "confidence is 'likely' but verification_notes is empty; say "
                            "exactly what could not be confirmed")

    if not (venue.get("hh_deal_summary") or "").strip():
        report.error(where, "hh_deal_summary is empty")

    check_schedule(report, where, venue)
    check_sources(report, where, venue)
    check_freshness(report, where, venue, today)


def check_rejected(report, path):
    if not os.path.exists(path):
        report.warn("rejected.json", "file is missing; drops should be auditable")
        return
    with open(path, encoding="utf-8") as handle:
        payload = json.load(handle)

    for index, entry in enumerate(payload.get("rejected", [])):
        where = "rejected[%d] %s" % (index, entry.get("name", "<unnamed>"))
        check_enum(report, where, "rejection_reason",
                   entry.get("rejection_reason"), rules.REJECTION_REASONS)
        if not (entry.get("note") or "").strip():
            report.error(where, "note is empty; a drop without a reason is not auditable")


def main(venues_path=VENUES_PATH, rejected_path=REJECTED_PATH, quiet=False):
    report = Report()
    today = datetime.date.today()

    with open(venues_path, encoding="utf-8") as handle:
        payload = json.load(handle)

    if payload.get("schema_version") != rules.SCHEMA_VERSION:
        report.error("venues.json", "schema_version is %r, expected %d"
                     % (payload.get("schema_version"), rules.SCHEMA_VERSION))

    venues = payload.get("venues")
    if not isinstance(venues, list):
        report.error("venues.json", "venues must be a list")
        venues = []

    seen_ids = set()
    for index, venue in enumerate(venues):
        check_venue(report, venue, index, seen_ids, today)

    check_rejected(report, rejected_path)

    # Coverage: a district that is silently absent means a research agent failed,
    # which is a different problem from a district genuinely having nothing.
    covered = {v.get("neighborhood") for v in venues}
    if os.path.exists(rejected_path):
        with open(rejected_path, encoding="utf-8") as handle:
            covered |= {e.get("neighborhood") for e in json.load(handle).get("rejected", [])}
    for slug, label in rules.NEIGHBORHOODS.items():
        if slug not in covered:
            report.warn("coverage", "%s appears in neither venues.json nor rejected.json" % label)

    if not quiet:
        for warning in report.warnings:
            print("WARN  %s" % warning)
        for error in report.errors:
            print("FAIL  %s" % error)
        print("\n%d venues, %d error(s), %d warning(s)"
              % (len(venues), len(report.errors), len(report.warnings)))
    return report


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    result = main(*(args or [VENUES_PATH, REJECTED_PATH]))
    sys.exit(1 if result.errors else 0)
