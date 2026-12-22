"""Family-safe name for each trip day, used as the day headings on the photo story.

    uv run day-names    # one line per day: date and its name

Source, in order (later wins):
  1. The day-by-day plan on the project's "Our trip at a glance" page (its DD array), title and subtitle only.
     Never the detail text: it holds times, refs and where we stay.
  2. days-extra.json in the project's family-map folder: {"2027-01-20": {"t": "Chiang Mai", "s": "Elephant sanctuary"}}.
     It holds corrections (what we actually did) and names for legs with no day-by-day plan yet.
A day that has neither just gets "Day N · date" on the page.

A line that names anyone but the two of us is dropped, because the page is public. The words that mark such a line
are data, not code: private-words.json in the family-map folder, a JSON list. Without that file nothing is named.
"""

import datetime as dt
import json
import re

from family_site.paths import FAMILY_MAP

MON = {m: i + 1 for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}


def glance():
    return FAMILY_MAP.parent / "trip-itinerary-dec-jan" / "Our-trip-at-a-glance.html"


def block() -> re.Pattern:
    """Matches a line that names someone else. A missing list stops the run: a public page never guesses."""
    try:
        words = json.loads((FAMILY_MAP / "private-words.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SystemExit("private-words.json is missing from the family-map folder: no day names written") from None
    if not words:
        raise SystemExit("private-words.json is empty: no day names written")
    return re.compile(r"\b(" + "|".join(map(re.escape, words)) + r")\b", re.I)


def iso(label, year_hint):
    _, d, m = label.split()[:3]
    y = year_hint if MON[m] >= 6 else year_hint + 1
    return dt.date(y, MON[m], int(d)).isoformat()


def plan_days():
    """The plan's days as it lists them, one at a time: [label, title, subtitle, detail?]."""
    s = glance().read_text(encoding="utf-8")
    i = s.index("const DD=") + 9
    for ch in json.loads(s[i : s.index(";\n", i)]):
        yield from ch[4]


def load():
    out, blocked = {}, block()
    try:
        for d in plan_days():
            out[iso(d[0], 2026)] = {"t": d[1], "s": d[2]}
    except Exception as e:
        print(f"days: no day-by-day plan read ({e})")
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
