"""The nightly job's view of the album: which photos are new since its last run, and a day's pictures to look at.

    uv run day-photos new                      # what album sync added since the last nightly run; logs this run
    uv run day-photos fetch <date>... [--out DIR]   # that day's pictures, from the site, into DIR/<date>/

Both read the page's own photo list (familymap/photos.json, kept by album sync), so the job never asks the album
itself and holds no photo with a position.

new prints `ADDED_BY_DAY <date>:<count> ...` and `BACKDATED_DAYS <date> ...` (`-` when there are none) for photos
added after the newest one the last count had seen (kept as `seen` in the project folder's runs.jsonl), then appends
this count to that file. So a photo is reported once, by the first run that sees it, however late album sync brings
it. A photo taken more than a day before today counts as backdated.
It also prints `POTD_GONE <date> <file>` for each photo of the day, or spare, that the page no longer has, every night
until potd.json is put right.

fetch downloads each picture once (a video's poster frame for a clip) as DIR/<date>/<name>.webp and prints a JSON
list of {date, file, path, place, video}; `file` is the name to use in potd.json. DIR defaults to
/home/user/day-photos.
"""

import datetime as dt
import json
import sys
import urllib.request
from pathlib import Path

from family_site.fm.build import potd_files
from family_site.paths import DATA, FAMILY_MAP

SITE = "https://world-tour.matthewcarr.dev"
OUT = Path("/home/user/day-photos")


def photos() -> list:
    return [p for p in json.loads((DATA / "photos.json").read_text(encoding="utf-8")) if not p.get("hidden")]


def seen_up_to() -> str:
    """The newest `added` time the last counting run had seen. Only a line that counted the album says so (it has
    `album`); a note the job adds to the log afterwards does not move it. A line from before `seen` was kept gives its
    `run` time."""
    try:
        lines = (FAMILY_MAP / "runs.jsonl").read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return ""
    for line in reversed(lines):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and "album" in entry:
            return entry.get("seen") or entry.get("run") or ""
    return ""


def new(now: dt.datetime | None = None) -> None:
    now = now or dt.datetime.now(dt.UTC)
    since, items = seen_up_to(), photos()
    added = [p for p in items if p.get("added", "") > since] if since else []
    today = (now + dt.timedelta(hours=7)).date()
    cut = (today - dt.timedelta(days=1)).isoformat()
    back = sorted({p["date"] for p in added if p.get("date") and p["date"] < cut})
    by: dict[str, int] = {}
    for p in added:
        by[p.get("date") or "?"] = by.get(p.get("date") or "?", 0) + 1
    entry = dict(
        run=now.strftime("%Y-%m-%dT%H:%MZ"),
        album=len(items),
        seen=max([p.get("added", "") for p in items] + [since]),
        added=[dict(file=p["file"], date=p.get("date"), video=bool(p.get("video"))) for p in added],
        removed=[],
        backdated_days=back,
    )
    with (FAMILY_MAP / "runs.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")
    print("ADDED_BY_DAY", " ".join(f"{d}:{n}" for d, n in sorted(by.items())) or "-")
    print("BACKDATED_DAYS", " ".join(back) or "-")
    for d, f in potd_gone(items):
        print("POTD_GONE", d, f)


def potd_gone(items: list) -> list[tuple[str, str]]:
    """(date, file) of every photo of the day or spare that is no longer among the page's still photos."""
    try:
        potd = json.loads((FAMILY_MAP / "potd.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    stills = {p["file"] for p in items if not p.get("video") and not p.get("hide")}
    return [(d, f) for d in sorted(potd) for f in potd_files(potd[d]) if f not in stills]


def _get(blob: str) -> bytes:
    req = urllib.request.Request(f"{SITE}/_blob/{blob}", headers={"User-Agent": "family-site/0.1"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def fetch(dates: list[str], out: Path) -> None:
    got = []
    for p in photos():
        if p.get("date") not in dates or not p.get("p"):
            continue
        path = out / p["date"] / (p["file"].rsplit(".", 1)[0] + ".webp")
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                path.write_bytes(_get(p["p"]))
            except OSError as e:
                print(f"FETCH FAILED {p['file']}: {e}", file=sys.stderr)
                continue
        got.append(
            dict(date=p["date"], file=p["file"], path=str(path), place=p.get("place") or "", video=bool(p.get("video")))
        )
    print(json.dumps(got, ensure_ascii=False, indent=1))


def main(argv: list[str] | None = None) -> None:
    a = sys.argv[1:] if argv is None else argv
    if a == ["new"]:
        new()
    elif a[:1] == ["fetch"] and len(a) > 1:
        out = Path(a[a.index("--out") + 1]) if "--out" in a else OUT
        dates = [x for i, x in enumerate(a[1:], 1) if x != "--out" and a[i - 1] != "--out"]
        for d in dates:
            try:
                dt.date.fromisoformat(d)
            except ValueError:
                sys.exit(f"{d} is not a date (YYYY-MM-DD)")
        fetch(dates, out)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
