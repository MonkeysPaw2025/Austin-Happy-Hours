# Methodology

How this guide was built, and why it is structured the way it is.

## The problem shape

Four filters were applied. They are not equally hard, and the pipeline is shaped around
that asymmetry:

| Filter | Difficulty | Where it binds |
| --- | --- | --- |
| Upscale / chef-driven | easy, high recall | discovery |
| Scene, room, solo-friendliness | soft, judgment | write-up quality |
| Evening (past 6pm) | medium | verification |
| **Weekend (Fri/Sat/Sun)** | **hard — rejects most candidates** | **verification** |

The weekend filter cannot be *searched* for. Almost every listicle says "happy hour"
without naming days, so the filter can only be used to *reject*. That forces the shape:
wide discovery, then brutal verification. Research agents propose; a separate pass does
the killing.

## Definitions

Frozen in `scripts/rules.py` so the guide, the validator and the web page cannot drift
apart from each other.

- **Weekend** = Friday, Saturday, Sunday. Friday counts — a Friday evening happy hour is
  the most useful window there is.
- **Evening** = a window still running after 18:00, *or* starting at/after 18:00, *or*
  crossing midnight. A 15:00–18:00 window fails; 16:00–19:00 passes; 22:00–01:00 passes
  and is additionally tagged late-night.
- **Qualifying venue** = at least one window that is both a weekend day and an evening
  window. Everything else is rejected regardless of how good the restaurant is.

## Discovery

Eight agents, fanned out by **geography**, plus two cross-cutting specialists.

Geography was chosen as the primary axis because each venue belongs to exactly one
district, so agent outputs are naturally disjoint and merging stays a rare-case operation.
Splitting by *source* — one agent per publication — would have been much worse: Eater, The
Infatuation, Thrillist and CultureMap all cover roughly the same thirty rooms, so the
result would be many partial records of the same venues and no agent accountable for
covering anything. Source coverage is a checklist inside each agent's brief instead.

| Agent | Territory |
| --- | --- |
| A1 | Downtown — 2nd Street District, Congress, Warehouse, Seaholm |
| A2 | Rainey Street, East Cesar Chavez, Holly |
| A3 | South Lamar, Zilker, Barton Springs |
| A4 | South Congress, Bouldin, Travis Heights, South First |
| A5 | East Austin — E 6th, E 11th/12th, Manor Rd, Cherrywood |
| A6 | Clarksville, West Sixth, Tarrytown, Rosedale |
| A7 | Hotel food and beverage, citywide |
| A8 | Citywide sweep — listicles and community threads |

**A7 (hotels) exists because it is the highest-yield vein for the weekend filter.** Hotel
restaurants serve seven days a week because their guests are there seven days a week, so
weekend and late-night happy hours survive there when they die everywhere else. It is also
reached through hotel property pages rather than restaurant press, so it is a genuinely
different retrieval path rather than duplicated effort.

**A8 ran first**, not last. Its leads were bucketed by district and injected into the other
agents' briefs as must-check seeds, which turns its overlap with them from redundancy into
coverage insurance.

Every discovery brief carried an explicit anti-padding instruction: the weekend-evening ×
upscale intersection is genuinely small, two solid candidates for a district is a correct
and complete answer, and "nothing qualifies here" is an acceptable deliverable. Without
that, agents fill an implied quota by inventing.

## Source tiers

| Tier | What | May it establish hours? |
| --- | --- | --- |
| **A** | The venue's own site, menu PDF, Instagram, or Resy/Toast/Tock page, **opened directly** | **Yes** |
| **S** | The same first-party pages, but as rendered by a **search index** rather than opened | Yes, but capped at `likely` |
| **B** | Google Business, OpenTable/Resy/Yelp listing text | Corroboration only |
| **C** | Editorial — Eater, The Infatuation, CultureMap, Austin Monthly, Time Out | Scene only, never hours |
| **D** | Reddit, user reviews, recall | Scene colour only, flagged |

### Why tier S exists

It was added mid-run, and the reason matters. The environment turned out to block all
outbound HTTPS except GitHub — the gateway returned 403 to every CONNECT for a restaurant
domain — so the tier A standard was unreachable for every venue in the city.

The choice was between quietly relaxing what "verified" meant, and naming the weaker
evidence honestly. Tier S is the second option. It is real first-party text: the venue's
own words, indexed from the venue's own site. It is also a snippet of unknown age that
nobody opened. So it may carry a venue into the guide, and it may never make one
`verified` — `scripts/validate.py` enforces that directly, and `scripts/selftest.py`
asserts the enforcement.

One research agent pushed back on this, correctly, and the pushback shaped the final
rule. Plain search returns a synthesized answer written across a whole mixed result set,
so a sentence in it cannot be attributed to any particular URL — labelling that
first-party would launder aggregator text into a record that passes validation *because*
it is labelled first-party. The workable form is a **domain-restricted** search, where
the result set contains only the venue's own pages and provenance holds by construction.
That is what the surviving entries rest on, and where an entry is weaker than that, its
`verification_notes` says so by name.

A venue cannot be published without at least one Tier A source carrying a verbatim quote
that names the days and the times. `scripts/validate.py` enforces this, and additionally
checks that the Tier A source's host actually belongs to the venue — which catches an
editorial listicle mislabelled as first-party.

### The quote requirement

This is the central anti-hallucination mechanism, and it does more work than anything else
in the pipeline. Every hours source must carry the verbatim text it was read from:

```json
{ "url": "https://…/happy-hour", "tier": "A", "claim": "hours",
  "quote": "Happy Hour: Fri & Sat 4-7pm at the bar", "accessed": "2026-08-15" }
```

You cannot fabricate a snippet you are required to paste, and the validator re-checks that
the quote contains a recognizable day token and time token. Hours that exist only in
recall are treated as absent, however right they feel.

## Verification

No agent verified its own findings. Verifiers were assigned batches from districts they
had not researched, because ownership bias is the main failure mode — an agent that spent
effort finding a venue is motivated to keep it. The brief framed the job as *falsify*, with
a clean rejection counting as success rather than failure.

Each verification recorded five checks:

1. **Day tokens.** Does the page literally name Fri/Sat/Sun/daily/seven days? "Weekends"
   with no times is not enough.
2. **Evening satisfied.** Does a window genuinely pass 18:00? The classic error is a
   4–6pm window remembered as 4–7pm.
3. **Conflict scan** against a Tier B source. Conflicts are written into
   `verification_notes`, never silently resolved in favour of one side.
4. **Staleness.** Undated menu PDF, pandemic-era language, stale copyright, an old
   Instagram post. A menu link that now redirects to the site homepage means the menu was
   pulled — treated as unverified, not as confirmation.
5. **Is it even a happy hour?** Brunch specials, industry nights, ticketed events, and
   permanent bar-menu price lists marketed as happy hour are all rejected.

## Confidence

| Value | Meaning | Where it appears |
| --- | --- | --- |
| `verified` | Tier A source, unambiguous days and times, weekend evening window confirmed, no unresolved conflict | Main guide |
| `likely` | Tier A exists but is ambiguous, conflicts with another source, or looks stale | "Call ahead first" section only, with the specific doubt stated |
| `unverified` | Only Tier B/C/D evidence — plausible but unproven | Not published; written to `data/rejected.json` |

A `likely` venue is never mixed into the main table with a caveat attached. People read
tables and skip caveats, so it goes in its own section or it does not go in.

## Writing about the room, not the people

Scene notes describe **rooms**: layout, bar seat count, noise, lighting, how dressed-up the
space is, whether solo counter-dining is normal there, what hour it peaks. Where published
editorial characterizes a venue's crowd, that characterization is relayed with attribution
rather than asserted as fact.

This is not only the defensible framing, it is the more useful one. "Fourteen counter seats,
elbow to elbow, loud enough that talking to the person next to you costs nothing" tells you
more about whether an evening will work than any claim about who is in the room.

## What this run actually achieved, and where it stopped

Honest accounting, because the numbers are the point:

| | |
| --- | --- |
| Venues screened | 125 |
| Published to the guide | 10, all `likely` |
| Confirmed by a directly-opened page | **0** |
| Rejected with a substantive reason | 69 |
| Rejected as unreachable or untested | 46 |

The single most consequential correction came late. The citywide sweep concluded that the
anchor venue, Kitsu Nori, had no happy hour at all. It does — a late "Tuna After Dark"
window running past 9pm on Friday, Saturday and Sunday. The sweep had stopped one search
short. That is worth recording because it is the failure mode this whole design is built
around: an absence of evidence quietly becoming a statement of fact.

Two things ran out before the work did. Network access was never available, and the
session's 200-call web search budget was exhausted while several districts still had
untested candidates. Those candidates are in `data/rejected.json` under
`unverifiable_source`, with notes distinguishing "we checked and it fails" from "we never
got to it" — the two must not be confused on a re-run.

Highest-value unfinished leads, roughly in order: Fairmont's Rules & Regs (its Thursday
to Sunday days already clear the filter, but no times were recoverable), Péché (an
all-night Sunday window, traceable only to aggregators so far), Jupiter Supper Club (a
Friday and Saturday midnight-to-2am menu that may or may not be separable from a ticketed
jazz set), J-Prime on Brazos, Soto on South Lamar, and Winebelly.

## Known limitations

- **Happy hours change without notice.** Every entry carries its verification date and
  source link precisely so the reader can re-check rather than trust.
- **First-party sources are themselves sometimes stale.** A restaurant that quietly ended
  its happy hour often leaves the page up. The staleness checks catch some of this, not all.
- **Coverage is not exhaustive.** It is a filtered list, not a census. Venues that keep
  their happy hour details only on Instagram stories, or only on a chalkboard, are
  structurally invisible to this method.
- **Verification was point-in-time.** Everything here was checked on the dates recorded in
  `last_verified`, and it decays from that moment.
