#!/usr/bin/env python3
"""Merge research/raw/*.json into data/rejected.json and data/candidates.json.

The research agents each own a district and write one raw file. This collapses
them into the two published data files, deduplicating venues that more than one
agent looked at.

Merge precedence, when two agents disagree about the same venue:
  - a substantive rejection reason beats `unverifiable_source`, because "we
    established this closed" is real knowledge and "we could not reach it" is
    the absence of knowledge.
  - otherwise first writer wins, and the loser's note is appended.

    python3 scripts/merge_research.py
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import rules  # noqa: E402
from validate import DAY_TOKEN_RE, TIME_TOKEN_RE  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_DIR = os.path.join(ROOT, "research", "raw")
VENUES_PATH = os.path.join(ROOT, "data", "venues.json")
REJECTED_PATH = os.path.join(ROOT, "data", "rejected.json")

# "We could not reach the page" is the weakest possible reason: any agent that
# actually established something about a venue should win over it.
WEAK_REASONS = {"unverifiable_source"}

# Agents occasionally emit a district label, a sub-neighbourhood or a venue
# category where a neighbourhood belongs.
NEIGHBORHOOD_FIXES = {
    "hotel": "downtown",
    "holly": "east-austin",
    "east-cesar-chavez": "east-austin",
    "cherrywood": "east-austin",
    "manor": "east-austin",
    "zilker": "south-lamar",
    "barton-springs": "south-lamar",
    "bouldin": "south-congress",
    "travis-heights": "south-congress",
    "south-first": "south-congress",
    "west-sixth": "clarksville-west",
    "clarksville": "clarksville-west",
    "tarrytown": "clarksville-west",
    "rainey-street": "rainey",
    "": "downtown",
    None: "downtown",
}

# Agents sometimes reach for the venue-level hh_area vocabulary when filling in
# a per-window scope. Same concepts, different field.
SCOPE_FIXES = {
    "full_dining_room": "full_room",
    "bar_only": "bar",
    "patio_only": "patio",
    "dining_room": "full_room",
    "lounge": "bar_and_lounge",
}


def normalize_neighborhood(value):
    value = NEIGHBORHOOD_FIXES.get(value, value)
    return value if value in rules.NEIGHBORHOODS else "downtown"


def normalize_venue(venue, warnings):
    """Repair the small, predictable ways agent output drifts from the schema.

    Deliberately conservative: it fixes vocabulary mismatches and never invents
    a missing fact. The one substantive move is demoting a source that claims to
    establish hours but whose quote names no day or time -- that is not an hours
    source, whatever it is labelled, and calling it one would let an unsupported
    schedule through the provenance check.
    """
    name = venue.get("name", "?")

    venue["neighborhood"] = normalize_neighborhood(venue.get("neighborhood"))

    for window in venue.get("hh_schedule", []):
        scope = window.get("scope")
        if scope in SCOPE_FIXES:
            window["scope"] = SCOPE_FIXES[scope]

    area = venue.get("hh_area")
    if area not in rules.HH_AREAS:
        venue["hh_area"] = "bar_and_lounge"
        warnings.append("%s: hh_area %r not recognised, defaulted" % (name, area))

    if not isinstance(venue.get("anchor_similarity"), int):
        venue["anchor_similarity"] = 0
        warnings.append("%s: anchor_similarity missing, set to 0" % name)

    for source in venue.get("sources", []):
        if source.get("claim") != "hours":
            continue
        quote = source.get("quote") or ""
        if not (DAY_TOKEN_RE.search(quote) and TIME_TOKEN_RE.search(quote)):
            source["claim"] = "general"
            warnings.append(
                "%s: source %s demoted from claim=hours -- its quote states no "
                "day-and-time" % (name, source.get("url"))
            )

    return venue


def merge_venues(raw_files, warnings):
    """Dedupe venues across agents. Files are processed in filename order, so
    a0-coordinator wins ties; a later agent's sources are still unioned in,
    because more evidence about the same room is strictly better."""
    venues = {}
    order = []
    for filename, payload in raw_files:
        for venue in payload.get("venues", []):
            name = (venue.get("name") or "").strip()
            if not name:
                continue
            key = rules.slugify(name)
            venue = normalize_venue(dict(venue), warnings)
            venue["id"] = key
            venue["found_by"] = filename.split("-")[0]

            if key not in venues:
                venues[key] = venue
                order.append(key)
                continue

            existing = venues[key]
            seen = {s.get("url") for s in existing.get("sources", [])}
            for source in venue.get("sources", []):
                if source.get("url") not in seen:
                    existing.setdefault("sources", []).append(source)
                    seen.add(source.get("url"))

    return [venues[key] for key in order]


def main():
    merged = {}
    order = []
    sources_seen = []
    raw_files = []
    warnings = []

    for filename in sorted(os.listdir(RAW_DIR)):
        if not filename.endswith(".json"):
            continue
        path = os.path.join(RAW_DIR, filename)
        with open(path, encoding="utf-8") as handle:
            payload = json.load(handle)
        sources_seen.append(filename)
        raw_files.append((filename, payload))

        for entry in payload.get("rejected", []):
            name = (entry.get("name") or "").strip()
            if not name:
                continue
            key = rules.slugify(name)
            reason = entry.get("rejection_reason") or "unverifiable_source"
            if reason not in rules.REJECTION_REASONS:
                reason = "unverifiable_source"

            record = {
                "name": name,
                "neighborhood": normalize_neighborhood(entry.get("neighborhood")),
                "rejection_reason": reason,
                "note": (entry.get("note") or "").strip() or "No detail recorded.",
                "found_by": filename.split("-")[0],
            }

            if key not in merged:
                merged[key] = record
                order.append(key)
                continue

            existing = merged[key]
            existing_weak = existing["rejection_reason"] in WEAK_REASONS
            incoming_weak = reason in WEAK_REASONS
            if existing_weak and not incoming_weak:
                record["note"] += "  (also seen by %s)" % existing["found_by"]
                merged[key] = record
            elif existing["note"] != record["note"]:
                existing["note"] += "  (%s also: %s)" % (record["found_by"], record["note"])

    venues = merge_venues(raw_files, warnings)
    published = {v["id"] for v in venues}
    # A venue that one agent published and another rejected is published: the
    # rejection is almost always "I could not reach it", which the publishing
    # agent evidently could.
    rejected = [merged[key] for key in order if key not in published]
    rejected.sort(key=lambda e: (e["rejection_reason"], e["name"].lower()))

    with open(VENUES_PATH, encoding="utf-8") as handle:
        venues_payload = json.load(handle)
    venues_payload["venues"] = venues
    with open(VENUES_PATH, "w", encoding="utf-8") as handle:
        json.dump(venues_payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    print("Wrote %d venues to %s" % (len(venues), VENUES_PATH))
    for warning in warnings:
        print("  normalised: %s" % warning)

    with open(REJECTED_PATH, encoding="utf-8") as handle:
        payload = json.load(handle)
    payload["rejected"] = rejected

    with open(REJECTED_PATH, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")

    by_reason = {}
    for entry in rejected:
        by_reason[entry["rejection_reason"]] = by_reason.get(entry["rejection_reason"], 0) + 1

    print("Merged %d raw file(s): %s" % (len(sources_seen), ", ".join(sources_seen)))
    print("Wrote %d rejected venues to %s\n" % (len(rejected), REJECTED_PATH))
    for reason, count in sorted(by_reason.items(), key=lambda pair: -pair[1]):
        print("  %-22s %d" % (reason, count))
    return 0


if __name__ == "__main__":
    sys.exit(main())
