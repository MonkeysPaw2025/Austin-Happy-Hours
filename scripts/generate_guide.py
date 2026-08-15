#!/usr/bin/env python3
"""Render GUIDE.md from data/venues.json. Standard library only.

GUIDE.md is generated, never hand-edited: the moment prose and JSON are
maintained separately they drift, and the reader gets whichever one is stale.

    python3 scripts/generate_guide.py            # write GUIDE.md
    python3 scripts/generate_guide.py --check    # fail if GUIDE.md is out of date
"""

import json
import os
import sys
from itertools import groupby

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import rules  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENUES_PATH = os.path.join(ROOT, "data", "venues.json")
REJECTED_PATH = os.path.join(ROOT, "data", "rejected.json")
GUIDE_PATH = os.path.join(ROOT, "GUIDE.md")

BANNER = (
    "<!-- GENERATED FILE - DO NOT EDIT.\n"
    "     Edit data/venues.json and run: python3 scripts/generate_guide.py -->\n"
)

SCOPE_LABELS = {
    "bar": "bar only",
    "bar_and_lounge": "bar & lounge",
    "patio": "patio",
    "full_room": "whole room",
}
AREA_LABELS = {
    "bar_only": "Bar only",
    "bar_and_lounge": "Bar & lounge",
    "patio_only": "Patio only",
    "full_dining_room": "Whole dining room",
}
DRESS_LABELS = {
    "casual": "Casual",
    "smart_casual": "Smart casual",
    "dressy": "Dressy",
    "jacket_suggested": "Jacket suggested",
}
RESERVATION_LABELS = {
    "not_needed": "Walk in",
    "recommended": "Reservation recommended",
    "required": "Reservation required",
}


# --- formatting helpers -----------------------------------------------------

def compress_days(days):
    """['fri','sat','sun'] -> 'Fri-Sun'. Non-consecutive days stay listed."""
    ordered = sorted(set(days), key=lambda d: rules.DAY_ORDER[d])
    runs = []
    for _, group in groupby(enumerate(ordered), lambda pair: pair[0] - rules.DAY_ORDER[pair[1]]):
        run = [day for _, day in group]
        if len(run) >= 3:
            runs.append("%s-%s" % (rules.DAY_LABELS[run[0]], rules.DAY_LABELS[run[-1]]))
        else:
            runs.extend(rules.DAY_LABELS[day] for day in run)
    return ", ".join(runs)


def summarize_schedule(windows):
    """Collapse windows sharing a time and scope into one 'Fri-Sun 4pm-7pm' line."""
    buckets = {}
    for window in windows:
        key = (window["start"], window["end"], window["scope"])
        buckets.setdefault(key, []).append(window["day"])

    ordered_keys = sorted(
        buckets,
        key=lambda k: (min(rules.DAY_ORDER[d] for d in buckets[k]), rules.to_minutes(k[0])),
    )
    parts = []
    for key in ordered_keys:
        start, end, scope = key
        parts.append("%s %s (%s)" % (
            compress_days(buckets[key]),
            rules.format_window({"start": start, "end": end}),
            SCOPE_LABELS[scope],
        ))
    return "; ".join(parts)


def weekend_summary(venue):
    return summarize_schedule(rules.qualifying_windows(venue))


def cell(text):
    """Markdown table cells cannot contain a raw pipe or a newline."""
    return (text or "").replace("|", "\\|").replace("\n", " ").strip()


def has_late_night(venue):
    return any(rules.is_late_night(w) for w in rules.qualifying_windows(venue))


def weekend_day_count(venue):
    return len({w["day"] for w in rules.qualifying_windows(venue)})


def headline_rank(venue):
    """Deterministic ordering for the lead table: breadth of weekend coverage
    first, then how easy it is to walk in alone."""
    solo = (venue.get("solo_friendly") or {}).get("rating", 0)
    return (
        -weekend_day_count(venue),
        -solo,
        -(1 if has_late_night(venue) else 0),
        venue["id"],
    )


def solo_rank(venue):
    solo = (venue.get("solo_friendly") or {}).get("rating", 0)
    seats = (venue.get("bar_seating") or {}).get("seats_estimate") or 0
    return (-solo, -seats, venue["id"])


# --- sections ---------------------------------------------------------------

def render_header(verified, likely, anchor_name):
    lines = [
        BANNER,
        "# Austin: upscale happy hours that run on weekend evenings",
        "",
        "Most Austin happy hours are Monday to Thursday and over by 6pm. This guide is",
        "only the ones that are **still running on a Friday, Saturday or Sunday evening**",
        "at a restaurant worth being seen in.",
        "",
        "Every set of hours here traces to the venue's own website, menu or Instagram and",
        "is stored with the wording it came from. Nothing is included on memory, and every",
        "entry says how solid its evidence actually is.",
        "",
        "- **%d venues** cleared the filter: %d confirmed, %d needing a phone call first."
        % (len(verified) + len(likely), len(verified), len(likely)),
        "- Happy hour times change without notice. Check the source link, or call.",
    ]
    if anchor_name:
        lines.append("- The **%s** comparison column scores how close a room is to %s."
                     % (anchor_name, anchor_name))
    lines.append("")
    return lines


def render_short_answer(venues):
    lines = ["## The short answer", ""]
    if not venues:
        lines += ["_No venues cleared verification._", ""]
        return lines
    lines += [
        "| Venue | Where | Weekend evening window | Why |",
        "| --- | --- | --- | --- |",
    ]
    for venue in sorted(venues, key=headline_rank)[:5]:
        lines.append("| **%s** | %s | %s | %s |" % (
            cell(venue["name"]),
            cell(rules.NEIGHBORHOODS[venue["neighborhood"]]),
            cell(weekend_summary(venue)),
            cell(venue["hh_deal_summary"]),
        ))
    lines.append("")
    return lines


def render_solo(venues):
    lines = [
        "## Best for turning up on your own",
        "",
        "Ranked by how normal it is to eat and drink alone at the bar there, then by how",
        "many bar seats there are to actually get.",
        "",
        "| Venue | Bar seats | Walk in? | When to arrive | Notes |",
        "| --- | --- | --- | --- | --- |",
    ]
    for venue in sorted(venues, key=solo_rank)[:8]:
        seating = venue.get("bar_seating") or {}
        seats = seating.get("seats_estimate")
        peak = (venue.get("scene") or {}).get("peak_times") or []
        lines.append("| **%s** | %s | %s | %s | %s |" % (
            cell(venue["name"]),
            cell(str(seats) if seats else "-"),
            "yes" if seating.get("walk_in_friendly") else "no",
            cell(peak[0] if peak else "-"),
            cell((venue.get("solo_friendly") or {}).get("notes", "")),
        ))
    lines.append("")
    return lines


def render_anchor(venues, anchor_name):
    similar = [v for v in venues if v.get("anchor_similarity", 0) >= 3]
    if not anchor_name or not similar:
        return []
    lines = [
        "## If you liked %s" % anchor_name,
        "",
        "Design-forward rooms with counter seating, on the same wavelength.",
        "",
        "| Venue | Where | Weekend evening window | Similarity |",
        "| --- | --- | --- | --- |",
    ]
    for venue in sorted(similar, key=lambda v: (-v["anchor_similarity"], v["id"])):
        lines.append("| **%s** | %s | %s | %s |" % (
            cell(venue["name"]),
            cell(rules.NEIGHBORHOODS[venue["neighborhood"]]),
            cell(weekend_summary(venue)),
            "*" * venue["anchor_similarity"],
        ))
    lines.append("")
    return lines


def render_venue(venue):
    scene = venue.get("scene") or {}
    seating = venue.get("bar_seating") or {}
    reservations = venue.get("reservations") or {}

    lines = [
        "### %s" % venue["name"],
        "",
        "%s | %s | %s" % (
            ", ".join(venue.get("cuisine", [])) or "-",
            venue["price_tier"],
            venue.get("address", {}).get("street", ""),
        ),
        "",
        "**Happy hour** %s" % summarize_schedule(venue["hh_schedule"]),
        "",
        venue["hh_deal_summary"],
        "",
    ]

    discounts = venue.get("discounts") or []
    if discounts:
        for discount in discounts:
            price = discount.get("example_price")
            lines.append("- %s: %s%s" % (
                discount.get("category", "").capitalize(),
                discount.get("detail", ""),
                " (%s)" % price if price else "",
            ))
        lines.append("")

    lines += [
        "| | |",
        "| --- | --- |",
        "| Where it applies | %s |" % cell(AREA_LABELS[venue["hh_area"]]),
        "| Bar seats | %s%s |" % (
            seating.get("seats_estimate") or "-",
            ", walk-ins fine" if seating.get("walk_in_friendly") else ", hard to get",
        ),
        "| Dress | %s |" % cell(DRESS_LABELS[venue["dress_code"]]),
        "| Noise | %s |" % cell(scene.get("noise_level", "-")),
        "| Solo at the bar | %d/5 |" % (venue.get("solo_friendly") or {}).get("rating", 0),
        "| Booking | %s%s |" % (
            cell(RESERVATION_LABELS[reservations.get("needed", "not_needed")]),
            "; bar walk-ins for happy hour" if reservations.get("hh_bar_walkin_ok") else "",
        ),
        "| Peak | %s |" % cell(", ".join(scene.get("peak_times") or []) or "-"),
        "",
        "**The room.** %s" % scene.get("crowd_profile", ""),
        "",
    ]

    tags = scene.get("vibe_tags") or []
    if tags:
        lines += ["_%s_" % " / ".join(tags), ""]

    if (venue.get("verification_notes") or "").strip():
        lines += ["> **Check before you go:** %s" % venue["verification_notes"], ""]

    source_links = ["[%s](%s)" % (source.get("claim", "source"), source["url"])
                    for source in venue.get("sources", []) if source.get("url")]
    lines += [
        "[Website](%s) &middot; sources: %s &middot; verified %s" % (
            venue.get("website", ""),
            ", ".join(source_links),
            venue.get("last_verified", "-"),
        ),
        "",
    ]
    return lines


def render_full_entries(venues):
    lines = ["## Every confirmed venue", ""]
    for slug, label in rules.NEIGHBORHOODS.items():
        in_area = sorted([v for v in venues if v["neighborhood"] == slug], key=headline_rank)
        if not in_area:
            continue
        lines += ["## %s" % label, ""]
        for venue in in_area:
            lines += render_venue(venue)
    return lines


def render_likely(venues):
    if not venues:
        return []
    lines = [
        "## Call ahead first",
        "",
        "These look right but something could not be pinned down. Ring the bar before you",
        "make the trip.",
        "",
        "| Venue | Where | Claimed window | What is unresolved |",
        "| --- | --- | --- | --- |",
    ]
    for venue in sorted(venues, key=headline_rank):
        lines.append("| **%s** | %s | %s | %s |" % (
            cell(venue["name"]),
            cell(rules.NEIGHBORHOODS[venue["neighborhood"]]),
            cell(weekend_summary(venue)),
            cell(venue.get("verification_notes", "")),
        ))
    lines.append("")
    return lines


def render_rejected(rejected):
    if not rejected:
        return []
    lines = [
        "## Considered and dropped",
        "",
        "Listed so you can see what the filter actually removed, and so nobody wastes an",
        "evening on a happy hour that ended in 2023.",
        "",
        "| Venue | Reason | Detail |",
        "| --- | --- | --- |",
    ]
    for entry in sorted(rejected, key=lambda e: (e.get("rejection_reason", ""), e.get("name", ""))):
        lines.append("| %s | `%s` | %s |" % (
            cell(entry.get("name", "")),
            entry.get("rejection_reason", ""),
            cell(entry.get("note", "")),
        ))
    lines.append("")
    return lines


def render(payload, rejected_payload):
    venues = payload.get("venues", [])
    verified = [v for v in venues if v.get("confidence") == "verified"]
    likely = [v for v in venues if v.get("confidence") == "likely"]
    anchor_name = payload.get("anchor_venue")

    # Normally the confirmed venues are the guide and the unconfirmed ones sit in
    # their own section, so the two are never mixed. When nothing could be
    # confirmed at all there is nothing to mix, and burying every venue in a
    # footnote would make the guide unreadable for no gain in honesty -- so the
    # unconfirmed set becomes the guide, under a banner that says so once, loudly.
    primary = verified or likely
    unconfirmed_run = not verified and bool(likely)

    lines = []
    lines += render_header(verified, likely, anchor_name)
    if unconfirmed_run:
        lines += [
            "> ### Nothing here is confirmed",
            "> ",
            "> Every venue below is marked **call ahead**. The research environment for this",
            "> run could not open any restaurant website directly, so no set of hours was",
            "> confirmed against a page we opened ourselves. What you are reading is each",
            "> venue's own published wording as returned by a search index — real, but of",
            "> unknown age.",
            "> ",
            "> **Phone the bar before you make the trip.** Each entry lists exactly what is",
            "> unresolved about it, and links its source so you can check yourself.",
            "",
        ]
    lines += render_short_answer(primary)
    lines += render_solo(primary)
    lines += render_anchor(primary, anchor_name)
    lines += render_full_entries(primary)
    if not unconfirmed_run:
        lines += render_likely(likely)
    lines += render_rejected(rejected_payload.get("rejected", []))
    lines += [
        "---",
        "",
        "Generated from `data/venues.json` by `scripts/generate_guide.py`.",
        "Method and source rules: [docs/METHODOLOGY.md](docs/METHODOLOGY.md).",
        "",
    ]
    return "\n".join(lines)


def main():
    with open(VENUES_PATH, encoding="utf-8") as handle:
        payload = json.load(handle)
    with open(REJECTED_PATH, encoding="utf-8") as handle:
        rejected_payload = json.load(handle)

    output = render(payload, rejected_payload)

    if "--check" in sys.argv:
        existing = ""
        if os.path.exists(GUIDE_PATH):
            with open(GUIDE_PATH, encoding="utf-8") as handle:
                existing = handle.read()
        if existing != output:
            print("GUIDE.md is out of date. Run: python3 scripts/generate_guide.py")
            return 1
        print("GUIDE.md is up to date.")
        return 0

    with open(GUIDE_PATH, "w", encoding="utf-8") as handle:
        handle.write(output)
    print("Wrote %s (%d venues)" % (GUIDE_PATH, len(payload.get("venues", []))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
