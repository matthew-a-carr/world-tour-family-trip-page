"""Build site/index.html + site/geo.json from familymap/ (the page's master build).

    uv run build-site [--today YYYY-MM-DD] [--out DIR] [--template FILE]

Reads repo data only, so GitHub Actions can run it:
  familymap/route.json   stops (sanitised: no transport numbers or times; 'how' holds only transport emoji)
  familymap/places.json  public coordinates and one-liners      familymap/photos.json  photo list (NO exact GPS)
  familymap/days.json    day names     captions.json   i18n.json   template.html   geo.json   km-cache.json   trail.json

PRIVACY RULES (public page): never output hotels, bookings, money or transport numbers; a town is shown only if it is
fixed, has a booked way there, has started, or is a revisit; photos never carry coordinates; today's photos
show no place name.
"""

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import re
import shutil
import sys
import urllib.request
from pathlib import Path

from family_site import photolist as PL
from family_site.fm import doodles, films, i18n, places_auto
from family_site.fm import geo as GX
from family_site.job.days import label
from family_site.paths import DATA, REPO, SITE

MODES = [
    ("✈", "flight"),
    ("🚆", "train"),
    ("🚌", "bus"),
    ("🚐", "van"),
    ("🚗", "car"),
    ("⛴", "boat"),
    ("🚤", "boat"),
    ("🏍", "moto"),
]


def modes(how):
    found = []
    for i in range(len(how or "")):
        for e, m in MODES:
            if how.startswith(e, i):
                found.append(m)
    return found


MAIN = ("flight", "train", "boat", "bus", "van", "car", "moto")


def main_mode(found):
    """The mode a journey of several is drawn and named by: the flight, not the van to the airport."""
    return min(found, key=MAIN.index) if found else None


OVERNIGHT = {"Night train": "train", "Night bus": "bus"}  # a night on board is drawn by what we sleep on


def _load(name, default):
    try:
        return json.loads((DATA / name).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def _km(a, b):
    return math.hypot(a[0] - b[0], (a[1] - b[1]) * math.cos(math.radians(a[0]))) * 111.2


DAY_NEAR_KM = 10  # photo areas are rounded to 0.1° (~11 km grid): a visited town lies within ~8 km of one


def day_check(nodes, photos):
    """Photos win over the plan (Matt 10 Dec: a Hoi An day trip planned for the 10th happened on the 11th).

    A day whose title names a day-trip town (resolves in GeoNames, more than DAY_NEAR_KM from where we stay) but
    whose photos (3+ with an area) were all taken further than DAY_NEAR_KM from it shows the stay town instead,
    with no plan subtitle. Photos at a family stay all hold the town's area, so they say nothing about the day and are
    left out. Returns {date: note}; the nightly job then writes the right name to days-extra.json.
    """
    by_day = {}
    unplaced = [PL.area(town) for town in PL.FAMILY_STAYS.values()]
    for ph in photos:
        if ph.get("area") and list(ph["area"]) not in unplaced and ph.get("date") and not ph.get("hide"):
            by_day.setdefault(ph["date"], []).append(tuple(ph["area"]))
    notes = {}
    for n in nodes:
        if n["kind"] != "town":
            continue
        for d, e in list((n.get("_days") or {}).items()):
            areas = by_day.get(d, [])
            if len(areas) < 3 or not e.get("t"):
                continue
            t = places_auto.find_town(e["t"], n.get("cc") or "")
            if not t:
                continue
            town = (t["lat"], t["lon"])
            if _km(town, (n["lat"], n["lon"])) <= DAY_NEAR_KM:
                continue
            if min(_km(town, a) for a in areas) > DAY_NEAR_KM:
                n["_days"][d] = {"t": n["name"]}
                notes[d] = f"plan says {e['t']!r} but {len(areas)} photos are all elsewhere: showing {n['name']}"
    return notes


def ict_today() -> str:
    return (dt.datetime.now(dt.UTC) + dt.timedelta(hours=7)).date().isoformat()


def build_nodes(route, P, today):
    nodes = [
        dict(
            id="london",
            kind="start",
            name="London",
            cc="uk",
            lat=P["start"]["lat"],
            lon=P["start"]["lon"],
            first="2026-12-02",
            last="2026-12-02",
            mode=None,
            line="Off from Heathrow on the long flight to Hanoi.",
        )
    ]
    shown = set()
    places = {s["key"]: s["place"] for s in route["stops"]}
    for s in route["stops"]:
        leg = s["leg"]
        L = P["legs"].get(leg, {})
        transit = s["place"] in OVERNIGHT
        # a stop after tomorrow has only its month in the repo (sync_inputs.sanitise_route): {"m": "2027-01"}
        when = dict(first=s["first"], last=s["last"]) if "first" in s else dict(m=s["m"])
        town_ok = (
            s.get("first", "9") <= today
            or s["firm"] == "fixed"
            or s.get("booked")
            or (s["place"] in shown and s["firm"] != "rough")
        )
        m = modes(s.get("how"))
        if transit and town_ok:
            nodes.append(
                dict(
                    id=s["key"],
                    kind="transit",
                    name=s["place"],
                    cc=L.get("cc"),
                    leg=leg,
                    **when,
                    mode=OVERNIGHT[s["place"]],
                    modes=m,
                )
            )
            nodes[-1]["_cont"] = nodes[-1].get("_cont") or bool(s.get("cont"))
            continue
        pl = P["stops"].get(s["key"])
        if town_ok and pl and not transit:
            shown.add(s["place"])
            nodes.append(
                dict(
                    id=s["key"],
                    kind="town",
                    name=s["place"],
                    cc=L.get("cc"),
                    leg=leg,
                    lat=pl["lat"],
                    lon=pl["lon"],
                    **when,
                    mode=main_mode(m),
                    modes=m + pl.get("extra", []),
                    line=pl.get("line", ""),
                )
            )
            way = s.get("hops") or []
            if way and nodes[-2]["kind"] != "transit" and all(h["to"] in P["stops"] for h in way):
                nodes[-1]["end"] = modes(way[-1]["how"])[0]  # the last part's own; `mode` names the whole journey
                nodes[-1]["via"] = [
                    dict(
                        mode=modes(h["how"])[0],
                        name=places[h["to"]],
                        **{k: P["stops"][h["to"]][k] for k in ("lat", "lon")},
                    )
                    for h in way[:-1]
                ]
            nodes[-1]["_cont"] = nodes[-1].get("_cont") or bool(s.get("cont"))
            continue
        prev = nodes[-1]
        if (prev["kind"] == "country" and prev["leg"] == leg) or (prev.get("leg") == leg and prev["kind"] == "town"):
            if "first" in s and "last" in prev:
                prev["last"] = s["last"]
            # a stay that goes on into stops with only a month has no public leaving day yet either
            prev["_cont"] = prev.get("_cont") or bool(s.get("cont")) or ("first" not in s and "last" in prev)
            continue
        nodes.append(
            dict(
                id="c-" + re.sub(r"[^a-z]+", "-", leg.lower()).strip("-"),
                kind="country",
                name=leg,
                cc=L.get("cc"),
                cc2=L.get("cc2"),
                leg=leg,
                lat=L["lat"],
                lon=L["lon"],
                **when,
                mode=main_mode(m),
                modes=m,
                approx=s["firm"] == "rough",
                line=L.get("line", ""),
            )
        )
        nodes[-1]["_cont"] = nodes[-1].get("_cont") or bool(s.get("cont"))
    # The repo's route has days only up to tomorrow as of its last sync. If syncs were missed and today is past them,
    # the last stop with days runs on to today, so photos still land somewhere (a stop we may have left, not nowhere).
    dated = [n for n in nodes if "last" in n and n["kind"] != "start"]
    if dated and dated[-1]["last"] < today and len(dated) < len(nodes) - 1:
        dated[-1]["last"], dated[-1]["_cont"] = today, True
    # DAYS, not nights (Matt 8 Dec): a place shows from its first day to the day we leave = last night + 1.
    # A stop that runs past tomorrow (cont) has no public leaving day yet.
    for n in nodes:
        if n["kind"] in ("town", "country") and "last" in n and not n.pop("_cont", False):
            n["leave"] = (dt.date.fromisoformat(n["last"]) + dt.timedelta(days=1)).isoformat()
    for i, n in enumerate(nodes):
        if n["kind"] == "transit":
            a, b = nodes[i - 1], nodes[i + 1]
            n["lat"], n["lon"] = (a["lat"] + b["lat"]) / 2, (a["lon"] + b["lon"]) / 2
            n["line"] = (
                "Overnight on the "
                + ("sleeper train" if "train" in n["name"].lower() else "sleeper bus")
                + " to "
                + b["name"]
                + "."
            )
            n["to"] = b["name"]
    for n in nodes:
        n.pop("_cont", None)
    return nodes


def stop_for(nodes, ph):
    """The stop a photo belongs to, or None. A travel day's photos are split between the two stops."""
    d = ph.get("date")
    if d <= "2026-12-02" and ph.get("off", "") in ("+00:00", "+01:00", "Z", ""):
        return nodes[0]
    tgt, ti = None, 0
    for i, n in enumerate(nodes):
        if n["kind"] != "start" and "first" in n and n["first"] <= d <= n["last"]:
            tgt, ti = n, i
    # Overnight journeys have no gallery. Boarding-day photos stay with the departure stop, even without GPS.
    if tgt and tgt["kind"] == "transit":
        return nodes[ti - 1]
    # travel days: a photo may belong to the stop we just left (rounded area is plenty to tell two towns apart)
    if tgt and ph.get("area"):
        prev = next((nodes[j] for j in range(ti - 1, 0, -1) if nodes[j]["kind"] in ("town", "country")), None)
        if prev and prev["last"] >= (dt.date.fromisoformat(d) - dt.timedelta(days=1)).isoformat():
            la, lo = ph["area"]

            def dist(n):
                return (n["lat"] - la) ** 2 + ((n["lon"] - lo) * math.cos(math.radians(la))) ** 2

            if dist(prev) < dist(tgt):
                return prev
    return tgt


def on_page(ph, today):
    """Whether a photo is shown on the page built for `today`."""
    d = ph.get("date")
    return bool(d and d <= today and not ph.get("hide") and ph.get("p") and (ph.get("pv") or not ph.get("video")))


def day_captions(nodes, caps):
    """{stop id: {date: caption}}. A travel day shows under two stops, so each part has its own caption, stored as
    "<date>@<stop id>". A part without one shows the whole day's caption only if no other part does: the same words
    never appear twice."""
    parts = {}
    for n in nodes:
        for d in {p["date"] for p in n["photos"]}:
            parts.setdefault(d, []).append(n)
    out = {}
    for d, ns in parts.items():
        bare = []
        for n in ns:
            own = caps.get(f"{d}@{n['id']}")
            if own:
                out.setdefault(n["id"], {})[d] = own
            else:
                bare.append(n)
        if bare and d in caps and caps[d] not in [out.get(n["id"], {}).get(d) for n in ns]:
            most = max(bare, key=lambda n: sum(p["date"] == d for p in n["photos"]))
            out.setdefault(most["id"], {})[d] = caps[d]
    return out


def assign_photos(nodes, photos, today, hq, v1080):
    LIVE = _load("live.json", {})
    LFIT = _load("live-fit.json", {})
    for n in nodes:
        n["photos"] = []
    for ph in sorted(photos, key=lambda p: p.get("taken", "")):
        tgt = stop_for(nodes, ph) if on_page(ph, today) else None
        if not tgt:
            continue
        e = {k: ph[k] for k in ("file", "caption", "w", "h", "date", "video", "dur", "added", "lq") if ph.get(k)}
        # cache key: content version + quality marks, so browsers re-fetch a photo/video after it is upgraded in place
        e["v"] = (ph.get("v") or ph["p"][:8]) + ("q" if ph["p"] in hq else "") + ("x" if ph.get("pv") in v1080 else "")
        e["p"] = {"1080": ph["p"]}
        e["pf"] = "webp"
        if ph.get("pv"):
            e["pv"] = ph["pv"]
        elif LIVE.get(ph.get("id", "")):
            e["lv"] = LIVE[ph["id"]]  # Live Photo clip (familymap/live.json, uv run live-photos)
            lf = LFIT.get(e["lv"])
            if lf and lf != [1.0, 0.0, 0.0]:
                e["lf"] = lf  # scale, dx, dy that line the clip up with the still
        if ph["date"] < today and ph.get("place"):
            e["place"] = GX.tidy_place(ph["place"], tgt.get("cc"))
        tgt["photos"].append(e)


def add_km(nodes, trail):
    kmc = GX.load_cache()
    before = json.dumps(kmc, sort_keys=True)
    for i, n in enumerate(nodes):
        if i == 0:
            n["km"] = 0
            continue
        p = nodes[i - 1]
        if n["kind"] == "transit":
            nx = nodes[i + 1]
            n["km"] = round(GX.leg_km((p["lat"], p["lon"]), (nx["lat"], nx["lon"]), n.get("mode"), kmc) / 2)
        elif p["kind"] == "transit":
            pp = nodes[i - 2]
            n["km"] = GX.leg_km((pp["lat"], pp["lon"]), (n["lat"], n["lon"]), p.get("mode"), kmc) - p["km"]
        else:
            n["km"], at = 0, (p["lat"], p["lon"])
            for v in n.get("via", []):  # each part of a journey with a change, by its own mode
                to = (v["lat"], v["lon"])
                n["km"] += GX.leg_km(at, to, v["mode"], kmc)
                if g := GX.leg_geo(at, to, v["mode"], kmc):
                    v["geo"] = g
                at = to
            n["km"] += GX.leg_km(at, (n["lat"], n["lon"]), n.get("end", n.get("mode")), kmc)

        def town(x):
            return x["kind"] in ("town", "start")

        if n["kind"] == "transit" and town(p) and i + 1 < len(nodes) and town(nodes[i + 1]):
            g = GX.leg_geo((p["lat"], p["lon"]), (nodes[i + 1]["lat"], nodes[i + 1]["lon"]), n.get("mode"), kmc)
            if g:
                h1, mid, h2 = GX.split_half(g)
                n["geo"] = h1
                n["lat"], n["lon"] = mid
                nodes[i + 1]["geo"] = h2
        elif n["kind"] == "town" and town(p):
            a = (n.get("via") or [p])[-1]
            g = GX.leg_geo((a["lat"], a["lon"]), (n["lat"], n["lon"]), n.get("end", n.get("mode")), kmc)
            if g:
                n["geo"] = g
        # day trips: per-day trail km (trail.json, from ingest); travel days are skipped
        if n["kind"] in ("town", "country") and "first" in n:
            t = sum(km for d, km in trail.items() if n["first"] < d <= n["last"])
            if t:
                n["kmLocal"] = t
    if json.dumps(kmc, sort_keys=True) != before:
        GX.save_cache(kmc)


def hide_dates(nodes: list[dict], moments: list[dict], today: str) -> None:
    """Only months for what is still to come (Matt 24 Dec): the page's code is as public as the page, so the exact days
    of a stop we haven't reached, and the day we leave where we are now, never get into it."""
    for n in nodes:
        if n["kind"] == "start" or "first" not in n:
            continue
        if n["first"] > today or (n["kind"] == "transit" and n["first"] == today):
            n["m"] = n.pop("first")[:7]
            n.pop("last")
            n.pop("leave", None)
        elif n["last"] >= today or n.get("leave", "") > today:
            n["last"] = min(n["last"], today)
            n.pop("leave", None)
    for m in moments:
        if m["d"] > today:
            m["d"] = m["d"][:7]


# photo-of-the-day fields that are hashes or image bytes, not words: the file id (k), the version hash (v, e.g.
# "9c810782" tripped the guard on 23 Dec) and the blurred preview (lq, a base64 data URL)
POTD_HASH_FIELDS = ("k", "v", "lq")
PRIVACY_RE = re.compile(r"\b(?:VN|SE|TO|GYG|12GO)\d{2,}|[£$€]\s?\d|\d{6,}")


def potd_files(entry: str | list[str]) -> list[str]:
    """A day's entry in potd.json as a list: its photo of the day, then the spare. Older days hold one plain name."""
    return [entry] if isinstance(entry, str) else list(entry)


def photos_of_the_day(potd: dict, nodes: list[dict], today: str) -> list[dict]:
    """Each day's photo of the day, newest first: the first of its files that is on the page. The page follows the
    album, so a chosen photo can leave it at any time; the spare then takes its place at the next build."""
    pics = {p["file"]: (n["id"], p) for n in nodes for p in n["photos"] if not p.get("video")}
    out = []
    for d in sorted((d for d in potd if d <= today), reverse=True):
        f = next((f for f in potd_files(potd[d]) if f in pics), None)
        if f:
            nid, p = pics[f]
            out.append(dict(k=f[:-4], v=p.get("v", ""), lq=p.get("lq", ""), date=p.get("date") or d, node=nid))
    return out


def potd_guard_view(potds: list[dict]) -> list[dict]:
    """The photos of the day as the privacy guard scans them: everything but the hash fields."""
    return [{k: v for k, v in x.items() if k not in POTD_HASH_FIELDS} for x in potds]


def privacy_hits(text: str) -> list[str]:
    """Anything that looks like a booking ref, transport number or price."""
    return PRIVACY_RE.findall(text)


def build(today: str, out: Path, template: Path | None = None, captions: Path | None = None) -> dict:
    route = _load("route.json", None)
    P = _load("places.json", None)
    _, notes = places_auto.fill(P, route)
    for x in notes:
        print("PLACES:", x)
    photos = _load("photos.json", [])
    hq = set(json.loads((REPO / "media-hq.json").read_text())) if (REPO / "media-hq.json").exists() else set()
    v1080 = set(json.loads((REPO / "media-1080.json").read_text())) if (REPO / "media-1080.json").exists() else set()
    nodes = build_nodes(route, P, today)
    assign_photos(nodes, photos, today, hq, v1080)
    lost = sum(on_page(p, today) for p in photos) - sum(len(n["photos"]) for n in nodes)
    if lost:
        sys.exit(f"PHOTO CHECK failed: {lost} photo(s) for the page belong to no stop")
    add_km(nodes, _load("trail.json", {}))
    for n in nodes:
        w = {}
        for p in n["photos"]:
            if not p.get("place"):
                continue
            w.setdefault(p["date"], [])
            bare = p["place"].replace("near ", "")
            if bare not in [x.replace("near ", "") for x in w[p["date"]]] and bare != n["name"]:
                w[p["date"]].append(p["place"])
        w = {d: v[:5] for d, v in w.items() if v}
        if w:
            n["where"] = w
    DAYS = _load("days.json", {})
    CAPS = json.loads(captions.read_text(encoding="utf-8")) if captions else _load("captions.json", {})
    for n in nodes:
        ds = sorted({p.get("date") for p in n["photos"] if p.get("date")})
        n["_days"] = {d: DAYS[d] for d in ds if d in DAYS}
    for d, note in sorted(day_check(nodes, photos).items()):
        print("DAY CHECK:", d, note)
    caps_by_stop = day_captions(nodes, CAPS)
    for n in nodes:
        days = {d: label(e, n.get("name")) for d, e in n.pop("_days").items()}
        if days:
            n["days"] = days
        if n["id"] in caps_by_stop:
            n["cap"] = caps_by_stop[n["id"]]
    cur = None
    for n in nodes:
        if "first" not in n:
            continue
        if n["kind"] in ("town", "country") and n["first"] <= today or n["kind"] == "transit" and n["first"] < today:
            cur = n
    weather = None
    if cur and cur["kind"] != "transit":
        try:
            u = (
                "https://api.open-meteo.com/v1/forecast?latitude={:.2f}&longitude={:.2f}&daily=temperature_2m_max,temperature_2m_min,"
                "weather_code&timezone=auto&forecast_days=1".format(cur["lat"], cur["lon"])
            )
            w = json.load(urllib.request.urlopen(u, timeout=15))["daily"]
            weather = dict(
                at=cur["id"],
                date=w["time"][0],
                hi=round(w["temperature_2m_max"][0]),
                lo=round(w["temperature_2m_min"][0]),
                code=w["weather_code"][0],
            )
        except Exception as e:
            print("weather skipped:", e, file=sys.stderr)
    by_key = {s["key"]: s for s in route["stops"]}
    moments = []
    for m in P["moments"]:
        s = by_key.get(m["at"])
        if s:
            moments.append(dict(d=s.get("first") or s["m"], t=m["t"], e=m["e"], about=s["firm"] == "rough"))
    tpl = (template or DATA / "template.html").read_text(encoding="utf-8")
    data = dict(
        built=today,
        builtAt=dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%MZ"),
        nodes=nodes,
        countries=P["countries"],
        moments=moments,
        weather=weather,
    )
    # photo of the day (Tina 9 Dec): the latest day in potd.json, and every earlier one to swipe back to (Matt 11 Dec);
    # the nightly Claude job picks them (never random). No pick, no Polaroid.
    data["potds"] = photos_of_the_day(_load("potd.json", {}), nodes, today)
    if data["potds"]:
        data["potd"] = data["potds"][0]
    # country films (docs/films.md): the finished videos, one per language, made by `uv run film` from films.json.
    # Shown only once we have left the country and the film covers the whole stay; FILMS_PREVIEW=1 shows trials too.
    data["films"] = films.on_page(
        _load("films.json", {}), route["stops"], P["countries"], P["legs"], today, bool(os.environ.get("FILMS_PREVIEW"))
    )
    # doodles (10 Dec): the library + each photo day's picks (familymap/doodles/, doodles.json, fm/doodles.py)
    data["doodles"] = doodles.library(DATA)
    doodles.pick(nodes, P["countries"], DATA)
    # where each photo was taken picks its doodles above and goes no further (Matt, 24 Dec 2026: no one needs to know)
    for n in nodes:
        n.pop("where", None)
        for p in n["photos"]:
            p.pop("place", None)
    data["langs"], data["tr"] = i18n.embed(data, tpl)
    geo_bytes = (DATA / "geo.json").read_bytes()
    data["geov"] = "".join(chr(97 + int(c, 16)) for c in hashlib.sha256(geo_bytes).hexdigest()[:10])
    # DATE CHECK (8 Dec): ranges are days; 'today' never sits on a night bus/train on its boarding day
    seq = [n for n in nodes if n["kind"] in ("town", "country") and "leave" in n]
    for a, c in zip(seq, seq[1:], strict=False):
        if not (a["first"] <= a["last"] < a["leave"] and c["first"] >= a["last"]):
            sys.exit(
                "DATE CHECK failed: {} {}-{} then {} {}".format(a["id"], a["first"], a["last"], c["id"], c["first"])
            )
    if cur and cur["kind"] == "transit" and cur["first"] == today:
        sys.exit("DATE CHECK failed: today shown on a transit")
    if "range(n.first,n.last)" in tpl or "fmt(n.last)" in tpl:
        sys.exit("DATE CHECK failed: template shows nights (use n.leave)")
    hide_dates(nodes, moments, today)
    # PRIVACY GUARD: nothing like a booking ref, transport number or price; no coordinates on photos
    guard = json.dumps(
        dict(
            data,
            nodes=[{k: v for k, v in n.items() if k != "photos"} for n in nodes],
            # photo-of-the-day keys are hex photo file ids (same as the feed's, which aren't scanned either):
            # "6741791a…" is a hash, not a booking number
            potd=None,
            potds=potd_guard_view(data.get("potds", [])),
            # films are named by the hash of their bytes; their words are checked in films.json (tests/test_film.py)
            films=None,
        ),
        ensure_ascii=False,
    )
    ahead = sorted({d for d in re.findall(r"\b20\d\d-\d\d-\d\d\b", guard) if d > max(today, ict_today())})
    if ahead:
        sys.exit(f"PRIVACY GUARD: {len(ahead)} exact day(s) still to come in page data (only months: hide_dates)")
    caps = " ".join(p.get("caption", "") for n in nodes for p in n["photos"]) + " " + " ".join(CAPS.values())
    bad = privacy_hits(guard + " " + caps)
    if re.search(r'"(lat|lon|gps|area)"', json.dumps([n["photos"] for n in nodes])):
        sys.exit("PRIVACY GUARD: photo coordinates in page data")
    if any("where" in n or any("place" in p for p in n["photos"]) for n in nodes):
        sys.exit("PRIVACY GUARD: photo place names in page data")
    if bad:
        sys.exit(f"PRIVACY GUARD tripped: {bad[:5]}")
    # BUILD VERSION (Matt 14 Dec: the installed app kept showing an old feed). The installed app resumes the page it
    # already has instead of reloading it, so the page compares its own version with v.json when it comes back into
    # view and reloads if a newer build is live. Hash of the template + data, so any change to the page changes it.
    data.pop("ver", None)
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    data["ver"] = hashlib.sha256((tpl + body).encode("utf-8")).hexdigest()[:12]
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(tpl.replace("/*DATA*/null", blob), encoding="utf-8")
    for cc, film in data["films"].items():  # /vietnam and so on: the link to send
        (out / f"{film['path']}.html").write_text(films.share_page(P["countries"][cc], film), encoding="utf-8")
    (out / "v.json").write_text(json.dumps({"v": data["ver"]}) + "\n", encoding="utf-8")
    shutil.copy2(DATA / "geo.json", out / "geo.json")
    print(
        "built",
        today,
        "nodes",
        len(nodes),
        "photos",
        sum(len(n["photos"]) for n in nodes),
        "weather",
        bool(weather),
        "->",
        out,
    )
    return data


def main() -> None:
    ap = argparse.ArgumentParser(description="Build the family page from familymap/")
    ap.add_argument("--today", default=ict_today())
    ap.add_argument("--out", type=Path, default=SITE)
    ap.add_argument("--template", type=Path)
    ap.add_argument("--captions", type=Path, help="preview a caption style")
    a = ap.parse_args()
    build(a.today, a.out, a.template, a.captions)


if __name__ == "__main__":
    main()
