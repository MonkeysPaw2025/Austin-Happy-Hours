#!/usr/bin/env python3
"""Render site/index.html from data/venues.json. Standard library only.

Same discipline as generate_guide.py: the page is generated, so it cannot drift
from the data. Self-contained output -- no external CSS, fonts or scripts --
because the publishing target blocks every external host.

    python3 scripts/build_page.py
"""

import json
import os
import sys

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


def axis_position(minutes):
    return max(0.0, min(100.0, (minutes - AXIS_START) / (AXIS_END - AXIS_START) * 100))


def build_venue(venue):
    """Flatten a venue into exactly what the page needs, computed here rather
    than in the browser so the client script stays trivial."""
    windows = []
    for window in rules.sort_windows(rules.qualifying_windows(venue)):
        start = rules.to_minutes(window["start"])
        end = rules.to_minutes(window["end"])
        if end < start:            # crosses midnight; clamp to the axis end
            end = AXIS_END
        windows.append({
            "day": rules.DAY_LABELS[window["day"]],
            "key": window["day"],
            "label": rules.format_window(window),
            "left": round(axis_position(start), 2),
            "width": round(axis_position(end) - axis_position(start), 2),
            "late": rules.is_late_night(window),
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
        "anchor": venue.get("anchor_similarity", 0),
        "unresolved": venue.get("verification_notes", ""),
        "website": venue.get("website", ""),
        "sources": [{"url": s["url"], "claim": s.get("claim", "source")}
                    for s in venue.get("sources", []) if s.get("url")],
        "verified": venue.get("last_verified", ""),
        "confidence": venue.get("confidence", "likely"),
    }


CSS = """
*,*::before,*::after{box-sizing:border-box}
/* Light palette is the complete set; dark redefines only these tokens, in both
   the un-stamped prefers-color-scheme state and the explicitly stamped one. */
:root{
  --ground:#EFF0F5; --card:#FFFFFF; --raised:#E4E6EF;
  --ink:#161A28; --muted:#5D6480; --faint:#8E94AC;
  --line:#D5D8E4; --gold:#8A6516; --gold-soft:#EFE2C4;
  --late:#5B3FA8; --late-soft:#E7E0F7; --flag:#9A4A32; --flag-soft:#F6E3DD;
  --shadow:0 1px 2px rgba(22,26,40,.06),0 4px 14px rgba(22,26,40,.05);
}
@media (prefers-color-scheme:dark){
  :root:not([data-theme="light"]){
    --ground:#0C0F1A; --card:#151A2B; --raised:#1F2539;
    --ink:#E9EBF3; --muted:#9AA1BC; --faint:#6C7391;
    --line:#272D44; --gold:#D9A94B; --gold-soft:#3A2E12;
    --late:#B49CF5; --late-soft:#291F46; --flag:#E29277; --flag-soft:#3A211A;
    --shadow:0 1px 2px rgba(0,0,0,.4),0 6px 20px rgba(0,0,0,.35);
  }
}
:root[data-theme="dark"]{
  --ground:#0C0F1A; --card:#151A2B; --raised:#1F2539;
  --ink:#E9EBF3; --muted:#9AA1BC; --faint:#6C7391;
  --line:#272D44; --gold:#D9A94B; --gold-soft:#3A2E12;
  --late:#B49CF5; --late-soft:#291F46; --flag:#E29277; --flag-soft:#3A211A;
  --shadow:0 1px 2px rgba(0,0,0,.4),0 6px 20px rgba(0,0,0,.35);
}
html{-webkit-text-size-adjust:100%}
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

/* The one loud thing on the page: nothing here is confirmed. */
.flag{background:var(--flag-soft);border:1px solid var(--flag);
  border-radius:.6rem;padding:.9rem 1rem;margin:1.5rem 0 0;font-size:.92rem}
.flag strong{color:var(--flag)}
.flag p{margin:.4rem 0 0;color:var(--ink)}

.filters{position:sticky;top:0;z-index:5;background:var(--ground);
  padding:.9rem 0 .7rem;margin:1.6rem 0 0;border-bottom:1px solid var(--line)}
.filterrow{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center}
.filterrow+.filterrow{margin-top:.5rem}
.flabel{font-size:.7rem;letter-spacing:.12em;text-transform:uppercase;
  color:var(--faint);font-weight:600;margin-right:.15rem;min-width:4.2rem}
.chip{font:inherit;font-size:.83rem;padding:.3rem .7rem;border-radius:999px;
  border:1px solid var(--line);background:var(--card);color:var(--muted);
  cursor:pointer;transition:background .12s,color .12s,border-color .12s}
.chip:hover{border-color:var(--gold);color:var(--ink)}
.chip[aria-pressed="true"]{background:var(--ink);color:var(--ground);
  border-color:var(--ink)}
.chip.late[aria-pressed="true"]{background:var(--late);border-color:var(--late);
  color:var(--card)}
.chip:focus-visible,a:focus-visible{outline:2px solid var(--gold);outline-offset:2px}

.tally{font-size:.8rem;color:var(--faint);margin:.9rem 0 0;
  font-variant-numeric:tabular-nums}
.cards{display:flex;flex-direction:column;gap:1rem;margin:1rem 0 0}
.card{background:var(--card);border:1px solid var(--line);border-radius:.75rem;
  padding:1.1rem;box-shadow:var(--shadow)}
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

/* The time axis: 4pm to midnight, so you see at a glance which rooms are
   early-evening and which are genuinely late. */
.axis{margin:1rem 0 .2rem}
.ticks{position:relative;height:1rem;font-family:ui-monospace,Menlo,monospace;
  font-size:.62rem;color:var(--faint)}
.tick{position:absolute;transform:translateX(-50%);white-space:nowrap}
.track{position:relative;height:1.55rem;margin:.1rem 0;
  background:var(--raised);border-radius:.28rem;overflow:hidden}
.track+.track{margin-top:.28rem}
.bar{position:absolute;top:0;bottom:0;background:var(--gold);
  border-radius:.28rem;display:flex;align-items:center;justify-content:center}
.bar.islate{background:var(--late)}
.daytag{position:absolute;left:.4rem;top:0;bottom:0;display:flex;
  align-items:center;font-family:ui-monospace,Menlo,monospace;font-size:.66rem;
  font-weight:700;color:var(--faint);letter-spacing:.06em;z-index:1}
.wlabel{font-family:ui-monospace,Menlo,monospace;font-size:.68rem;font-weight:600;
  color:var(--card);white-space:nowrap;padding:0 .3rem}
.axisnote{font-size:.68rem;color:var(--faint);margin:.35rem 0 0;
  font-family:ui-monospace,Menlo,monospace}

.summary{margin:.9rem 0 0;font-size:.95rem}
.facts{display:flex;flex-wrap:wrap;gap:.3rem;margin:.75rem 0 0;padding:0;list-style:none}
.facts li{font-size:.74rem;color:var(--muted);background:var(--raised);
  padding:.16rem .5rem;border-radius:.3rem}
.solo{margin:.75rem 0 0;font-size:.84rem;color:var(--muted)}
.solo b{color:var(--gold);font-family:ui-monospace,Menlo,monospace}
details{margin:.8rem 0 0;border-top:1px solid var(--line);padding-top:.7rem}
summary{cursor:pointer;font-size:.8rem;color:var(--muted);font-weight:600}
summary::marker{color:var(--faint)}
details p{font-size:.86rem;color:var(--muted);margin:.6rem 0 0}
.unres{background:var(--flag-soft);border-left:3px solid var(--flag);
  padding:.55rem .7rem;border-radius:.25rem}
.links{margin:.7rem 0 0;font-size:.76rem;color:var(--faint);
  display:flex;flex-wrap:wrap;gap:.5rem}
a{color:var(--gold)}
.empty{text-align:center;color:var(--muted);padding:2.5rem 1rem;
  border:1px dashed var(--line);border-radius:.75rem;margin-top:1rem}
footer{margin:3rem 0 0;padding-top:1.4rem;border-top:1px solid var(--line);
  font-size:.8rem;color:var(--faint)}
footer h2{font-size:1rem;margin:0 0 .5rem;color:var(--ink)}
footer p{margin:.5rem 0 0}
.dropped{columns:2;column-gap:1.2rem;font-size:.74rem;margin:.6rem 0 0;
  padding:0;list-style:none}
.dropped li{break-inside:avoid;margin:0 0 .18rem}
@media (max-width:30rem){.dropped{columns:1}.flabel{min-width:100%}}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
"""

JS = """
const state={days:new Set(),hoods:new Set(),late:false};
const cards=[...document.querySelectorAll('.card')];
const tally=document.getElementById('tally');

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
  document.getElementById('empty').hidden=shown>0;
  tally.textContent=shown===cards.length
    ?`Showing all ${cards.length} venues`
    :`Showing ${shown} of ${cards.length} venues`;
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
apply();
"""


def esc(text):
    return (str(text or "").replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def render_card(venue):
    tracks = []
    for window in venue["windows"]:
        wide = window["width"] > 16
        label = ('<span class="wlabel">%s</span>' % esc(window["label"])) if wide else ""
        tracks.append(
            '<div class="track"><span class="daytag">%s</span>'
            '<div class="bar%s" style="left:%s%%;width:%s%%">%s</div></div>'
            % (esc(window["day"]), " islate" if window["late"] else "",
               window["left"], window["width"], label))
        if not wide:
            tracks[-1] = tracks[-1].replace(
                "</div></div>",
                '</div></div><p class="axisnote">%s %s</p>'
                % (esc(window["day"]), esc(window["label"])))

    facts = "".join("<li>%s</li>" % esc(f) for f in venue["facts"])
    links = "".join('<a href="%s">%s</a>' % (esc(s["url"]), esc(s["claim"]))
                    for s in venue["sources"])
    deals = "".join("<li>%s</li>" % esc(d) for d in venue["deals"] if d.strip())

    return """
<article class="card" data-days="%(days)s" data-hood="%(hoodKey)s" data-late="%(lateflag)s">
  <div class="chead">
    <div>
      <div class="cname">%(name)s%(badge)s</div>
      <p class="meta">%(hood)s &middot; %(cuisine)s &middot; %(address)s</p>
    </div>
    <span class="price">%(price)s</span>
  </div>
  <div class="axis">
    <div class="ticks">%(ticks)s</div>
    %(tracks)s
  </div>
  <p class="summary">%(summary)s</p>
  <ul class="facts">%(facts)s</ul>
  <p class="solo">Solo at the bar <b>%(solo)d/5</b> &mdash; %(soloNote)s</p>
  <details>
    <summary>The room, and what isn't confirmed</summary>
    <p>%(room)s</p>
    %(dealsblock)s
    <p class="unres"><strong>Unresolved:</strong> %(unresolved)s</p>
    <div class="links"><a href="%(website)s">Website</a>%(links)s
      <span>checked %(verified)s</span></div>
  </details>
</article>""" % {
        "days": " ".join(venue["days"]),
        "hoodKey": esc(venue["hoodKey"]),
        "lateflag": "1" if venue["late"] else "0",
        "name": esc(venue["name"]),
        "badge": '<span class="badge">late</span>' if venue["late"] else "",
        "hood": esc(venue["hood"]), "cuisine": esc(venue["cuisine"]),
        "address": esc(venue["address"]), "price": esc(venue["price"]),
        "ticks": "".join(
            '<span class="tick" style="left:%s%%">%s</span>'
            % (axis_position(h * 60), rules.format_time("%02d:00" % (h % 24)))
            for h in (16, 18, 20, 22)),
        "tracks": "".join(tracks),
        "summary": esc(venue["summary"]), "facts": facts,
        "solo": venue["solo"], "soloNote": esc(venue["soloNote"]),
        "room": esc(venue["room"]),
        "dealsblock": ('<ul class="facts">%s</ul>' % deals) if deals else "",
        "unresolved": esc(venue["unresolved"]),
        "website": esc(venue["website"]), "links": links,
        "verified": esc(venue["verified"]),
    }


def main():
    with open(VENUES_PATH, encoding="utf-8") as handle:
        payload = json.load(handle)
    with open(REJECTED_PATH, encoding="utf-8") as handle:
        rejected = json.load(handle)["rejected"]

    venues = [build_venue(v) for v in payload["venues"]]
    # Widest weekend coverage first, then easiest to walk into alone.
    venues.sort(key=lambda v: (-len(v["days"]), -v["solo"], v["name"]))

    hoods = []
    for venue in venues:
        if (venue["hoodKey"], venue["hood"]) not in hoods:
            hoods.append((venue["hoodKey"], venue["hood"]))

    day_chips = "".join(
        '<button class="chip" type="button" aria-pressed="false" data-kind="day" '
        'data-value="%s">%s</button>' % (d, rules.DAY_LABELS[d])
        for d in ("fri", "sat", "sun"))
    hood_chips = "".join(
        '<button class="chip" type="button" aria-pressed="false" data-kind="hood" '
        'data-value="%s">%s</button>' % (esc(k), esc(label)) for k, label in hoods)

    notable = [e for e in rejected
               if e["rejection_reason"] in ("permanently_closed", "afternoon_only")][:18]
    dropped = "".join(
        "<li><b>%s</b> &mdash; %s</li>"
        % (esc(e["name"]),
           "closed" if e["rejection_reason"] == "permanently_closed" else "ends too early")
        for e in notable)

    html = """<title>After Six Austin</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>%(css)s</style>
<div class="wrap">
<header>
  <p class="eyebrow">Friday &middot; Saturday &middot; Sunday</p>
  <h1>Happy hours still running after six</h1>
  <p class="lede">Most Austin happy hours are Monday to Thursday and finished by 6pm.
  These <span class="count">%(n)d</span> are upscale rooms whose window is still open on a
  weekend evening &mdash; screened out of <span class="count">%(screened)d</span> venues.</p>
  <div class="flag">
    <strong>None of this is confirmed yet.</strong>
    <p>No restaurant website could be opened directly during this research, so every
    entry is each venue&rsquo;s own published wording as returned by a search index &mdash;
    real, but of unknown age. Phone the bar before you make the trip. Each card says
    exactly what is unresolved about it.</p>
  </div>
</header>

<div class="filters">
  <div class="filterrow"><span class="flabel">Night</span>%(daychips)s
    <button class="chip late" type="button" aria-pressed="false" data-kind="late"
      data-value="1">Late only (9pm+)</button></div>
  <div class="filterrow"><span class="flabel">Area</span>%(hoodchips)s</div>
</div>
<p class="tally" id="tally"></p>

<main class="cards">%(cards)s</main>
<p class="empty" id="empty" hidden>Nothing matches those filters. Try clearing a night or an area.</p>

<footer>
  <h2>What got dropped, and why</h2>
  <p>The filter removed <span class="count">%(screened)d</span> venues. The most common
  reason by far is a window that ends at exactly 6:00pm &mdash; the Austin house style,
  and useless for a weekend evening. Eight are simply gone, including everything inside
  the South Congress Hotel, which shut for a year of renovation.</p>
  <ul class="dropped">%(dropped)s</ul>
  <p>Full reasoning for every inclusion and exclusion, with sources, is in the
  repository alongside the data this page is built from.</p>
</footer>
</div>
<script>%(js)s</script>
""" % {
        "css": CSS, "js": JS,
        "n": len(venues), "screened": len(rejected),
        "daychips": day_chips, "hoodchips": hood_chips,
        "cards": "".join(render_card(v) for v in venues),
        "dropped": dropped,
    }

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as handle:
        handle.write(html)
    print("Wrote %s (%d venues, %.0f KB)"
          % (OUT_PATH, len(venues), len(html) / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
