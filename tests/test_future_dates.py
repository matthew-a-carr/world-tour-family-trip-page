"""No day still to come in anything public (Matt, security review 24 Dec 2026): the repo's route keeps the days of a
stop only up to tomorrow (Vietnam time), later stops keep their month, overnight journeys get keys of their own (the
plan's keys named train numbers), and check-site stops a build whose files, page or commit messages name a later day.
Everything here is made up: places that don't exist and years from 2099 on."""

import datetime as dt
import json
import subprocess

import pytest

from family_site import check_site
from family_site.fm import build as B
from family_site.fm import films
from family_site.fm.build import build, build_nodes, on_page
from family_site.paths import DATA
from family_site.sync_inputs import cut_day, dated_ahead, days_named, sanitise_route

# A day that is always still to come (made at run time, so this file never names one)
SOON = dt.date.today() + dt.timedelta(days=400)


def stop(key, leg, place, first, last, how="🚌"):
    return dict(key=key, leg=leg, place=place, first=first, last=last, firm="fixed", how=how)


ROUTE = {
    "stops": [
        stop("atown-1", "Aland", "Atown", "2099-03-02", "2099-03-03", "✈"),
        stop("sleeper-xx9", "Aland", "Night train", "2099-03-04", "2099-03-04", "🚆 XX9 19:30"),
        stop("btown", "Aland", "Btown", "2099-03-05", "2099-03-09", "🚆"),
        stop("ctown", "Bland", "Ctown", "2099-03-10", "2099-03-12"),
        stop("sleeper-77", "Bland", "Night bus", "2099-04-06", "2099-04-06"),
        stop("dtown", "Bland", "Dtown", "2099-04-07", "2099-04-08", "🚆"),
    ]
}
PLACES = {
    "start": {"lat": 51.5, "lon": -0.1},
    "stops": {k: {"lat": 10.0 + i, "lon": 100.0 + i, "line": ""} for i, k in enumerate(["atown-1", "btown", "ctown",
                                                                                         "dtown"])},
    "legs": {"Aland": {"cc": "aa", "lat": 10, "lon": 100}, "Bland": {"cc": "bb", "lat": 12, "lon": 102}},
}  # fmt: skip


def test_days_stop_at_tomorrow_and_later_stops_keep_their_month():
    got = sanitise_route(ROUTE, cut="2099-03-06")["stops"]
    assert [s["key"] for s in got] == ["atown-1", "night-train-1", "btown", "ctown", "night-bus-1", "dtown"]
    assert (got[0]["first"], got[0]["last"]) == ("2099-03-02", "2099-03-03") and "cont" not in got[0]
    # where we are runs past tomorrow: its last day is cut, and the day we leave isn't public
    assert (got[2]["first"], got[2]["last"], got[2]["cont"]) == ("2099-03-05", "2099-03-06", True)
    assert got[3] == {"key": "ctown", "leg": "Bland", "place": "Ctown", "firm": "fixed", "how": "🚌", "m": "2099-03"}
    assert got[4]["m"] == "2099-04" and "first" not in got[4]
    assert "XX9" not in json.dumps(got) and "77" not in json.dumps(got)
    assert not [d for d in days_named(json.dumps(got)) if d > "2099-03-06"]


def test_a_stay_whose_last_night_is_tomorrow_has_no_leaving_day():
    got = sanitise_route(ROUTE, cut="2099-03-09")["stops"][2]
    assert (got["last"], got.get("cont")) == ("2099-03-09", True)  # else the day after tomorrow would be public


def test_sanitising_twice_changes_nothing():
    once = sanitise_route(ROUTE, cut="2099-03-06")
    assert sanitise_route(once, cut="2099-03-06") == once
    # a later night moves the cut on, but what was cut stays cut until the nightly reads the full plan again
    assert sanitise_route(once, cut="2099-03-08")["stops"][2]["cont"] is True


def test_the_page_builds_from_month_only_stops():
    nodes = build_nodes(sanitise_route(ROUTE, cut="2099-03-06"), PLACES, "2099-03-05")
    btown = next(n for n in nodes if n["id"] == "btown")
    assert "leave" not in btown  # no leaving day while the stay goes on past tomorrow
    later = [n for n in nodes if n.get("m")]
    assert later and all("first" not in n and "last" not in n and "leave" not in n for n in later)
    assert nodes[1]["leave"] == "2099-03-04"  # Atown, which we have left, keeps its days


def test_after_missed_syncs_the_last_stop_with_days_runs_on_to_today():
    nodes = build_nodes(sanitise_route(ROUTE, cut="2099-03-06"), PLACES, "2099-03-08")
    btown = next(n for n in nodes if n["id"] == "btown")
    assert btown["last"] == "2099-03-08" and "leave" not in btown


@pytest.mark.parametrize("synced", [0, 1, 2, 4])
def test_no_photo_drops_off_the_page_when_syncs_are_missed(tmp_path, monkeypatch, synced):
    """Review, 24 Dec: with the route last synced days ago, every photo still lands on a stop. The real route and
    photos, at a day we have been; the route re-cut as if the last sync was `synced` days before."""
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: (_ for _ in ()).throw(OSError("no weather in tests")))
    today = "2026-12-23"
    real = json.loads((DATA / "route.json").read_text())
    cut = (dt.date.fromisoformat(today) - dt.timedelta(days=synced - 1)).isoformat()
    load = B._load

    def cut_route(name, default):
        return sanitise_route(real, cut) if name == "route.json" else load(name, default)

    monkeypatch.setattr(B, "_load", cut_route)
    data = build(today, tmp_path)
    photos = json.loads((DATA / "photos.json").read_text())
    assert sum(len(n["photos"]) for n in data["nodes"]) == sum(on_page(p, today) for p in photos)


def test_a_stay_that_runs_past_tomorrow_is_never_over_for_the_films():
    legs = PLACES["legs"]
    stops = sanitise_route(ROUTE, cut="2099-03-06")["stops"]
    aa = next(s for s in films.stays(stops, legs) if s["cc"] == "aa")
    assert aa["leave"] == films.OPEN
    # even if the nightly runs stop for days, Aland is never "left", so its film is never due or shown early
    assert not films.due({}, stops, legs, "2099-03-20")


@pytest.mark.parametrize(
    ("text", "day"),
    [
        ("2099-01-12", "2099-01-12"),
        ("built 2099-01-12T09:00Z", "2099-01-12"),
        ("2099/01/12 and 2099.01.12", "2099-01-12"),
        ("fix: Btown on 12 Jan 2099", "2099-01-12"),
        ("Jan 12, 2099", "2099-01-12"),
        ("12th January 2099", "2099-01-12"),
    ],
)
def test_days_are_found_in_every_usual_form(text, day):
    assert day in days_named(text)


def test_a_day_with_no_year_is_the_nearest_one():
    today, dec, jan = dt.date(2099, 12, 24), "De" + "c", "Ja" + "n"  # split, so this file names no day to come
    assert days_named(f"bus at 09:30 on 28 {dec}", today) == {"2099-12-28"}
    assert days_named(f"back on 3 {jan}", today) == {"2100-01-03"}
    assert days_named(f"Matt, 9 {dec}", today) == {"2099-12-09"}
    assert days_named("MAX_SHARE = 0.10\nMARKS = 1; may 2099; v1.2 Mar", today) == set()


def test_may_the_verb_is_not_a_month():
    today = dt.date(2099, 4, 20)
    assert days_named("you may 3 times; may 25 MiB", today) == set()
    assert days_named("May 25", today) == {"2099-05-25"}


def test_files_ignore_days_with_no_year():
    """A file's old "Matt, 9 Dec" must not turn into next December once the year moves on (review, 24 Dec)."""
    today, dec = dt.date(2099, 6, 25), "De" + "c"
    assert days_named(f"Matt, 9 {dec}", today) == {"2099-12-09"}  # commit messages: still caught
    assert days_named(f"Matt, 9 {dec}", today, yearless=False) == set()


@pytest.mark.parametrize("months", [3, 6, 9, 12])
def test_the_repo_still_passes_as_the_year_moves_on(months):
    """The guard must not start failing deploys on its own later in the trip."""
    cut = (dt.date.today() + dt.timedelta(days=30 * months)).isoformat()
    assert not check_site.future_days(cut=cut)
    assert not check_site.repo_days(DATA.parent, cut=cut)


def test_made_up_years_never_count():
    assert dated_ahead("2099-01-12") == []
    assert dated_ahead(SOON.isoformat()) == [SOON.isoformat()]


def test_the_repo_holds_no_day_after_tomorrow():
    """Every familymap/*.json, and every tracked text file: code, tests and docs are as public as the page."""
    assert not check_site.future_days(), "run `uv run sync-inputs` (it keeps only months after tomorrow)"
    root = DATA.parent
    assert not check_site.repo_days(root), "use made-up data (places that don't exist, years from 2099)"


def test_check_site_catches_a_later_day_and_a_plan_key_without_naming_it(tmp_path):
    (tmp_path / "days.json").write_text(json.dumps({SOON.isoformat(): {"t": "x"}}))
    (tmp_path / "route.json").write_text(json.dumps({"stops": [dict(key="sleeper-xx9", place="Night train")]}))
    errs = check_site.future_days(tmp_path)
    assert any("days.json" in e for e in errs) and any("stop 1" in e for e in errs)
    assert "xx9" not in " ".join(errs)  # the log is public: the key itself never goes in it


def git(root, *a):
    who = ("-c", "user.name=t", "-c", "user.email=t@t")
    return subprocess.run(["git", "-C", str(root), *who, *a], check=True, capture_output=True, text=True).stdout


def test_check_site_catches_a_later_day_in_any_commit_being_pushed(tmp_path, monkeypatch):
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "first")
    base = git(tmp_path, "rev-parse", "HEAD").strip()
    git(tmp_path, "update-ref", "refs/remotes/origin/main", base)
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", f"fix: Btown on {SOON:%-d %b %Y}")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "fix: tidy")
    head = git(tmp_path, "rev-parse", "HEAD").strip()
    monkeypatch.chdir(tmp_path)
    assert check_site.commit_days(f"{base}..{head}")
    # a new branch: every commit it adds, not only the newest
    assert check_site.commit_days(f"{'0' * 40}..{head}")
    assert not check_site.commit_days(f"{head}..{head}")


def test_cut_is_tomorrow_in_vietnam():
    assert cut_day(dt.datetime(2099, 12, 24, 16, 30, tzinfo=dt.UTC)) == "2099-12-25"  # 23:30 ICT on the 24th
    assert cut_day(dt.datetime(2099, 12, 24, 17, 30, tzinfo=dt.UTC)) == "2099-12-26"  # 00:30 ICT on the 25th
