#!/usr/bin/env python3
"""Render site/index.html from data/venues.json. Standard library only.

Same discipline as generate_guide.py: the page is generated, so it cannot drift
from the data -- and `--check` is what makes that claim true rather than merely
hopeful. Every count and every claim about the dataset on this page is computed
here. Comments in the CSS describe rules, never counts, because the stylesheet
is interpolated verbatim into the artifact and ships to the reader.

Self-contained output -- no external CSS, fonts or scripts -- because the
publishing target blocks every external host. It also supplies the document
wrapper, which is why nothing here emits <!DOCTYPE>, <html>, <head> or <body>.

    python3 scripts/build_page.py
    python3 scripts/build_page.py --check
"""

import collections
import json
import os
import sys
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import rules  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENUES_PATH = os.path.join(ROOT, "data", "venues.json")
REJECTED_PATH = os.path.join(ROOT, "data", "rejected.json")
OUT_PATH = os.path.join(ROOT, "site", "index.html")

# The time axis every window is drawn against: 4pm to midnight, the span the
# whole guide is about.
AXIS_START = 16 * 60
AXIS_END = 24 * 60

DRESS_LABELS = {
    "casual": "Casual", "smart_casual": "Smart casual",
    "dressy": "Dressy", "jacket_suggested": "Jacket",
}
AREA_LABELS = {
    "bar_only": "Bar only", "bar_and_lounge": "Bar & lounge",
    "patio_only": "Patio", "full_dining_room": "Whole room",
}

# Groups are declared in the data's own confidence order, and asserted against
# it, so adding a confidence level fails loudly here instead of silently
# dropping every venue that carries it.
GROUPS = [
    {
        "key": "verified",
        "id": "confirmed",
        "title": "Confirmed",
        "sub": "Hours read off a page we opened ourselves, quoted in the data.",
    },
    {
        "key": "likely",
        "id": "call-ahead",
        "title": "Call ahead first",
        "sub": "These look right, but something could not be pinned down. "
               "Ring the bar before you make the trip.",
    },
]
assert [g["key"] for g in GROUPS] == rules.CONFIDENCE_LEVELS, \
    "GROUPS must cover rules.CONFIDENCE_LEVELS, in order"

CONF_BADGE = {"verified": ("conf", "Confirmed"), "likely": ("call", "Call ahead")}

# Why a venue is only "likely", derived from its own evidence rather than
# asserted. Both branches are entailed by the tier definitions in
# docs/METHODOLOGY.md, so neither can rot as the data changes.
DOUBT_LEDE = {
    "A": "A first-party page was opened, but it does not settle the times above.",
    "S": "Nobody could open this venue's own page. The times above are the "
         "venue's own wording as a search index returned it.",
}

REASON_LABELS = {"permanently_closed": "closed", "afternoon_only": "ends too early"}
DROPPED_LIST_CAP = 18


def axis_position(minutes):
    return max(0.0, min(100.0, (minutes - AXIS_START) / (AXIS_END - AXIS_START) * 100))


def build_venue(venue):
    """Flatten a venue into exactly what the page needs, computed here rather
    than in the browser so the client script stays trivial."""
    windows = []
    for window in rules.sort_windows(rules.qualifying_windows(venue)):
        start = rules.to_minutes(window["start"])
        end = rules.to_minutes(window["end"])
        # The axis starts at 4pm. A qualifying window may legally start earlier
        # (rules.is_evening admits 3pm-7pm), and clamping one would draw a bar
        # that disagrees with its own label. Fail the build instead.
        if start < AXIS_START:
            raise ValueError(
                "%s has a qualifying window starting at %s, before the %s axis "
                "start; widen AXIS_START rather than drawing it wrong"
                % (venue["name"], window["start"], rules.format_time("%02d:00" % (AXIS_START // 60)))
            )
        crosses = rules.crosses_midnight(window)
        if crosses:                # clamp to the axis end, and say so on the card
            end = AXIS_END
        windows.append({
            "day": rules.DAY_LABELS[window["day"]],
            "key": window["day"],
            "label": rules.format_window(window),
            "left": round(axis_position(start), 2),
            "width": round(axis_position(end) - axis_position(start), 2),
            "late": rules.is_late_night(window),
            "crosses": crosses,
        })

    seating = venue.get("bar_seating") or {}
    scene = venue.get("scene") or {}
    facts = []
    if seating.get("seats_estimate"):
        facts.append("%d bar seats" % seating["seats_estimate"])
    if seating.get("walk_in_friendly"):
        facts.append("walk-ins fine")
    facts.append(DRESS_LABELS.get(venue.get("dress_code"), ""))
    facts.append(AREA_LABELS.get(venue.get("hh_area"), ""))
    if scene.get("noise_level"):
        facts.append(scene["noise_level"].capitalize())

    # A card can otherwise carry four links all called "hours", several of them
    # the same URL, plus a "Website" that is itself one of them. Label by host
    # and path so two pages on one domain are told apart, and let the website
    # take part in the same de-duplication instead of sitting outside it -- for
    # a venue whose only reachable page is its booking listing, a link labelled
    # "Website" pointing at opentable.com is a small lie.
    website = venue.get("website", "")
    candidates = list(venue.get("sources", []))
    if website:
        candidates.insert(0, {"url": website, "claim": "website"})

    # One URL can be the website AND the hours source, as it is for a venue
    # reachable only through its booking listing. Keep the most informative
    # claim rather than whichever came first.
    claim_rank = {"hours": 0, "menu": 1, "scene": 2, "general": 3, "website": 4}
    best = {}
    order = []
    for source in candidates:
        url = source.get("url")
        if not url:
            continue
        # Normalise the key the same way the label is built, or a venue listing
        # both www and bare forms of its home page renders two links with
        # identical visible text.
        key = url.rstrip("/").replace("://www.", "://")
        claim = source.get("claim", "source")
        if key not in best:
            best[key] = (url, claim)
            order.append(key)
        elif claim_rank.get(claim, 9) < claim_rank.get(best[key][1], 9):
            best[key] = (best[key][0], claim)

    links = []
    for key in order:
        url, claim = best[key]
        parsed = urlparse(url)
        host = (parsed.netloc or "").replace("www.", "")
        path = parsed.path.rstrip("/")
        if len(path) > 22:
            path = path[:21] + "…"
        links.append({"url": url, "claim": claim, "label": host + path})

    hours_tiers = {s.get("tier") for s in venue.get("sources", [])
                   if s.get("claim") == "hours"}

    return {
        "id": venue["id"],
        "name": venue["name"],
        "hood": rules.NEIGHBORHOODS[venue["neighborhood"]],
        "hoodKey": venue["neighborhood"],
        "cuisine": ", ".join(venue.get("cuisine", [])),
        "price": venue["price_tier"],
        "address": venue.get("address", {}).get("street", ""),
        "windows": windows,
        "days": sorted({w["key"] for w in windows},
                       key=lambda d: rules.DAY_ORDER[d]),
        "late": any(w["late"] for w in windows),
        "summary": venue["hh_deal_summary"],
        "deals": [d.get("detail", "") + (" (%s)" % d["example_price"]
                                         if d.get("example_price") else "")
                  for d in venue.get("discounts", [])],
        "solo": (venue.get("solo_friendly") or {}).get("rating", 0),
        "soloNote": (venue.get("solo_friendly") or {}).get("notes", ""),
        "room": scene.get("crowd_profile", ""),
        "facts": [f for f in facts if f],
        "notes": (venue.get("verification_notes") or "").strip(),
        "website": website,
        "links": links,
        "verified": venue.get("last_verified", ""),
        # No default: confidence is required and enum-checked by validate.py, so
        # a default could only turn a schema violation into a silent mislabel.
        "confidence": venue["confidence"],
        "tierA": "A" in hours_tiers,
        "doubtLede": DOUBT_LEDE["A" if "A" in hours_tiers else "S"],
    }


CSS = """
*,*::before,*::after{box-sizing:border-box}
/* Light palette is the complete set; dark redefines only these tokens, in both
   the un-stamped prefers-color-scheme state and the explicitly stamped one. */
:root{
  --ground:#EFF0F5; --card:#FFFFFF; --raised:#E4E6EF;
  --ink:#161A28; --muted:#5D6480; --faint:#646B89;
  --line:#D5D8E4; --line-strong:#80869E; --gold:#8A6516; --gold-soft:#EFE2C4;
  --late:#5B3FA8; --late-soft:#E7E0F7; --flag:#9A4A32; --flag-soft:#F6E3DD;
  --shadow:0 1px 2px rgba(22,26,40,.06),0 4px 14px rgba(22,26,40,.05);
  --stick:9rem;
}
@media (prefers-color-scheme:dark){
  :root:not([data-theme="light"]){
    --ground:#0C0F1A; --card:#151A2B; --raised:#1F2539;
    --ink:#E9EBF3; --muted:#9AA1BC; --faint:#949BB8;
    --line:#272D44; --line-strong:#666E90; --gold:#D9A94B; --gold-soft:#3A2E12;
    --late:#B49CF5; --late-soft:#291F46; --flag:#E29277; --flag-soft:#3A211A;
    --shadow:0 1px 2px rgba(0,0,0,.4),0 6px 20px rgba(0,0,0,.35);
  }
}
:root[data-theme="dark"]{
  --ground:#0C0F1A; --card:#151A2B; --raised:#1F2539;
  --ink:#E9EBF3; --muted:#9AA1BC; --faint:#949BB8;
  --line:#272D44; --line-strong:#666E90; --gold:#D9A94B; --gold-soft:#3A2E12;
  --late:#B49CF5; --late-soft:#291F46; --flag:#E29277; --flag-soft:#3A211A;
  --shadow:0 1px 2px rgba(0,0,0,.4),0 6px 20px rgba(0,0,0,.35);
}
html{-webkit-text-size-adjust:100%;color-scheme:light dark}
body{
  margin:0; background:var(--ground); color:var(--ink);
  font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
  font-size:16px; line-height:1.55; padding:0 0 4rem;
}
.wrap{max-width:46rem;margin:0 auto;padding:0 1rem}
h1,h2,h3{font-family:ui-serif,Georgia,"Iowan Old Style","Times New Roman",serif;
  text-wrap:balance;margin:0;font-weight:600}
h1{font-size:clamp(1.9rem,7vw,2.7rem);line-height:1.1;letter-spacing:-.02em}
.eyebrow{font-size:.72rem;letter-spacing:.16em;text-transform:uppercase;
  color:var(--gold);font-weight:600;margin:0 0 .6rem}
header{padding:2.5rem 0 1.25rem}
.lede{color:var(--muted);margin:.85rem 0 0;font-size:1.02rem;max-width:34rem}
.count{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;
  font-variant-numeric:tabular-nums;color:var(--ink);font-weight:600}

/* The run-level evidence banner. The alarm palette is reserved for genuine
   doubt: the caveat state and the unresolved note on a call-ahead card. */
.state{border-radius:.6rem;padding:.9rem 1rem;margin:1.5rem 0 0;font-size:.92rem;
  border:1px solid var(--line)}
.state p{margin:.4rem 0 0;color:var(--ink)}
.state.mixed{background:var(--gold-soft);border-color:var(--gold)}
.state.mixed strong{color:var(--ink)}
.state.none{background:var(--flag-soft);border-color:var(--flag)}
.state.none strong{color:var(--flag)}
.state.all{background:var(--raised);border-color:var(--line)}

.filters{position:sticky;top:0;z-index:5;background:var(--ground);
  padding:.9rem 0 .7rem;margin:1.6rem 0 0;border-bottom:1px solid var(--line)}
.filterrow{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center}
.filterrow+.filterrow{margin-top:.5rem}
.flabel{font-size:.7rem;letter-spacing:.12em;text-transform:uppercase;
  color:var(--faint);font-weight:600;margin-right:.15rem;min-width:4.2rem}
.chip{font:inherit;font-size:.83rem;padding:.3rem .7rem;border-radius:999px;
  border:1px solid var(--line-strong);background:var(--card);color:var(--muted);
  cursor:pointer;transition:background .12s,color .12s,border-color .12s}
.chip:hover{border-color:var(--gold);color:var(--ink)}
.chip[aria-pressed="true"]{background:var(--ink);color:var(--ground);
  border-color:var(--ink)}
.chip.late[aria-pressed="true"]{background:var(--late);border-color:var(--late);
  color:var(--card)}
.chip:focus-visible,a:focus-visible,summary:focus-visible{
  outline:2px solid var(--gold);outline-offset:2px}

.tally{font-size:.8rem;color:var(--faint);margin:.9rem 0 0;
  font-variant-numeric:tabular-nums}
.group{margin:1.6rem 0 0}
.group[hidden]{display:none}
.ghead{margin:0 0 .2rem}
.gtitle{font-size:1.05rem;letter-spacing:.01em}
.gsub{font-size:.8rem;color:var(--muted);margin:.15rem 0 0;max-width:34rem}
.gempty{font-size:.8rem;color:var(--faint);margin:.7rem 0 0;font-style:italic}
.cards{display:flex;flex-direction:column;gap:1rem;margin:1rem 0 0}
.card{background:var(--card);border:1px solid var(--line);border-radius:.75rem;
  padding:1.1rem;box-shadow:var(--shadow);scroll-margin-top:var(--stick)}
.card[hidden]{display:none}
.chead{display:flex;justify-content:space-between;align-items:baseline;gap:.75rem}
.cname{font-family:ui-serif,Georgia,"Times New Roman",serif;font-size:1.3rem;
  font-weight:600;line-height:1.2}
.price{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:.85rem;
  color:var(--gold);white-space:nowrap;letter-spacing:.03em}
.meta{color:var(--faint);font-size:.82rem;margin:.2rem 0 0}
.badge{display:inline-block;font-size:.68rem;letter-spacing:.09em;
  text-transform:uppercase;font-weight:700;padding:.15rem .45rem;
  border-radius:.3rem;background:var(--late-soft);color:var(--late);
  margin-left:.4rem;vertical-align:.08em}
/* Both confidences are badged. Badging only the doubtful ones would make
   absence-of-warning the signal for confirmed, which is the inference this
   whole guide is built to avoid. */
.badge.conf{background:transparent;color:var(--muted);
  border:1px solid var(--line-strong)}
.badge.call{background:var(--flag);color:var(--card)}

/* The time axis: 4pm to midnight, so you see at a glance which rooms are
   early-evening and which are genuinely late. The day sits in its own gutter
   column rather than on top of the bar, where an early window would bury it. */
.axis{margin:1rem 0 .2rem}
.ticks{position:relative;height:1rem;font-family:ui-monospace,Menlo,monospace;
  font-size:.62rem;color:var(--faint);margin-left:2.6rem}
.tick{position:absolute;transform:translateX(-50%);white-space:nowrap}
.track{display:grid;grid-template-columns:2.6rem 1fr;align-items:center;
  margin:.1rem 0}
.track+.track{margin-top:.28rem}
.rail{position:relative;height:1.55rem;background:var(--raised);
  border-radius:.28rem;overflow:hidden}
.bar{position:absolute;top:0;bottom:0;background:var(--gold);
  border-radius:.28rem;display:flex;align-items:center;justify-content:center;
  overflow:hidden}
.bar.islate{background:var(--late)}
.bar.spills{border-top-right-radius:0;border-bottom-right-radius:0}
.daytag{font-family:ui-monospace,Menlo,monospace;font-size:.66rem;
  font-weight:700;color:var(--muted);letter-spacing:.06em}
.wlabel{font-family:ui-monospace,Menlo,monospace;font-size:.68rem;font-weight:600;
  color:var(--card);white-space:nowrap;padding:0 .3rem;
  min-width:0;overflow:hidden;text-overflow:ellipsis}
.axisnote{font-size:.68rem;color:var(--faint);margin:.35rem 0 0;
  font-family:ui-monospace,Menlo,monospace}
@media (max-width:34rem){.wlabel{display:none}}

.summary{margin:.9rem 0 0;font-size:.95rem}
/* A call-ahead card states its doubt above the fold, never behind a click:
   people read cards and skip disclosures. */
.doubt{background:var(--flag-soft);border-left:3px solid var(--flag);
  padding:.55rem .7rem;border-radius:.25rem;margin:.75rem 0 0;font-size:.86rem}
.doubt>p{margin:0}
.doubt details{margin:.4rem 0 0;border:0;padding:0}
.doubt summary{font-size:.78rem}
.facts{display:flex;flex-wrap:wrap;gap:.3rem;margin:.75rem 0 0;padding:0;list-style:none}
.facts li{font-size:.74rem;color:var(--muted);background:var(--raised);
  padding:.16rem .5rem;border-radius:.3rem}
.solo{margin:.75rem 0 0;font-size:.84rem;color:var(--muted)}
.solo b{color:var(--gold);font-family:ui-monospace,Menlo,monospace}
details{margin:.8rem 0 0;border-top:1px solid var(--line);padding-top:.7rem}
summary{cursor:pointer;font-size:.8rem;color:var(--muted);font-weight:600;
  scroll-margin-top:var(--stick)}
summary::marker{color:var(--faint)}
details p{font-size:.86rem;color:var(--muted);margin:.6rem 0 0}
.vnote{background:var(--raised);border-left:3px solid var(--line-strong);
  padding:.55rem .7rem;border-radius:.25rem}
.links{margin:.7rem 0 0;font-size:.76rem;color:var(--faint);
  display:flex;flex-wrap:wrap;gap:.5rem}
.links a{scroll-margin-top:var(--stick)}
a{color:var(--gold)}
.empty{text-align:center;color:var(--muted);padding:2.5rem 1rem;
  border:1px dashed var(--line);border-radius:.75rem;margin-top:1rem}
.empty[hidden]{display:none}
footer{margin:3rem 0 0;padding-top:1.4rem;border-top:1px solid var(--line);
  font-size:.8rem;color:var(--faint)}
footer h2{font-size:1rem;margin:0 0 .5rem;color:var(--ink)}
footer p{margin:.5rem 0 0}
.dropped{columns:2;column-gap:1.2rem;font-size:.74rem;margin:.6rem 0 0;
  padding:0;list-style:none}
.dropped li{break-inside:avoid;margin:0 0 .18rem}
@media (max-width:30rem){.dropped{columns:1}.flabel{min-width:100%}}
@media (prefers-reduced-motion:reduce){*{transition:none!important;
  animation-duration:.01ms!important;scroll-behavior:auto!important}}
"""

JS = """
const state={days:new Set(),hoods:new Set(),late:false};
const cards=[...document.querySelectorAll('.card')];
const groups=[...document.querySelectorAll('.group')];
const tally=document.getElementById('tally');
const empty=document.getElementById('empty');

function apply(){
  let shown=0;
  for(const card of cards){
    const days=card.dataset.days.split(' ');
    const okDay=!state.days.size||days.some(d=>state.days.has(d));
    const okHood=!state.hoods.size||state.hoods.has(card.dataset.hood);
    const okLate=!state.late||card.dataset.late==='1';
    const show=okDay&&okHood&&okLate;
    card.hidden=!show;
    if(show)shown++;
  }
  for(const group of groups){
    const any=[...group.querySelectorAll('.card')].some(c=>!c.hidden);
    group.hidden=!any&&shown===0;
    const note=group.querySelector('.gempty');
    if(note)note.hidden=any;
  }
  empty.hidden=shown>0;
  const msg=shown===cards.length
    ?`Showing all ${cards.length} venues`
    :`Showing ${shown} of ${cards.length} venues`;
  if(tally.textContent!==msg)tally.textContent=msg;
}

for(const chip of document.querySelectorAll('.chip')){
  chip.addEventListener('click',()=>{
    const on=chip.getAttribute('aria-pressed')==='true';
    chip.setAttribute('aria-pressed',String(!on));
    const {kind,value}=chip.dataset;
    if(kind==='late'){state.late=!on;}
    else{const set=kind==='day'?state.days:state.hoods;
      on?set.delete(value):set.add(value);}
    apply();
  });
}
const bar=document.querySelector('.filters');
if(bar){const setStick=()=>document.documentElement.style.setProperty(
  '--stick',(bar.offsetHeight+16)+'px');setStick();
  addEventListener('resize',setStick);}
apply();
"""


def esc(text):
    return (str(text or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def render_card(venue):
    tracks = []
    notes = []
    for window in venue["windows"]:
        label = window["label"] + (" · late" if window["late"] else "")
        tracks.append(
            '<div class="track"><span class="daytag">%s</span>'
            '<div class="rail"><span class="bar%s%s" style="left:%s%%;width:%s%%">'
            '<span class="wlabel">%s</span></span></div></div>'
            % (esc(window["day"]),
               " islate" if window["late"] else "",
               " spills" if window["crosses"] else "",
               window["left"], window["width"], esc(window["label"])))
        notes.append("%s %s%s" % (window["day"], label,
                                  " (continues past midnight)" if window["crosses"] else ""))

    facts = "".join("<li>%s</li>" % esc(f) for f in venue["facts"])
    deals = "".join("<li>%s</li>" % esc(d) for d in venue["deals"])
    links = "".join(
        '<a href="%s">%s (%s)</a>' % (esc(link["url"]), esc(link["label"]), esc(link["claim"]))
        for link in venue["links"])

    badge_class, badge_text = CONF_BADGE[venue["confidence"]]
    badges = '<span class="badge %s">%s</span>' % (badge_class, esc(badge_text))
    if venue["late"]:
        badges += '<span class="badge">late</span>'

    # A confirmed venue's note is provenance and belongs inside the disclosure.
    # A call-ahead venue's note is the reason to phone, and belongs in front of
    # the reader before they decide to go.
    doubt, vnote = "", ""
    if venue["confidence"] == "likely":
        doubt = ('<div class="doubt"><p><strong>Call before you go.</strong> %s</p>'
                 '<details><summary>What exactly is unresolved</summary>'
                 '<p>%s</p></details></div>'
                 % (esc(venue["doubtLede"]), esc(venue["notes"])))
        summary_text = "%s &mdash; the room, the deal and the sources" % esc(venue["name"])
    else:
        if venue["notes"]:
            vnote = ('<p class="vnote"><strong>How this was checked:</strong> %s</p>'
                     % esc(venue["notes"]))
        summary_text = "%s &mdash; the room, and how the hours were checked" % esc(venue["name"])

    return """
<article class="card" id="%(id)s" aria-labelledby="v-%(id)s" data-days="%(days)s"
  data-hood="%(hoodKey)s" data-late="%(lateflag)s">
  <div class="chead">
    <div>
      <h3 class="cname" id="v-%(id)s">%(name)s%(badges)s</h3>
      <p class="meta">%(hood)s &middot; %(cuisine)s &middot; %(address)s</p>
    </div>
    <span class="price">%(price)s</span>
  </div>
  <div class="axis">
    <div class="ticks" aria-hidden="true">%(ticks)s</div>
    %(tracks)s
    <p class="axisnote">%(axisnote)s</p>
  </div>
  <p class="summary">%(summary)s</p>
  %(doubt)s
  <ul class="facts">%(facts)s</ul>
  <p class="solo">Solo at the bar <b>%(solo)d/%(soloMax)d</b> &mdash; %(soloNote)s</p>
  <details>
    <summary>%(summaryText)s</summary>
    <p>%(room)s</p>
    %(dealsblock)s
    %(vnote)s
    <div class="links">%(links)s<span>checked %(verified)s</span></div>
  </details>
</article>""" % {
        "days": " ".join(venue["days"]),
        "hoodKey": esc(venue["hoodKey"]),
        "lateflag": "1" if venue["late"] else "0",
        "id": esc(venue["id"]),
        "name": esc(venue["name"]),
        "badges": badges,
        "hood": esc(venue["hood"]), "cuisine": esc(venue["cuisine"]),
        "address": esc(venue["address"]), "price": esc(venue["price"]),
        "ticks": "".join(
            '<span class="tick" style="left:%s%%">%s</span>'
            % (axis_position(h * 60), rules.format_time("%02d:00" % (h % 24)))
            for h in range(AXIS_START // 60, AXIS_END // 60, 2)),
        "tracks": "".join(tracks),
        "axisnote": esc("; ".join(notes)),
        "summary": esc(venue["summary"]), "facts": facts,
        "doubt": doubt, "vnote": vnote,
        "solo": venue["solo"], "soloMax": rules.SOLO_RATING_MAX,
        "soloNote": esc(venue["soloNote"]),
        "room": esc(venue["room"]),
        "dealsblock": ('<ul class="facts">%s</ul>' % deals) if deals else "",
        "summaryText": summary_text,
        "links": links,
        "verified": esc(venue["verified"]),
    }


def agree(count, singular, plural):
    return singular if count == 1 else plural


def render_state(venues, verified, likely):
    """The one claim on the page about the dataset as a whole. Three branches,
    so the page reverts to the honest caveat if a future run confirms nothing."""
    if verified and likely:
        return ("""<div class="state mixed">
    <strong><span class="count">%d</span> of these <span class="count">%d</span> %s confirmed.</strong>
    <p>%s hours were read off a page we opened ourselves and stored with the wording
    %s came from. The other <span class="count">%d</span> %s marked
    <em>call ahead</em>: %s look right, but something could not be pinned down, and each
    one says on its card exactly what.</p>
  </div>""" % (len(verified), len(venues), agree(len(verified), "is", "are"),
                agree(len(verified), "Its", "Their"),
                agree(len(verified), "it", "they"),
                len(likely), agree(len(likely), "is", "are"),
                agree(len(likely), "it does", "they")))
    if verified:
        if len(venues) == 1:
            headline = "The one venue here is confirmed."
        else:
            headline = ('All <span class="count">%d</span> are confirmed.' % len(venues))
        return ("""<div class="state all">
    <strong>%s</strong>
    <p>Every set of hours here was read off a page we opened ourselves and stored with the
    wording it came from. Times still change without notice, so the source link on each
    card is the thing to check.</p>
  </div>""" % headline)

    # Nothing is confirmed. What may be said about *why* is not the same
    # question: a venue can be "likely" because nobody could open its page, or
    # because a page was opened and did not settle the times. Derive it, rather
    # than repeating the first run's environment as though it were permanent.
    if venues and all(not v["tierA"] for v in venues):
        detail = ("""No restaurant website could be opened directly during this research, so every
    entry is each venue&rsquo;s own published wording as returned by a search index &mdash;
    real, but of unknown age. Phone the bar before you make the trip. Each card says
    exactly what is unresolved about it.""")
    else:
        detail = ("""Every entry here is marked <em>call ahead</em>: either the venue&rsquo;s own page
    could not be opened, or one was opened and does not settle the times. Phone the bar
    before you make the trip. Each card says which it is.""")
    return """<div class="state none">
    <strong>None of this is confirmed yet.</strong>
    <p>%s</p>
  </div>""" % detail


def render_group(group, venues):
    cards = "".join(render_card(v) for v in venues)
    head = ('<div class="ghead"><h2 class="gtitle">%s</h2>'
            '<p class="gsub">%s</p></div>'
            % (esc(group["title"]), esc(group["sub"])))
    return ('<section class="group" id="%s">%s<p class="gempty" hidden>'
            'Nothing in this group matches those filters.</p>'
            '<div class="cards">%s</div></section>'
            % (esc(group["id"]), head, cards))


def build_html(payload, rejected):
    venues = [build_venue(v) for v in payload["venues"]]
    # Widest weekend coverage first, then easiest to walk into alone.
    venues.sort(key=lambda v: (-len(v["days"]), -v["solo"], v["name"]))

    verified = [v for v in venues if v["confidence"] == "verified"]
    likely = [v for v in venues if v["confidence"] == "likely"]
    buckets = {"verified": verified, "likely": likely}
    populated = [g for g in GROUPS if buckets[g["key"]]]

    hoods = []
    for venue in venues:
        if (venue["hoodKey"], venue["hood"]) not in hoods:
            hoods.append((venue["hoodKey"], venue["hood"]))

    weekend = sorted({d for v in venues for d in v["days"]},
                     key=rules.DAY_ORDER.__getitem__)
    day_chips = "".join(
        '<button class="chip" type="button" aria-pressed="false" data-kind="day" '
        'data-value="%s">%s</button>' % (d, rules.DAY_LABELS[d]) for d in weekend)
    hood_chips = "".join(
        '<button class="chip" type="button" aria-pressed="false" data-kind="hood" '
        'data-value="%s">%s</button>' % (esc(k), esc(label)) for k, label in hoods)

    # Counts, every one of them derived. A literal here is how the page came to
    # claim "Eight are simply gone" over twelve closures.
    pool = len(venues) + len(rejected)
    untested = sum(1 for e in rejected
                   if e["rejection_reason"] == "unverifiable_source")
    substantive = len(rejected) - untested
    closed = sum(1 for e in rejected
                 if e["rejection_reason"] == "permanently_closed")
    reason_counts = collections.Counter(e["rejection_reason"] for e in rejected)
    # An empty rejected list is legal and must not take the build down with it.
    top_reason, top_n = (reason_counts.most_common(1)[0]
                         if reason_counts else (None, 0))

    # rejected.json is grouped by reason, so a plain [:cap] slice returned only
    # the first bucket and the "closed" label never once rendered.
    matching = [e for e in rejected if e["rejection_reason"] in REASON_LABELS]
    share = max(1, DROPPED_LIST_CAP // len(REASON_LABELS))
    picked = []
    for reason in REASON_LABELS:
        picked += sorted((e for e in matching if e["rejection_reason"] == reason),
                         key=lambda e: e["name"])[:share]
    picked = sorted(picked, key=lambda e: e["name"])[:DROPPED_LIST_CAP]
    dropped = "".join(
        "<li><b>%s</b> &mdash; %s</li>"
        % (esc(e["name"]), REASON_LABELS[e["rejection_reason"]]) for e in picked)
    remainder = len(matching) - len(picked)
    if remainder > 0:
        dropped += ("<li>&hellip;and %d more in <code>data/rejected.json</code></li>"
                    % remainder)

    footer = ""
    if rejected:
        footer = ("""
  <h2>What got dropped, and why</h2>
  <p>The filter removed <span class="count">%d</span> venues, and a further
  <span class="count">%d</span> could not be checked at all. The most common
  reason is a window that ends at or before %s &mdash; the Austin house style, and
  useless for a weekend evening &mdash; at <span class="count">%d</span> of
  <span class="count">%d</span>. <span class="count">%d</span> are simply
  gone, including everything inside the South Congress Hotel, which shut for a year of
  renovation.</p>
  <ul class="dropped">%s</ul>"""
                  % (substantive, untested,
                     rules.format_time("%02d:00" % (rules.EVENING_CUTOFF_MIN // 60)),
                     top_n, len(rejected), closed, dropped))

    cutoff = rules.format_time("%02d:00" % (rules.EVENING_CUTOFF_MIN // 60))
    late_from = rules.format_time("%02d:00" % (rules.LATE_NIGHT_START_MIN // 60))
    initial_tally = "Showing all %d venues" % len(venues)

    # The head is always rendered. Omitting it in the single-group case saved a
    # redundant label at the cost of skipping a heading level, h1 straight to h3.
    groups_html = "".join(render_group(g, buckets[g["key"]]) for g in populated)

    return """<title>After Six Austin</title>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="description" content="%(description)s">
<style>%(css)s</style>
<div class="wrap" lang="en">
<header>
  <p class="eyebrow">%(weekendwords)s</p>
  <h1>Happy hours still running after six</h1>
  <p class="lede">Most Austin happy hours are Monday to Thursday and finished by %(cutoff)s.
  These <span class="count">%(n)d</span> are upscale rooms whose window is still open on a
  weekend evening &mdash; screened out of <span class="count">%(pool)d</span> venues.</p>
  %(state)s
</header>

<div class="filters">
  <div class="filterrow" role="group" aria-labelledby="f-night">
    <span class="flabel" id="f-night">Night</span>%(daychips)s</div>
  <div class="filterrow" role="group" aria-labelledby="f-area">
    <span class="flabel" id="f-area">Area</span>%(hoodchips)s</div>
  <div class="filterrow" role="group" aria-labelledby="f-when">
    <span class="flabel" id="f-when">When</span>
    <button class="chip late" type="button" aria-pressed="false" data-kind="late"
      data-value="1">Late only (%(latefrom)s+)</button></div>
</div>
<noscript><style>.filters{display:none}.tally{display:none}</style></noscript>
<p class="tally" id="tally" role="status" aria-live="polite" aria-atomic="true">%(tally)s</p>

<main>%(groups)s
<p class="empty" id="empty" hidden>Nothing matches those filters. Try clearing a night or an area.</p>
</main>

<footer>%(footer)s
  <p>Full reasoning for every inclusion and exclusion, with sources, is in the
  repository alongside the data this page is built from.</p>
</footer>
</div>
<script>%(js)s</script>
""" % {
        "css": CSS, "js": JS,
        "n": len(venues), "pool": pool, "footer": footer,
        "cutoff": cutoff, "latefrom": late_from,
        "weekendwords": " &middot; ".join(
            rules.DAY_NAMES[d] for d in rules.weekend_days_in_order()),
        "description": esc(
            "%d upscale Austin happy hours still running on a Friday, Saturday or Sunday "
            "evening - %d confirmed against a page we opened, %d to call ahead."
            % (len(venues), len(verified), len(likely))),
        "state": render_state(venues, verified, likely),
        "daychips": day_chips, "hoodchips": hood_chips,
        "tally": initial_tally,
        "groups": groups_html,
        "dropped": dropped,
    }


def main():
    check = "--check" in sys.argv[1:]
    with open(VENUES_PATH, encoding="utf-8") as handle:
        payload = json.load(handle)
    with open(REJECTED_PATH, encoding="utf-8") as handle:
        rejected = json.load(handle)["rejected"]

    html = build_html(payload, rejected)

    if check:
        existing = ""
        if os.path.exists(OUT_PATH):
            with open(OUT_PATH, encoding="utf-8") as handle:
                existing = handle.read()
        if existing != html:
            print("site/index.html is out of date. Run: python3 scripts/build_page.py")
            return 1
        print("site/index.html is up to date.")
        return 0

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as handle:
        handle.write(html)
    print("Wrote %s (%d venues, %.0f KB)"
          % (OUT_PATH, len(payload["venues"]), len(html) / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
