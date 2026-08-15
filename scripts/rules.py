"""Frozen domain rules for the Austin weekend-evening happy hour guide.

Every definition that the guide, the validator and the web page depend on lives
here and only here, so the three cannot drift apart. If you change a rule,
change it in this file.
"""

import re
import unicodedata

SCHEMA_VERSION = 1

# --- Days -------------------------------------------------------------------

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
DAY_LABELS = {
    "mon": "Mon", "tue": "Tue", "wed": "Wed", "thu": "Thu",
    "fri": "Fri", "sat": "Sat", "sun": "Sun",
}
# Long forms, for prose and page furniture. Kept here rather than in the
# renderer so a day name has exactly one spelling in the project.
DAY_NAMES = {
    "mon": "Monday", "tue": "Tuesday", "wed": "Wednesday", "thu": "Thursday",
    "fri": "Friday", "sat": "Saturday", "sun": "Sunday",
}
DAY_ORDER = {day: i for i, day in enumerate(DAYS)}


def weekend_days_in_order():
    return sorted(WEEKEND_DAYS, key=DAY_ORDER.__getitem__)

# The whole premise of this guide. Friday counts: a Friday evening happy hour is
# the single most useful window there is.
WEEKEND_DAYS = {"fri", "sat", "sun"}

# --- Time -------------------------------------------------------------------

# "Evening" means you can turn up after work and still catch it. A 3-6pm window
# ends exactly at the cutoff and does not qualify; a 4-7pm window does.
EVENING_CUTOFF_MIN = 18 * 60  # 18:00

# A window starting at or after this is tagged as a late-night happy hour.
LATE_NIGHT_START_MIN = 21 * 60  # 21:00

TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def to_minutes(hhmm):
    """'16:30' -> 990. Raises ValueError on anything not 24h HH:MM."""
    match = TIME_RE.match(hhmm or "")
    if not match:
        raise ValueError("expected 24-hour HH:MM, got %r" % (hhmm,))
    return int(match.group(1)) * 60 + int(match.group(2))


def crosses_midnight(window):
    """A 22:00-01:00 window has end < start. That is legal and means late night."""
    return to_minutes(window["end"]) < to_minutes(window["start"])


def is_evening(window):
    """Still running at or after 18:00, or running past midnight."""
    start = to_minutes(window["start"])
    end = to_minutes(window["end"])
    if end < start:            # crosses midnight, so it is by definition evening
        return True
    return end > EVENING_CUTOFF_MIN or start >= EVENING_CUTOFF_MIN


def is_late_night(window):
    return to_minutes(window["start"]) >= LATE_NIGHT_START_MIN or crosses_midnight(window)


def is_weekend_evening(window):
    return window["day"] in WEEKEND_DAYS and is_evening(window)


def qualifying_windows(venue):
    """The windows that earn a venue its place in this guide."""
    return [w for w in venue.get("hh_schedule", []) if is_weekend_evening(w)]


def qualifies(venue):
    return bool(qualifying_windows(venue))


def sort_windows(windows):
    return sorted(windows, key=lambda w: (DAY_ORDER[w["day"]], to_minutes(w["start"])))


def format_time(hhmm):
    """'16:00' -> '4pm', '16:30' -> '4:30pm'. Guide-facing, not data."""
    minutes = to_minutes(hhmm)
    hour, minute = divmod(minutes, 60)
    suffix = "am" if hour < 12 else "pm"
    display_hour = hour % 12 or 12
    if minute:
        return "%d:%02d%s" % (display_hour, minute, suffix)
    return "%d%s" % (display_hour, suffix)


def format_window(window):
    return "%s-%s" % (format_time(window["start"]), format_time(window["end"]))


# --- Enums ------------------------------------------------------------------

NEIGHBORHOODS = {
    "downtown": "Downtown",
    "rainey": "Rainey & East Cesar Chavez",
    "south-lamar": "South Lamar & Zilker",
    "south-congress": "South Congress & Bouldin",
    "east-austin": "East Austin",
    "clarksville-west": "Clarksville & West Sixth",
}

# "$" never appears here on purpose: a cheap venue fails the "high caliber" bar
# and is rejected before it reaches the dataset.
PRICE_TIERS = ["$$", "$$$", "$$$$"]

HH_AREAS = ["bar_only", "bar_and_lounge", "patio_only", "full_dining_room"]
WINDOW_SCOPES = ["bar", "bar_and_lounge", "patio", "full_room"]
DRESS_CODES = ["casual", "smart_casual", "dressy", "jacket_suggested"]
NOISE_LEVELS = ["quiet", "conversational", "lively", "loud"]
RESERVATION_NEEDS = ["not_needed", "recommended", "required"]

# The top of the solo-friendliness scale. Mirrors schema/venue.schema.json, and
# exists so no renderer has to hardcode "/5".
SOLO_RATING_MAX = 5

VENUE_CATEGORIES = [
    "chef-driven",
    "hotel",
    "wine-bar",
    "cocktail-lounge",
    "steakhouse",
]

# --- Evidence ---------------------------------------------------------------

# Only the venue speaking for itself may establish hours.
#
#   A  the venue's own page, fetched directly and read in full
#   S  the venue's own page as indexed by a search engine -- real first-party
#      text, but a snippet of unknown age that we could not open ourselves
#   B  listings (Google, Resy, Yelp): corroboration only
#   C  editorial: scene only, never hours
#   D  community and recall: colour only
#
# S exists because it is the honest label for evidence that is genuinely the
# venue's own words but was not confirmed live. It may support a venue, but it
# can never make one "verified" -- see VERIFIED_TIERS.
SOURCE_TIERS = ["A", "S", "B", "C", "D"]
HOURS_TIERS = {"A", "S"}
VERIFIED_TIERS = {"A"}
SOURCE_CLAIMS = ["hours", "scene", "menu", "general"]

# Hosts that count as first-party even though they are not the venue's own
# domain: a venue's own Instagram or its own ordering page is still the venue
# speaking for itself.
FIRST_PARTY_HOSTS = {
    "instagram.com", "www.instagram.com",
    "facebook.com", "www.facebook.com",
    "resy.com", "www.resy.com",
    "toasttab.com", "www.toasttab.com", "order.toasttab.com",
    "exploretock.com", "www.exploretock.com",
    "sevenrooms.com", "www.sevenrooms.com",
    "opentable.com", "www.opentable.com",
    "squareup.com", "www.squareup.com",
}

CONFIDENCE_LEVELS = ["verified", "likely"]  # "unverified" never reaches venues.json

REJECTION_REASONS = [
    "no_weekend_hh",
    "afternoon_only",
    "not_upscale",
    "permanently_closed",
    "unverifiable_source",
    "hh_discontinued",
    "not_a_real_hh",
    "out_of_scope_area",
]

# --- Staleness --------------------------------------------------------------

STALE_WARN_DAYS = 90
STALE_FAIL_DAYS = 365

# --- Text -------------------------------------------------------------------

_SLUG_STRIP_RE = re.compile(r"[^a-z0-9]+")


def slugify(name):
    """'Otoko & Watertrade' -> 'otoko-and-watertrade'."""
    text = unicodedata.normalize("NFKD", name)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower().replace("&", " and ").replace("'", "").replace("’", "")
    text = _SLUG_STRIP_RE.sub("-", text)
    return text.strip("-")
