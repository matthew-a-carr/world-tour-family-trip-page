"""When a country's film may be made and shown (docs/films.md): only once we have left the country.

A stay is a run of stops in one country with nothing in between; we leave the morning after its last night. A film is
finished when it covers the whole stay, up to the day we left. Anything made earlier is a trial: previews show it, the
real page never does.
"""

import datetime as dt
import html
import re

SITE = "https://world-tour.matthewcarr.dev"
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
    """Whether we have left the country and the film covers all of our time there.

    A film that says when we crossed the border (`until`) is whole on the day we leave; any other, from the day after.
    """
    stay = next((s for s in stays(stops, legs) if s["cc"] == cc and film["landed"] <= s["leave"]), None)
    if not stay or film["days"][1] < stay["leave"]:
        return False
    return stay["leave"] < today or (stay["leave"] == today and film.get("until", "").startswith(today))


def due(films: dict, stops: list[dict], legs: dict, today: str) -> list[dict]:
    """Stays that ended before today and whose country has no finished film yet."""
    return [
        s
        for s in stays(stops, legs)
        if s["cc"]
        and s["leave"] < today
        and not (s["cc"] in films and finished(s["cc"], films[s["cc"]], stops, legs, today))
    ]


def path(country: list) -> str:
    """The film's own address on the page: /vietnam, /costa-rica."""
    return re.sub(r"[^a-z]+", "-", country[0].lower()).strip("-")


def share_page(country: list, film: dict) -> str:
    """A page of its own for a film's address, so a chat shows its name and picture. It opens the page at the film."""
    title, to = html.escape(f"Our {country[0]} film {country[1]}"), f"/?film={film['path']}"
    share = film["out"].get("share")
    pic = f'<meta property="og:image" content="{SITE}/_blob/{share}">\n' if share else ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex">
<title>{title}</title>
<meta property="og:type" content="website">
<meta property="og:title" content="{title}">
<meta property="og:description" content="Matt and Tina’s Race Across the World">
<meta property="og:url" content="{SITE}/{film["path"]}">
{pic}<meta name="twitter:card" content="summary_large_image">
<style>html{{background:#16211a;text-align:center;padding-top:40vh}}a{{color:#fdfbf4;font:600 20px system-ui}}</style>
<script>location.replace("{to}")</script>
</head>
<body><noscript><a href="{to}">{title}</a></noscript></body>
</html>
"""


def on_page(films: dict, stops: list[dict], countries: dict, legs: dict, today: str, preview: bool) -> dict:
    """What the page needs of each film that may be shown: both languages made, and finished unless it is a preview."""
    return {
        cc: {
            "card": f["card"],
            "path": path(countries[cc]),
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
