"""Family-safe name for each trip day, used as the day headings on the photo story.

    uv run day-names    # one line per day: date and its name

Source, in order (later wins):
  1. names.json in the project's days folder, which the trip tools write from the day-by-day plan: title and subtitle
     only, never its ideas (`captions todo` shows those to whoever writes the caption). A day whose plan no longer
     fits the route is not in it.
  2. days-extra.json in the project's family-map folder: {"2099-01-20": {"t": "Atown", "s": "Cooking class"}}.
     It holds corrections (what we actually did) and names for legs with no day-by-day plan yet.
A day that has neither just gets "Day N · date" on the page.

A line that names anyone but the two of us is dropped, because the page is public. The words that mark such a line
are data, not code: private-words.json in the family-map folder, a JSON list. Without that file nothing is named.
"""

import json
import re

from family_site.paths import FAMILY_MAP


def block() -> re.Pattern:
    """Matches a line that names someone else. A missing list stops the run: a public page never guesses."""
    try:
        words = json.loads((FAMILY_MAP / "private-words.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SystemExit("private-words.json is missing from the family-map folder: no day names written") from None
    if not words:
        raise SystemExit("private-words.json is empty: no day names written")
    return re.compile(r"\b(" + "|".join(map(re.escape, words)) + r")\b", re.I)


def plan() -> dict:
    """day -> the plan for it: t, s and ideas. A missing file stops the run, or the page would lose its headings."""
    f = FAMILY_MAP.parent / "days" / "names.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SystemExit("days/names.json is missing from the project folder: no day names written") from None


def load():
    blocked = block()
    out = {day: {"t": p["t"], "s": p["s"]} for day, p in plan().items()}
    try:
        out.update(json.loads((FAMILY_MAP / "days-extra.json").read_text()))
    except FileNotFoundError:
        pass
    for k, v in list(out.items()):
        v = {kk: vv for kk, vv in v.items() if vv and not blocked.search(vv)}
        if v:
            out[k] = v
        else:
            del out[k]
    return out


def label(entry, place):
    """'Ha Giang loop, day 1 · On the road'; the subtitle alone if the title is just the town or is already in it."""
    t, s = entry.get("t", ""), entry.get("s", "")
    if not t or t.strip().lower() == (place or "").strip().lower() or t.strip().lower() in s.lower():
        return s or t
    return t + (" · " + s if s else "")


def main() -> None:
    for k, v in sorted(load().items()):
        print(k, label(v, ""))


if __name__ == "__main__":
    main()
