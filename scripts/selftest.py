#!/usr/bin/env python3
"""Prove the validator actually bites, before any research data exists.

Every check in validate.py is asserted against a deliberately broken fixture. If
this passes and the real data later fails, the failure is a data problem, not a
tooling problem -- which is the whole point of running it first.

    python3 scripts/selftest.py
"""

import copy
import json
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import rules      # noqa: E402
import validate   # noqa: E402
import generate_guide  # noqa: E402
import merge_research  # noqa: E402
import build_page  # noqa: E402

TODAY = "2026-08-15"

VALID_VENUE = {
    "id": "example-bar",
    "name": "Example Bar",
    "neighborhood": "south-lamar",
    "category": "chef-driven",
    "address": {"street": "1 S Lamar Blvd", "city": "Austin", "state": "TX", "zip": "78704"},
    "cuisine": ["sushi"],
    "price_tier": "$$$",
    "hh_schedule": [
        {"day": "fri", "start": "16:00", "end": "19:00", "scope": "bar", "notes": ""},
        {"day": "sat", "start": "16:00", "end": "19:00", "scope": "bar", "notes": ""},
    ],
    "hh_deal_summary": "Half-price nigiri and $9 cocktails at the counter.",
    "discounts": [{"category": "cocktails", "detail": "house list", "example_price": "$9"}],
    "hh_area": "bar_only",
    "bar_seating": {"seats_estimate": 14, "walk_in_friendly": True, "counter_dining": True},
    "dress_code": "smart_casual",
    "scene": {
        "vibe_tags": ["design-forward"],
        "crowd_profile": "Low-lit counter room, elbow to elbow.",
        "noise_level": "lively",
        "peak_times": ["fri 18:00-20:00"],
    },
    "solo_friendly": {"rating": 5, "notes": "Counter dining is the default."},
    "reservations": {"needed": "recommended", "hh_bar_walkin_ok": True,
                     "platform": "resy", "url": "https://resy.com/example"},
    "website": "https://examplebar.com",
    "sources": [{
        "url": "https://examplebar.com/happy-hour",
        "tier": "A", "type": "official_site", "claim": "hours",
        "quote": "Happy Hour: Fri & Sat 4-7pm at the bar",
        "accessed": TODAY,
    }],
    "last_verified": TODAY,
    "confidence": "verified",
    "verification_notes": "",
    "anchor_similarity": 5,
}

FAILURES = 0
CHECKS = 0


def run_validator(venues, rejected=None):
    """Validate an in-memory fixture and return the list of error strings."""
    payload = {"schema_version": rules.SCHEMA_VERSION, "anchor_venue": "Example Bar",
               "venues": venues}
    rejected_payload = {"rejected": rejected or []}
    with tempfile.TemporaryDirectory() as tmp:
        venues_path = os.path.join(tmp, "venues.json")
        rejected_path = os.path.join(tmp, "rejected.json")
        with open(venues_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle)
        with open(rejected_path, "w", encoding="utf-8") as handle:
            json.dump(rejected_payload, handle)
        report = validate.main(venues_path, rejected_path, quiet=True)
    return report.errors


def expect_ok(label, venue):
    global FAILURES, CHECKS
    CHECKS += 1
    errors = run_validator([venue])
    if errors:
        FAILURES += 1
        print("FAIL  %s -- expected no errors, got:\n        %s" % (label, "\n        ".join(errors)))
    else:
        print("ok    %s" % label)


def expect_error(label, venue, fragment):
    """The validator must reject `venue`, with a message mentioning `fragment`."""
    global FAILURES, CHECKS
    CHECKS += 1
    errors = run_validator([venue])
    if not errors:
        FAILURES += 1
        print("FAIL  %s -- expected an error, got none" % label)
    elif not any(fragment.lower() in error.lower() for error in errors):
        FAILURES += 1
        print("FAIL  %s -- expected an error mentioning %r, got:\n        %s"
              % (label, fragment, "\n        ".join(errors)))
    else:
        print("ok    %s" % label)


def expect(label, condition):
    global FAILURES, CHECKS
    CHECKS += 1
    if condition:
        print("ok    %s" % label)
    else:
        FAILURES += 1
        print("FAIL  %s" % label)


def mutate(**changes):
    venue = copy.deepcopy(VALID_VENUE)
    venue.update(changes)
    return venue


def run_merge(generations):
    """Run the merge over a synthetic set of generation directories.

    `generations` maps a directory name ("raw", "raw2") to a mapping of raw
    filename to payload. Returns (venues, rejected) as the merge would have
    written them. Nothing in the real repo is touched.
    """
    with tempfile.TemporaryDirectory() as tmp:
        research = os.path.join(tmp, "research")
        for generation, files in generations.items():
            directory = os.path.join(research, generation)
            os.makedirs(directory)
            for filename, payload in files.items():
                with open(os.path.join(directory, filename), "w", encoding="utf-8") as handle:
                    json.dump(payload, handle)

        data = os.path.join(tmp, "data")
        os.makedirs(data)
        venues_path = os.path.join(data, "venues.json")
        rejected_path = os.path.join(data, "rejected.json")
        with open(venues_path, "w", encoding="utf-8") as handle:
            json.dump({"schema_version": rules.SCHEMA_VERSION, "venues": []}, handle)
        with open(rejected_path, "w", encoding="utf-8") as handle:
            json.dump({"rejected": []}, handle)

        saved = (merge_research.RESEARCH_DIR, merge_research.VENUES_PATH,
                 merge_research.REJECTED_PATH)
        merge_research.RESEARCH_DIR = research
        merge_research.VENUES_PATH = venues_path
        merge_research.REJECTED_PATH = rejected_path
        try:
            stdout = sys.stdout
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
            try:
                merge_research.main()
            finally:
                sys.stdout.close()
                sys.stdout = stdout
            with open(venues_path, encoding="utf-8") as handle:
                venues = json.load(handle)["venues"]
            with open(rejected_path, encoding="utf-8") as handle:
                rejected = json.load(handle)["rejected"]
        finally:
            (merge_research.RESEARCH_DIR, merge_research.VENUES_PATH,
             merge_research.REJECTED_PATH) = saved
    return venues, rejected


def drop(name, reason="no_weekend_hh", note="Tested against the live page; no weekend window."):
    return {"name": name, "neighborhood": "south-lamar",
            "rejection_reason": reason, "note": note}


def main():
    print("-- rules --")
    expect("4-7pm counts as evening",
           rules.is_evening({"start": "16:00", "end": "19:00"}))
    expect("3-6pm does NOT count as evening",
           not rules.is_evening({"start": "15:00", "end": "18:00"}))
    expect("10pm-1am counts as evening (crosses midnight)",
           rules.is_evening({"start": "22:00", "end": "01:00"}))
    expect("10pm-1am is late night",
           rules.is_late_night({"start": "22:00", "end": "01:00"}))
    expect("4-7pm is not late night",
           not rules.is_late_night({"start": "16:00", "end": "19:00"}))
    expect("Thursday 4-7pm is not a weekend window",
           not rules.is_weekend_evening({"day": "thu", "start": "16:00", "end": "19:00"}))
    expect("Friday counts as the weekend",
           rules.is_weekend_evening({"day": "fri", "start": "16:00", "end": "19:00"}))
    expect("slugify handles ampersands and apostrophes",
           rules.slugify("Otoko & Olamaie's") == "otoko-and-olamaies")
    expect("format_window is human readable",
           rules.format_window({"start": "16:00", "end": "19:30"}) == "4pm-7:30pm")
    expect("compress_days collapses a run",
           generate_guide.compress_days(["fri", "sat", "sun"]) == "Fri-Sun")
    expect("compress_days keeps a gap apart",
           generate_guide.compress_days(["fri", "sun"]) == "Fri, Sun")

    print("\n-- validator accepts good data --")
    expect_ok("a fully valid venue", VALID_VENUE)
    expect_ok("a late-night-only weekend happy hour", mutate(hh_schedule=[
        {"day": "sat", "start": "22:00", "end": "01:00", "scope": "bar", "notes": "late night"},
    ]))
    expect_ok("a search-index-sourced venue marked 'likely'", mutate(
        sources=[dict(VALID_VENUE["sources"][0], tier="S")],
        confidence="likely",
        verification_notes="Hours read from a search-index snippet of the venue's own "
                           "page; the page could not be opened directly to confirm.",
    ))

    print("\n-- validator rejects bad data --")
    expect_error(
        "weekday-only happy hour",
        mutate(hh_schedule=[
            {"day": "tue", "start": "16:00", "end": "19:00", "scope": "bar", "notes": ""},
            {"day": "thu", "start": "16:00", "end": "19:00", "scope": "bar", "notes": ""},
        ]),
        "no qualifying window")
    expect_error(
        "weekend happy hour that ends at 6pm",
        mutate(hh_schedule=[
            {"day": "sat", "start": "15:00", "end": "18:00", "scope": "bar", "notes": ""},
        ]),
        "no qualifying window")
    expect_error(
        "hours sourced from an editorial listicle",
        mutate(sources=[dict(VALID_VENUE["sources"][0], tier="C",
                             url="https://austin.eater.com/best-happy-hours")]),
        "may never establish hours")
    expect_error(
        "no first-party hours source at all",
        mutate(sources=[dict(VALID_VENUE["sources"][0], claim="scene")]),
        "no first-party source")
    expect_error(
        "tier A quote with no time in it",
        mutate(sources=[dict(VALID_VENUE["sources"][0], quote="We have a happy hour on Fridays")]),
        "names no time")
    expect_error(
        "tier A quote with no day in it",
        mutate(sources=[dict(VALID_VENUE["sources"][0], quote="4-7pm at the bar")]),
        "names no day")
    expect_error(
        "empty quote on the hours source",
        mutate(sources=[dict(VALID_VENUE["sources"][0], quote="")]),
        "empty quote")
    expect_error(
        "third-party host mislabelled as tier A",
        mutate(sources=[dict(VALID_VENUE["sources"][0],
                             url="https://austin.eater.com/happy-hour")]),
        "claims tier A")
    expect_error(
        "'likely' with no explanation",
        mutate(confidence="likely", verification_notes=""),
        "verification_notes is empty")
    expect_error(
        "search-index snippet claiming to be 'verified'",
        mutate(sources=[dict(VALID_VENUE["sources"][0], tier="S")]),
        "downgrade to 'likely'")
    expect_error(
        "a listing site used to establish hours",
        mutate(sources=[dict(VALID_VENUE["sources"][0], tier="B")]),
        "may never establish hours")
    expect_error(
        "id that does not match the name",
        mutate(id="some-other-slug"),
        "slug(name)")
    expect_error(
        "last_verified in the future",
        mutate(last_verified="2030-01-01"),
        "in the future")
    expect_error(
        "a cheap venue",
        mutate(price_tier="$"),
        "price_tier")
    expect_error(
        "a venue outside Austin",
        mutate(address=dict(VALID_VENUE["address"], city="Round Rock")),
        "address.city")
    expect_error(
        "a 25:00 start time",
        mutate(hh_schedule=[
            {"day": "sat", "start": "25:00", "end": "19:00", "scope": "bar", "notes": ""},
        ]),
        "24-hour HH:MM")

    print("\n-- merge generation precedence --")
    # The rule a re-run depends on: a venue killed by an agent that opened the
    # live page must not be resurrected by the older record it was testing.
    venues, rejected = run_merge({
        "raw": {"a1.json": {"venues": [copy.deepcopy(VALID_VENUE)]}},
        "raw2": {"v1.json": {"rejected": [drop("Example Bar", "hh_discontinued",
                                               "Live page no longer lists a happy hour.")]}},
    })
    expect("a newer generation's rejection unpublishes an older venue",
           not venues and [e["name"] for e in rejected] == ["Example Bar"])
    expect("and it keeps the newer reason, not the older silence",
           rejected and rejected[0]["rejection_reason"] == "hh_discontinued")

    older = mutate(sources=[dict(VALID_VENUE["sources"][0], tier="S")],
                   confidence="likely", verification_notes="Snippet only.")
    venues, _ = run_merge({
        "raw": {"a1.json": {"venues": [older]}},
        "raw2": {"v1.json": {"venues": [copy.deepcopy(VALID_VENUE)]}},
    })
    expect("a newer generation's record replaces the older one wholesale",
           len(venues) == 1 and venues[0]["confidence"] == "verified"
           and venues[0]["found_by"] == "v1")

    venues, rejected = run_merge({
        "raw": {"a1.json": {"rejected": [drop("Old Kill", "permanently_closed", "Closed in 2024.")]}},
        "raw2": {"v1.json": {"venues": [copy.deepcopy(VALID_VENUE)]}},
    })
    expect("an older rejection survives when nothing newer reopens it",
           [e["name"] for e in rejected] == ["Old Kill"] and len(venues) == 1)

    venues, rejected = run_merge({
        "raw2": {
            "g1.json": {"rejected": [drop("Example Bar", "unverifiable_source",
                                          "Could not reach the site.")]},
            "v1.json": {"venues": [copy.deepcopy(VALID_VENUE)]},
        },
    })
    expect("within one generation, publishing still beats 'could not reach it'",
           len(venues) == 1 and not rejected)

    # Retraction is for rows that were never findings -- the first run filed a
    # coordination placeholder as an out_of_scope_area rejection.
    venues, rejected = run_merge({
        "raw": {"a1.json": {"rejected": [drop("Placeholder Row", "out_of_scope_area",
                                              "Assigned to another agent.")]}},
        "raw2": {"c0.json": {"retracted": ["Placeholder Row"]}},
    })
    expect("a newer generation can retract a row entirely", not rejected and not venues)

    venues, rejected = run_merge({
        "raw2": {"c0.json": {"retracted": ["Example Bar"],
                             "venues": [copy.deepcopy(VALID_VENUE)]}},
    })
    expect("retraction never publishes, and loses to a venue in its own generation",
           len(venues) == 1 and not rejected)

    print("\n-- the page's claim about its own evidence --")
    # The web page shipped "None of this is confirmed yet" over eight confirmed
    # venues. These pin the banner to the data so it cannot happen again.
    def page(venues, rejected=None):
        payload = {"schema_version": rules.SCHEMA_VERSION, "anchor_venue": "Example Bar",
                   "venues": venues}
        return build_page.build_html(payload, rejected if rejected is not None else [])

    tier_a = copy.deepcopy(VALID_VENUE)
    tier_s = mutate(
        id="second-bar", name="Second Bar",
        sources=[dict(VALID_VENUE["sources"][0], tier="S",
                      url="https://secondbar.com/happy-hour")],
        website="https://secondbar.com",
        confidence="likely", verification_notes="Search-index snippet only.")
    likely_a = mutate(
        id="third-bar", name="Third Bar", website="https://thirdbar.com",
        sources=[dict(VALID_VENUE["sources"][0], tier="A",
                      url="https://thirdbar.com/happy-hour")],
        confidence="likely", verification_notes="Opened, but the start time conflicts.")

    expect("all-verified data says so",
           'class="state all"' in page([tier_a]))
    expect("mixed data reports the split, not a blanket claim",
           'class="state mixed"' in page([tier_a, tier_s]))
    expect("nothing-verified data falls back to the caveat",
           'class="state none"' in page([tier_s]))
    expect("a tier-S-only run may say no page could be opened",
           "No restaurant website could be opened" in page([tier_s]))
    expect("but a run holding tier A evidence may NOT say that",
           "No restaurant website could be opened" not in page([likely_a]))
    def text(html):
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html))

    expect("counts agree with the verb when exactly one venue is confirmed",
           "1 of these 2 is confirmed" in text(page([tier_a, tier_s])))
    second_verified = mutate(
        id="fourth-bar", name="Fourth Bar", website="https://fourthbar.com",
        sources=[dict(VALID_VENUE["sources"][0], url="https://fourthbar.com/happy-hour")])
    expect("and when more than one is",
           "2 of these 3 are confirmed" in text(page([tier_a, second_verified, tier_s])))
    expect("an empty rejected list does not crash the build",
           "What got dropped" not in page([tier_a], rejected=[]))
    expect("every published venue is badged with its confidence",
           page([tier_a, tier_s]).count("badge conf") == 1
           and page([tier_a, tier_s]).count("badge call") == 1)

    print("\n-- duplicate detection --")
    CHECKS_BEFORE = CHECKS
    errors = run_validator([copy.deepcopy(VALID_VENUE), copy.deepcopy(VALID_VENUE)])
    expect("duplicate ids are caught", any("duplicate id" in e for e in errors))
    assert CHECKS > CHECKS_BEFORE

    print("\n%d checks, %d failure(s)" % (CHECKS, FAILURES))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
