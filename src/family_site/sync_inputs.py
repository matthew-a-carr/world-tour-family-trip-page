"""Copy the page inputs the Claude nightly job owns from the project folder into familymap/ (run by the nightly job).

    uv run sync-inputs            # everything below (nightly family page job)
    uv run sync-inputs --route    # only the sanitised route.json (6:41 brief, right after it rebuilds route.json)

Copies places.json, captions.json, i18n.json and geo.json as they are; writes days.json
(day names from the day-by-day plan, people's names removed: family_site.job.days) and route.json SANITISED:
each stop keeps only key, leg, place, firm, the transport emoji of 'how' (no numbers, times or text) and its days up
to tomorrow; later stops keep only their month, and later days aren't in days.json (security review, 24 Dec 2026).
template.html is NOT copied: since 10 Dec (artifact retired) familymap/template.html in the repo is the master.
The photo list is NOT copied: GitHub Actions owns familymap/photos.json and trail.json (uv run ingest).

Transport (11 Dec, Matt: "make sure it automatically picks this up"): the map's mode comes from the emoji at the
start of the route's "Getting there". Other emoji for the same thing (🚍 🚄 🚕 🛺 🛵 🚢 ...) are mapped to the
page's own, and a "Getting there" with no emoji at all falls back to words (bus, coach, train, flight, ferry ...).
A dated stop with text but no mode found is printed as "MODE?" so the job can report it.

Booked journeys: the project's route.json gives the booked way to a stop (`journey`, from the booking records). Here it
becomes `booked` on a stop whose beds aren't booked yet, so the map draws it, and `hops` when we change on the way.
"""

import datetime as dt
import json
import re
import shutil
import sys
from itertools import pairwise

from family_site.fm.build import MODES
from family_site.job import days as job_days
from family_site.paths import DATA, FAMILY_MAP

COPY = ("places.json", "captions.json", "i18n.json", "geo.json")
OPTIONAL = ("potd.json",)  # photo of the day, picked by the nightly job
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


TRANSIT = ("Night train", "Night bus")
HOW = {"flight": "✈", "train": "🚆", "bus": "🚌", "van": "🚐", "car": "🚗", "boat": "⛴"}  # a booking's mode -> MODES


def _words(text: str) -> str:
    return " " + " ".join(re.findall(r"\w+", text.casefold())) + " "


def hops(stops: list[dict], i: int) -> list[dict]:
    """The booked way to stop `i` when we change on it: [{how, to}], each `to` the key of a stop on the route, so no
    other name ever gets out. Empty for one journey, or when a change is somewhere the route never stops (the map then
    draws the whole way as one)."""
    journey, out = stops[i].get("journey") or [], []
    before = stops[i - 1]["place"] if i else ""
    for a, b in pairwise(journey):
        ends = [_words(a["to"]), _words(b["from"])]
        at = [s for s in (*reversed(stops[:i]), *stops[i + 1 :]) if s["place"] not in TRANSIT
              and any(_words(re.sub(r"\(.*?\)", " ", s["place"])) in e for e in ends)]  # fmt: skip
        if not at or a["mode"] not in HOW:
            return []
        if at[0]["place"] == before:  # a ride to the station or airport of the town we leave
            out = []
        else:
            out.append({"how": HOW[a["mode"]], "to": at[0]["key"]})
    if not out or journey[-1]["mode"] not in HOW:
        return []
    return [*out, {"how": HOW[journey[-1]["mode"]], "to": stops[i]["key"]}]


MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def cut_day(now: dt.datetime | None = None) -> str:
    """The last day whose exact dates may be public: tomorrow, Vietnam time (Matt 24 Dec, security review). Tomorrow,
    not today, so the 00:05 rebuild and the next day's album syncs still know where we are without a nightly run."""
    now = now or dt.datetime.now(dt.UTC)
    return ((now + dt.timedelta(hours=7)).date() + dt.timedelta(days=1)).isoformat()


def sanitise_route(route: dict, cut: str | None = None) -> dict:
    """Each stop keeps only key, leg, place, firm and the transport emoji of 'how', plus its days up to `cut`:
    - a stop that starts after `cut` keeps only its month (`m`), never its days;
    - a stop that runs past `cut` keeps `last` = `cut` and `cont: true` (the day we leave isn't public yet);
    - `booked` marks a stop we have a ticket to but not every bed yet, `hops` the changes on a booked way there;
    - night trains and buses get keys of their own ("night-train-2"), as the plan's keys name train numbers.
    Safe to run on its own output."""
    cut = cut or cut_day()
    stops, n = [], {}
    for i, s in enumerate(route["stops"]):
        how = transport(s.get("how") or "")
        if s.get("how") and not how:
            print(f"MODE? {s['key']}: no transport emoji or word in 'Getting there'", file=sys.stderr)
        key = s["key"]
        if s["place"] in TRANSIT:
            kind = re.sub(r"[^a-z]+", "-", s["place"].lower())
            n[kind] = n.get(kind, 0) + 1
            key = f"{kind}-{n[kind]}"
        out = {"key": key} | {k: s[k] for k in ("leg", "place", "firm")} | {"how": how}
        if s["firm"] == "planned" and (s.get("journey") or s.get("booked")):
            out["booked"] = True
        if way := hops(route["stops"], i) or s.get("hops"):
            out["hops"] = way
        first = s.get("first")
        if not first or first > cut:
            out["m"] = (first or s["m"])[:7]
        else:
            out["first"], out["last"] = first, min(s["last"], cut)
            if s["last"] >= cut or s.get("cont"):  # last night tomorrow: the day we leave is after tomorrow
                out["cont"] = True
        stops.append(out)
    return {"stops": stops}


_MON = (
    r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|(?-i:May|MAY)|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?"
    r"|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
)
_ISO = re.compile(r"(?<!\d)(20\d\d)[-/.]([01]\d)[-/.]([0-3]\d)(?!\d)")
_DM = re.compile(
    r"(?<![\d.])([0-3]?\d)(?:st|nd|rd|th)?[ \t]+" + _MON + r"\.?(?![a-z])(?:,?[ \t]+(20\d\d)(?!\d))?", re.I
)
_MD = re.compile(
    r"(?<![a-z])" + _MON + r"\.?[ \t]+([0-3]?\d)(?:st|nd|rd|th)?(?![\d:])(?:,?[ \t]+(20\d\d)(?!\d))?", re.I
)


def days_named(text: str, today: dt.date | None = None, yearless: bool = True) -> set[str]:
    """Every day named in some text, as YYYY-MM-DD: "2099-01-12" (also with / or . and in timestamps), "12 Jan 2099",
    "Jan 12, 2099", and, with `yearless`, a day and month with no year (taken as the nearest such day to today).
    "May" counts only with a capital, so the verb doesn't."""
    today = today or (dt.datetime.now(dt.UTC) + dt.timedelta(hours=7)).date()
    out = {f"{y}-{m}-{d}" for y, m, d in _ISO.findall(text)}
    named = [(d, mo, y) for d, mo, y in _DM.findall(text)] + [(d, mo, y) for mo, d, y in _MD.findall(text)]
    for d, mo, y in named:
        m, d = MONTHS.index(mo[:3].lower()) + 1, int(d)
        if not 1 <= d <= 31:
            continue
        if not y and not yearless:
            continue
        if not y:
            y = min((today.year - 1, today.year, today.year + 1), key=lambda Y: abs(dt.date(Y, m, min(d, 28)) - today))
        out.add(f"{int(y):04d}-{m:02d}-{d:02d}")
    return out


def dated_ahead(text: str, cut: str | None = None, yearless: bool = True, today: dt.date | None = None) -> list[str]:
    """Days after `cut` (default: tomorrow, Vietnam time) named in some text: what must never be public. Years from
    2090 on are made up (tests use them) and don't count. Pass yearless=False for text that stays put, such as files:
    an old "Matt, 9 Dec" there would turn into next December's date once the year moves on."""
    cut = cut or cut_day()
    return sorted(d for d in days_named(text, today, yearless) if cut < d < "2090")


def days(cut: str | None = None) -> dict:
    """Day names up to `cut` (tomorrow): the plan's later days stay in the Claude project."""
    cut = cut or cut_day()
    return dict(sorted((d, e) for d, e in job_days.load().items() if d <= cut))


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
