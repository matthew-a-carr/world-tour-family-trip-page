"""Add a town or country the route has gained to the project folder's places.json.

    uv run places-fill

The build works a new place out for itself each time; this saves it, so its line can be written (`uv run captions
lines`) and `uv run sync-inputs` carries it to the page. Prints `PLACES: <note>` for each place added or not found.
"""

import json

from family_site.fm import places_auto
from family_site.paths import FAMILY_MAP


def main() -> None:
    path = FAMILY_MAP / "places.json"
    places = json.loads(path.read_text(encoding="utf-8"))
    route = json.loads((FAMILY_MAP.parent / "route" / "route.json").read_text(encoding="utf-8"))
    changed, notes = places_auto.fill(places, route)
    for n in notes:
        print("PLACES:", n)
    if changed:
        path.write_text(json.dumps(places, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
