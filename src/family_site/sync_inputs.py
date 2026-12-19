"""Copy the page inputs the Claude nightly job owns from the project folder into familymap/ (run by the nightly job).

    uv run sync-inputs            # everything below (nightly family page job)
    uv run sync-inputs --route    # only the sanitised route.json (6:41 brief, right after it rebuilds route.json)

Copies places.json, captions.json, i18n.json and geo.json as they are; writes days.json
(day names from the day-by-day plan, people's names removed: family_site.job.days) and route.json SANITISED:
each stop keeps only key, leg, place, first, last, firm and the transport emoji of 'how' (no numbers, times or text).
template.html is NOT copied: since 10 Dec (artifact retired) familymap/template.html in the repo is the master.
The photo list is NOT copied: GitHub Actions owns familymap/photos.json and trail.json (uv run ingest).

Transport (11 Dec, Matt: "make sure it automatically picks this up"): the map's mode comes from the emoji at the
start of the Route tab's "Getting there". Other emoji for the same thing (🚍 🚄 🚕 🛺 🛵 🚢 ...) are mapped to the
page's own, and a "Getting there" with no emoji at all falls back to words (bus, coach, train, flight, ferry ...).
A dated stop with text but no mode found is printed as "MODE?" so the job can report it.
"""

import datetime as dt
import json
import re
import shutil
import sys

from family_site.fm.build import MODES
from family_site.job import days as job_days
from family_site.paths import DATA, FAMILY_MAP

COPY = ("places.json", "captions.json", "i18n.json", "geo.json")
OPTIONAL = ("potd.json",)  # photo of the day, picked by the nightly job (must show a person)
EMOJI = {e for e, _ in MODES}

# Other emoji people type for the same kind of journey -> the page's own emoji (MODES).
ALIASES = {
    "🚍": "🚌", "🚎": "🚌", "🛏": "🚌",  # oncoming bus, trolleybus, sleeper berth (sleeper bus)
    "🚄": "🚆", "🚅": "🚆", "🚈": "🚆", "🚂": "🚆", "🚃": "🚆", "🚞": "🚆", "🚝": "🚆", "🚇": "🚆",
    "🛫": "✈", "🛬": "✈", "🛩": "✈",
    "🚕": "🚗", "🚖": "🚗", "🚘": "🚗", "🛺": "🚗",  # taxi, Grab, tuk-tuk
    "🚢": "⛴", "🛳": "⛴", "⛵": "⛴", "🛶": "⛴", "🛥": "⛴",
    "🛵": "🏍", "🏍": "🏍",
}  # fmt: skip
ALL = sorted(EMOJI | set(ALIASES), key=len, reverse=True)

# Only used when 'how' has no transport emoji at all. Order of appearance in the text is kept.
WORDS = [
    (r"\b(fly|flies|flying|flight|plane)\b", "✈"),
    (r"\b(train|rail|railway)\b", "🚆"),
    (r"\b(bus|buses|coach)\b", "🚌"),
    (r"\b(van|minivan|minibus|shuttle)\b", "🚐"),
    (r"\b(car|taxi|grab|drive)\b", "🚗"),
    (r"\b(boat|ferry|cruise|speedboat)\b", "⛴"),
    (r"\b(motorbike|moped|scooter|easy riders?)\b", "🏍"),
]


def transport(how: str) -> str:
    """The page's transport emoji found in a Route 'how' text, in order (e.g. '⛴ ... then 🚌' -> '⛴🚌')."""
    how = how or ""
    found, i = [], 0
    while i < len(how):
        e = next((e for e in ALL if how.startswith(e, i)), None)
        if e:
            found.append(ALIASES.get(e, e))
            i += len(e)
        else:
            i += 1
    if not found:
        hits = sorted((m.start(), e) for rx, e in WORDS for m in re.finditer(rx, how, re.IGNORECASE))
        found = [e for _, e in hits]
    out = []
    for e in found:  # '🚌 ... 🚌' is one mode, not two journeys
        if not out or out[-1] != e:
            out.append(e)
    return "".join(out)


def sanitise_route(route: dict) -> dict:
    stops = []
    for s in route["stops"]:
        how = transport(s.get("how") or "")
        if s.get("how") and not how:
            print(f"MODE? {s['key']}: no transport emoji or word in 'Getting there'", file=sys.stderr)
        stops.append({k: s[k] for k in ("key", "leg", "place", "first", "last", "firm")} | {"how": how})
    return {"stops": stops}


def days() -> dict:
    return dict(sorted(job_days.load().items()))


def route_age_note(route: dict, now: dt.datetime | None = None) -> str:
    """`ROUTE STALE: …` when the project's route.json was last written more than 30 hours ago, else ""."""
    made = route.get("checked") or route.get("generated") or ""
    try:
        at = dt.datetime.strptime(made[:16], "%Y-%m-%d %H:%M").replace(tzinfo=dt.UTC)
    except ValueError:
        return f"ROUTE STALE: could not read route.json age ({made!r})"
    age = ((now or dt.datetime.now(dt.UTC)) - at).total_seconds() / 3600
    return f"ROUTE STALE: route.json is {age:.0f} h old (the morning job may have failed)" if age > 30 else ""


def write_json(name: str, obj) -> None:
    (DATA / name).write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def sync_route() -> None:
    route = json.loads((FAMILY_MAP.parent / "route" / "route.json").read_text(encoding="utf-8"))
    stale = route_age_note(route)
    if stale:
        print(stale)
    write_json("route.json", sanitise_route(route))


def main() -> None:
    DATA.mkdir(exist_ok=True)
    if "--route" in sys.argv[1:]:
        sync_route()
        print("familymap/ route synced: route.json")
        return
    for name in COPY:
        shutil.copy2(FAMILY_MAP / name, DATA / name)
    for name in OPTIONAL:
        if (FAMILY_MAP / name).exists():
            shutil.copy2(FAMILY_MAP / name, DATA / name)
    sync_route()
    write_json("days.json", days())
    print("familymap/ inputs synced:", ", ".join((*COPY, "route.json", "days.json")))


if __name__ == "__main__":
    main()
