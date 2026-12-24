"""When a country's film may be made and shown (docs/films.md): only once we have left the country.

A stay is a run of stops in one country with nothing in between; we leave the morning after its last night. A film is
finished when it covers the whole stay, up to the day we left. Anything made earlier is a trial: previews show it, the
real page never does.
"""

import datetime as dt

OPEN = "9999-12-31"  # the leaving day of a stay that isn't over: later than any today


def stays(stops: list[dict], legs: dict) -> list[dict]:
    """Every stay on the route, in order: country, first day and the day we leave. A stay that runs past tomorrow
    (`cont`, or stops with only a month: sync_inputs.sanitise_route) has no leaving day yet, so it is never over."""
    out = []
    for s in stops:
        cc = legs.get(s["leg"], {}).get("cc")
        if not (out and out[-1]["cc"] == cc):
            out.append({"cc": cc, "first": s.get("first") or s["m"]})
        if "first" not in s or s.get("cont"):
            out[-1]["leave"] = OPEN
        elif out[-1].get("leave") != OPEN:
            out[-1]["leave"] = (dt.date.fromisoformat(s["last"]) + dt.timedelta(days=1)).isoformat()
    return out


def finished(cc: str, film: dict, stops: list[dict], legs: dict, today: str) -> bool:
    """Whether we have left the country and the film covers all of our time there."""
    stay = next((s for s in stays(stops, legs) if s["cc"] == cc and film["landed"] <= s["leave"]), None)
    return bool(stay) and stay["leave"] < today and film["days"][1] >= stay["leave"]


def due(films: dict, stops: list[dict], legs: dict, today: str) -> list[dict]:
    """Stays that ended before today and whose country has no finished film yet."""
    return [
        s
        for s in stays(stops, legs)
        if s["cc"]
        and s["leave"] < today
        and not (s["cc"] in films and finished(s["cc"], films[s["cc"]], stops, legs, today))
    ]


def on_page(films: dict, stops: list[dict], countries: dict, legs: dict, today: str, preview: bool) -> dict:
    """What the page needs of each film that may be shown: both languages made, and finished unless it is a preview."""
    return {
        cc: {
            "card": f["card"],
            "out": f["out"],
            # the same count as the film's own numbers page
            "days": (dt.date.fromisoformat(f["days"][1]) - dt.date.fromisoformat(f["landed"])).days + 1,
            "song": {k: f["song"][k] for k in ("name", "by", "link", "licence")},
            # songs being tried on the film (previews only): each has its own finished video, from its start and midway
            **({"tries": f["tries"]} if preview and f.get("tries") else {}),
        }
        for cc, f in films.items()
        if cc in countries
        and {"en", "vi"} <= set(f.get("out", {}))
        and (preview or finished(cc, f, stops, legs, today))
    }
