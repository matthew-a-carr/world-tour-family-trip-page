"""The short caption for each day and the one line for each stop, written by the nightly job.

    uv run captions todo                 # JSON list of days with photos that need a caption, with what to write it from
    uv run captions set f.json           # f.json = {"2026-12-05": "caption", ...}; checks each, saves captions.json
    uv run captions keep 2026-12-05 ...  # a "recheck" day whose caption still fits: mark its new photos as seen
    uv run captions lines                # JSON list of stops we have reached whose place line needs writing
    uv run captions lines-set f.json     # f.json = {"da-nang": "line", ...}; checks each, saves places.json

Everything is read from and saved to the project's family-map folder; `uv run sync-inputs` brings it to the page.

Recheck: captions-meta.json remembers which photos each caption was written from. When more photos land for a
captioned day, todo lists it again as kind "recheck" with the caption and the new photos; set overwrites a recheck
day, keep leaves it. Any other day that has a caption is kept unless set is given --force (a person's edit).

A travel day whose photos sit under two stops on the page has one caption per part, keyed "<date>@<stop key>"
("2026-12-20@saigon-2"): todo lists each part with only its own photos, and set and keep take the same key.

A caption is one line of at most 80 characters, a place line at most 130. Both are refused when they use a word from
SLOP, more than one "!", a word that marks someone else (days.block), or anything BAD matches: the page is public, so
no place we stay, ref, journey number, time or price. A place line never says "nights".
"""

import datetime as dt
import json
import re
import sys

from family_site.fm import build, places_auto
from family_site.job import days as _days
from family_site.paths import DATA, FAMILY_MAP

BAD = re.compile(
    r"\b(?:VN|SE|TO|GYG|12GO|NX)\s?\d{2,}|[£$€₫]|\d{1,2}:\d{2}|\d{5,}"
    r"|\b(hotel|hostel|homestay|resort|inn|apartment|room|lobby|ticket|booking|ref)\b",
    re.I,
)
SLOP = re.compile(
    r"\b(breathtaking|jaw[- ]dropping|unforgettable|adventure awaits|nestled|vibrant|tapestry|journey|stunning|"
    r"magical|epic|incredible|amazing|awe[- ]inspiring|hidden gem|bucket[- ]list|memories|delve|embark|wanderlust|"
    r"paradise|picturesque|majestic|spectacular|unforgettable|soul|whimsical|enchanting)\b",
    re.I,
)
LINE_BAD = re.compile(r"\b(nights?)\b", re.I)


def _read(name, default=None):
    try:
        return json.loads((FAMILY_MAP / name).read_text(encoding="utf-8"))
    except FileNotFoundError:
        if default is None:
            raise
        return default


def _route():
    return json.loads((FAMILY_MAP.parent / "route" / "route.json").read_text(encoding="utf-8"))


def load():
    return _read("captions.json", {})


def check(text):
    t = (text or "").strip()
    if not t:
        return "empty"
    if len(t) > 80:
        return f"too long ({len(t)} chars, max 80, aim for ~70)"
    m = SLOP.search(t)
    if m:
        return f'AI-slop word "{m.group(0)}": say it plainly'
    if t.count("!") > 1:
        return "too many exclamation marks"
    if _days.block().search(t):
        return "names someone other than Matt and Tina"
    m = BAD.search(t)
    if m:
        return f'not family-safe: "{m.group(0)}"'
    return None


def plan_detail():
    out, blocked = {}, _days.block()
    try:
        for d in _days.plan_days():
            out[_days.iso(d[0], 2026)] = d[3] if len(d) > 3 and not blocked.search(d[3] or "") else ""
    except Exception:
        pass
    return out


def today():
    return (dt.datetime.now(dt.UTC) + dt.timedelta(hours=7)).date().isoformat()


def load_meta():
    m = _read("captions-meta.json", {})
    m.setdefault("days", {})
    m.setdefault("lines", {})
    return m


def save_meta(m):
    (FAMILY_MAP / "captions-meta.json").write_text(
        json.dumps(m, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8"
    )


def photos_by_key():
    """Photos per caption, keyed as captions.json is: by date, or by "<date>@<stop key>" for each part of a travel day
    whose photos are split between two stops on the page."""
    by, parts = photos_by_day(), {}
    route, places = json.loads((DATA / "route.json").read_text(encoding="utf-8")), _read("places.json")
    places_auto.fill(places, route)
    nodes = build.build_nodes(route, places, today())
    for p in json.loads((DATA / "photos.json").read_text(encoding="utf-8")):
        stop = build.stop_for(nodes, p) if p.get("id") and build.on_page(p, today()) else None
        if stop:
            parts.setdefault(p["date"], {}).setdefault(stop["id"], set()).add(p["id"])
    out = {}
    for d, items in by.items():
        if len(parts.get(d, {})) < 2:
            out[d] = items
            continue
        for stop, ids in parts[d].items():
            out[f"{d}@{stop}"] = [i for i in items if i["id"] in ids]
    return out


def photos_by_day():
    """Photos per date, from the page's photo list (album sync): the full set, with place names. Each item: id,
    place, and file: where `uv run day-photos fetch <date>` puts the picture, under its output folder."""
    by = {}
    for p in json.loads((DATA / "photos.json").read_text(encoding="utf-8")):
        if p.get("hidden") or not p.get("date") or not p.get("id"):
            continue
        name = p["file"].rsplit(".", 1)[0] + ".webp" if p.get("file") else ""
        by.setdefault(p["date"], []).append(
            dict(
                id=p["id"],
                place=p.get("place") or "",
                video=bool(p.get("video") or p.get("v")),
                file=f"{p['date']}/{name}" if name else "",
            )
        )
    return by


def _places(items):
    return sorted({i["place"].replace("near ", "") for i in items if i["place"]})


def todo():
    caps, plan, det, meta, by, t = load(), _days.load(), plan_detail(), load_meta(), photos_by_key(), today()
    out, changed = [], False
    for d in sorted(by):
        date, _, stop = d.partition("@")
        if date > t:
            continue
        ids = sorted(i["id"] for i in by[d])
        base = dict(
            date=d,
            **({"part": stop, "whole_day": caps.get(date, "")} if stop else {}),
            day=_days.label(plan[date], "") if date in plan else "",
            plan=det.get(date, ""),
            photo_places=_places(by[d]),
            photos=len(by[d]),
        )
        if d not in caps:
            out.append(dict(kind="new", **base, look_at=[i["file"] for i in by[d] if i["file"]][:6]))
        elif d not in meta["days"]:
            meta["days"][d] = ids  # first run: today's photo set is the baseline
            changed = True
        else:
            new = [i for i in by[d] if i["id"] not in set(meta["days"][d])]
            if new:
                out.append(
                    dict(
                        kind="recheck",
                        caption=caps[d],
                        new_photos=len(new),
                        new_places=_places(new),
                        **base,
                        look_at=[i["file"] for i in new if i["file"]][:6],
                    )
                )
    if changed:
        save_meta(meta)
    print(json.dumps(out, ensure_ascii=False, indent=1))


def _stale_days():
    meta, caps, by = load_meta(), load(), photos_by_key()
    return {d for d in caps if d in meta["days"] and d in by and {i["id"] for i in by[d]} - set(meta["days"][d])}


def _mark(dates):
    meta, by = load_meta(), photos_by_key()
    for d in dates:
        meta["days"][d] = sorted(i["id"] for i in by.get(d, []))
    save_meta(meta)


def keep(dates):
    _mark(dates)
    print("kept as is, new photos marked seen: {}".format(", ".join(dates)))


def lines():
    """Stops we have reached (first day <= today) whose place line was not yet written from what we did up to
    min(today, last day). A stop is listed every night while we are there and once more after we leave."""
    places, route = _read("places.json"), _route()
    meta, caps, by, plan, t, out = load_meta(), load(), photos_by_day(), _days.load(), today(), []
    for s in route["stops"]:
        k = s["key"]
        if s["first"] > t or k not in places["stops"]:
            continue  # overnight journeys have no line of their own
        upto = min(t, s["leave"])
        if meta["lines"].get(k, "") >= upto:
            continue
        days = []
        d = dt.date.fromisoformat(s["first"])
        while d.isoformat() <= upto:
            i = d.isoformat()
            days.append(
                dict(
                    date=i,
                    day=_days.label(plan[i], "") if i in plan else "",
                    caption=caps.get(f"{i}@{k}") or caps.get(i, ""),
                    photo_places=_places(by.get(i, [])),
                    photos=len(by.get(i, [])),
                )
            )
            d += dt.timedelta(days=1)
        out.append(
            dict(
                key=k,
                place=s["place"],
                first=s["first"],
                leave=s["leave"],
                current_line=places["stops"][k].get("line", ""),
                days=days,
                calendar_window=[s["first"], s["leave"]],
            )
        )
    print(json.dumps(out, ensure_ascii=False, indent=1))


def lines_set(path):
    with open(path, encoding="utf-8") as fh:
        new = json.load(fh)
    places = _read("places.json")
    route = {s["key"]: s for s in _route()["stops"]}
    meta, t, ok, blocked = load_meta(), today(), 0, _days.block()
    for k, line in new.items():
        line = (line or "").strip()
        if k not in places["stops"] or k not in route:
            e = "unknown stop"
        elif not line:
            e = "empty"
        elif len(line) > 130:
            e = f"too long ({len(line)} chars, max 130)"
        else:
            m = SLOP.search(line) or LINE_BAD.search(line) or blocked.search(line) or BAD.search(line)
            e = f'not allowed: "{m.group(0)}"' if m else None
        if e:
            print("REJECTED", k, e)
            continue
        places["stops"][k]["line"] = line
        meta["lines"][k] = min(t, route[k]["leave"])
        ok += 1
    (FAMILY_MAP / "places.json").write_text(json.dumps(places, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    save_meta(meta)
    print(f"lines saved: {ok}, rejected: {len(new) - ok}")


def set_(path, force=False):
    with open(path, encoding="utf-8") as fh:
        new = json.load(fh)
    caps, errs, kept, stale, saved = load(), [], [], _stale_days(), []
    for d, t in new.items():
        e = check(t)
        if e:
            errs.append(f"{d}: {e}")
        elif d in caps and not force and d not in stale:
            kept.append(d)
        else:
            caps[d] = t.strip()
            saved.append(d)
    (FAMILY_MAP / "captions.json").write_text(
        json.dumps(caps, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8"
    )
    _mark(saved)
    print(f"captions saved: {len(new) - len(errs) - len(kept)}, rejected: {len(errs)}, kept existing: {len(kept)}")
    for e in errs:
        print("REJECTED", e)


def main(argv: list[str] | None = None) -> None:
    a = sys.argv[1:] if argv is None else argv
    if a[:1] == ["todo"]:
        todo()
    elif a[:1] == ["set"] and len(a) > 1:
        set_(a[1], "--force" in a)
    elif a[:1] == ["keep"] and len(a) > 1:
        keep(a[1:])
    elif a[:1] == ["lines"]:
        lines()
    elif a[:1] == ["lines-set"] and len(a) > 1:
        lines_set(a[1])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
