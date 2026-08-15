# Austin Happy Hours — weekend evenings, upscale only

A small, verified list of high-caliber Austin restaurants and bars whose happy hour is
**still running on a Friday, Saturday or Sunday evening**.

Most happy hour guides are useless for this. They are overwhelmingly Monday-to-Thursday,
they end at 6pm, and they are copied from articles written years ago. This one applies two
filters that almost nothing survives, and shows its work.

## What qualifies

A venue is in this guide only if it has at least one happy hour window that is **both**:

1. **On a weekend** — Friday, Saturday or Sunday, and
2. **In the evening** — still running after 6:00pm, or a late-night window (roughly
   9pm to close), or an all-day/all-night weekend offer.

A window ending at exactly 6:00pm does not qualify. Neither does a Monday-to-Thursday
happy hour, however good it is.

"High caliber" means chef-driven restaurants, steakhouses and fine dining, upscale hotel
restaurants and bars, and serious cocktail lounges and wine bars with real food. Cheap
drink specials are out regardless of how good the deal is.

Geographic scope is central Austin: Downtown, Rainey, South Lamar and Zilker, South
Congress and Bouldin, East Austin, and Clarksville and West Sixth. The Domain, Arboretum,
Westlake and the suburbs are out of scope.

## How to read it

**[GUIDE.md](GUIDE.md)** is the guide. It leads with a short table, then ranks venues by
how comfortable it is to turn up alone at the bar, then gives a full entry per venue.

Two sections exist to make the rest trustworthy:

- **Call ahead first** — venues where something could not be pinned down. Separated out
  rather than mixed into the main list with a footnote, because people read tables and
  skip footnotes.
- **Considered and dropped** — what the filter removed and why, so you can see the
  guide is a filter rather than a listicle, and so nobody re-researches the same dead
  happy hour next year.

## Status: 8 of 11 venues confirmed against a page we opened

The first run of this research had no outbound network access except GitHub, so no
restaurant website could be opened directly and **all 10 of its venues shipped
unconfirmed**. A second run, with an egress allowlist in place, opened the pages. That
changed the guide substantially rather than merely stamping it:

| | First run | Re-run |
| --- | --- | --- |
| Venues published | 10 | 11 |
| **Confirmed by a directly-opened page** | **0** | **8** |
| Venues screened | 125 | 146 |
| Rejected with a substantive reason | 69 | 117 |
| Rejected as unreachable or untested | 46 | 18 |

**Half of the original ten did not survive.** Uchi's own page now reads `happy hour /
every day / 4pm - 6pm`, which ends exactly on the cutoff; Arriba Abajo's is Sunday to
Thursday 3–6pm, and the "daily patio" window its entry rested on does not exist; The
Driskill Bar no longer advertises a happy hour at all and now opens at 4:30pm, which a
4–7pm window cannot fit inside; Otopia's Sunday offer has vanished from the one page
that listed it; and Kalimotxo could not be raised above a page-title fragment in two
attempts. Six venues were added, four of them confirmed.

Three entries remain `likely` and sit in their own "call ahead" section: J-Prime,
Lenoir and Jeffrey's, each because the venue's own domain could not be opened and the
evidence is a search-index snippet or a booking-platform page.

The re-run's own limit is now the allowlist rather than the network. It was built from
the first run's candidate set, so a venue that run never named is unreachable by
construction — which is exactly what happened to eleven new candidates found this time,
including the best of them. Those hosts are recorded in `docs/network-allowlist.txt`
for a third run.

**Happy hour times change without notice. Call before you make the trip.**

## How the hours were established

Every set of hours in this guide traces to a **first-party source** — the venue's own
website, its own menu, its own Instagram, or its own booking or ordering page — and is
stored alongside the wording it came from. You can see the quote and the URL for
every venue in `data/venues.json`.

Editorial coverage (Eater, The Infatuation, CultureMap, Time Out) is used for describing
the room, never for hours. Those articles go stale quietly and are the main reason happy
hour guides are wrong. Recalled or assumed hours are treated as no hours at all.

Full method, source tiers and confidence policy: **[docs/METHODOLOGY.md](docs/METHODOLOGY.md)**.

## Staleness

**Happy hour times change without notice. Call before you make the trip.**

Every venue carries its own `last_verified` date and its source link, so you can check the
primary source yourself rather than trusting this file. Entries older than 90 days raise a
warning; entries older than a year fail validation and must be re-verified or moved to
`data/rejected.json`.

## Repo layout

| Path | What it is |
| --- | --- |
| `GUIDE.md` | The guide. **Generated — do not edit by hand.** |
| `data/venues.json` | Source of truth. Every venue, with sources and quotes. |
| `data/rejected.json` | Venues deliberately left out, with reasons. |
| `schema/venue.schema.json` | The record shape, as documentation. |
| `scripts/rules.py` | The filter definitions, in one place so nothing can drift. |
| `scripts/validate.py` | Schema and domain checks. |
| `scripts/selftest.py` | Proves the validator catches what it claims to. |
| `scripts/generate_guide.py` | Renders `GUIDE.md` from the data. |
| `scripts/check_links.py` | Checks source URLs are still live. Run by hand. |
| `research/raw/` | Raw research agent output, kept as the provenance trail. |

## Working on it

```sh
bash scripts/check.sh          # self-test, validate, and confirm GUIDE.md is in sync
```

Edit `data/venues.json`, then regenerate:

```sh
python3 scripts/generate_guide.py
```

Everything is Python standard library — there is nothing to install.

Before publishing a change to the data, check the source links are still alive:

```sh
python3 scripts/check_links.py
```

This is not part of CI on purpose. Restaurant websites are flaky and rate-limited, and a
permanently red CI is one everybody learns to ignore.
