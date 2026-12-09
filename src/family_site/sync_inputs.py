"""Copy the page inputs the Claude nightly job owns from the project folder into familymap/ (run by the nightly job).

    uv run sync-inputs

Copies places.json, captions.json, i18n.json, geo.json and km-cache.json as they are; writes days.json
(day names from the day-by-day plan, people's names removed, via the project's days.py) and route.json SANITISED:
each stop keeps only key, leg, place, first, last, firm and the transport emoji of 'how' (no numbers, times or text).
template.html is NOT copied: since 10 Dec (artifact retired) familymap/template.html in the repo is the master.
The photo list is NOT copied: GitHub Actions owns familymap/photos.json and trail.json (uv run ingest).
"""

import importlib.util
import json
import shutil

from family_site.fm.build import MODES
from family_site.paths import DATA, FAMILY_MAP

COPY = ("places.json", "captions.json", "i18n.json", "geo.json", "km-cache.json")
OPTIONAL = ("potd.json",)  # photo of the day, picked by the nightly job (must show a person)
EMOJI = {e for e, _ in MODES}


def sanitise_route(route: dict) -> dict:
    stops = []
    for s in route["stops"]:
        how = s.get("how") or ""
        found = [e for i in range(len(how)) for e in EMOJI if how.startswith(e, i)]
        stops.append({k: s[k] for k in ("key", "leg", "place", "first", "last", "firm")} | {"how": "".join(found)})
    return {"stops": stops}


def days() -> dict:
    spec = importlib.util.spec_from_file_location("family_days", FAMILY_MAP / "days.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return dict(sorted(mod.load().items()))


def write_json(name: str, obj) -> None:
    (DATA / name).write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    DATA.mkdir(exist_ok=True)
    for name in COPY:
        shutil.copy2(FAMILY_MAP / name, DATA / name)
    for name in OPTIONAL:
        if (FAMILY_MAP / name).exists():
            shutil.copy2(FAMILY_MAP / name, DATA / name)
    route = json.loads((FAMILY_MAP.parent / "route" / "route.json").read_text(encoding="utf-8"))
    write_json("route.json", sanitise_route(route))
    write_json("days.json", days())
    print("familymap/ inputs synced:", ", ".join((*COPY, "route.json", "days.json")))


if __name__ == "__main__":
    main()
