"""No exact day still to come in anything public (Matt, security review 24 Dec 2026): the repo's route keeps the days
of a stop only up to tomorrow (Vietnam time), later stops keep their month, overnight journeys get keys of their own
(the plan's keys named train numbers), and check-site stops a push that would publish a later day."""

import json
import os
import subprocess

from family_site import check_site
from family_site.fm import films
from family_site.fm.build import build_nodes
from family_site.paths import DATA
from family_site.sync_inputs import cut_day, dated_ahead, sanitise_route

ROUTE = {
    "stops": [
        dict(key="hanoi-1", leg="Vietnam", place="Hanoi", first="2026-12-02", last="2026-12-03", firm="fixed", how="✈"),
        dict(key="sleeper-se1", leg="Vietnam", place="Night train", first="2026-12-04", last="2026-12-04", firm="fixed",
             how="🚆 SE1 19:30"),
        dict(key="saigon-2", leg="Vietnam", place="Saigon", first="2026-12-05", last="2026-12-09", firm="fixed",
             how="🚆"),
        dict(key="phnom-penh", leg="Cambodia", place="Phnom Penh", first="2026-12-10", last="2026-12-12",
             firm="fixed", how="🚌"),
        dict(key="sleeper-134", leg="Laos", place="Night bus", first="2027-01-06", last="2027-01-06", firm="fixed",
             how="🚌"),
        dict(key="luang-prabang", leg="Laos", place="Luang Prabang", first="2027-01-07", last="2027-01-08",
             firm="fixed", how="🚆"),
    ]
}  # fmt: skip


def test_days_stop_at_tomorrow_and_later_stops_keep_their_month():
    got = sanitise_route(ROUTE, cut="2026-12-06")["stops"]
    keys = ["hanoi-1", "night-train-1", "saigon-2", "phnom-penh", "night-bus-1", "luang-prabang"]
    assert [s["key"] for s in got] == keys
    assert (got[0]["first"], got[0]["last"]) == ("2026-12-02", "2026-12-03") and "cont" not in got[0]
    # where we are runs past tomorrow: its last day is cut, and the day we leave isn't public
    assert (got[2]["first"], got[2]["last"], got[2]["cont"]) == ("2026-12-05", "2026-12-06", True)
    assert got[3] == {"key": "phnom-penh", "leg": "Cambodia", "place": "Phnom Penh", "firm": "fixed", "how": "🚌",
                      "m": "2026-12"}  # fmt: skip
    assert got[4]["m"] == "2027-01" and "first" not in got[4]
    assert not dated_ahead(json.dumps(got), "2026-12-06")
    assert "SE1" not in json.dumps(got)


def test_sanitising_twice_changes_nothing():
    once = sanitise_route(ROUTE, cut="2026-12-06")
    assert sanitise_route(once, cut="2026-12-06") == once
    # a later night moves the cut on, but what was cut stays cut until the nightly reads the full plan again
    assert sanitise_route(once, cut="2026-12-08")["stops"][2]["cont"] is True


def test_the_page_builds_from_month_only_stops():
    places = json.loads((DATA / "places.json").read_text())
    nodes = build_nodes(sanitise_route(ROUTE, cut="2026-12-06"), places, "2026-12-05")
    saigon = next(n for n in nodes if n["id"] == "saigon-2")
    assert "leave" not in saigon  # no leaving day while the stay goes on past tomorrow
    later = [n for n in nodes if n.get("m")]
    assert later and all("first" not in n and "last" not in n and "leave" not in n for n in later)
    assert nodes[1]["leave"] == "2026-12-04"  # Hanoi, which we have left, keeps its days


def test_a_stay_that_runs_past_tomorrow_is_never_over_for_the_films():
    legs = json.loads((DATA / "places.json").read_text())["legs"]
    stays = films.stays(sanitise_route(ROUTE, cut="2026-12-06")["stops"], legs)
    vn = next(s for s in stays if s["cc"] == "vn")
    assert vn["leave"] == films.OPEN
    # even if the nightly runs stop for days, Vietnam is never "left", so its film is never due or shown early
    assert not films.due({}, sanitise_route(ROUTE, cut="2026-12-06")["stops"], legs, "2026-12-20")


def test_the_repo_holds_no_day_after_tomorrow():
    assert not check_site.future_days(), "run `uv run sync-inputs` (it keeps only months after tomorrow)"


def test_check_site_catches_a_later_day_and_a_plan_key(tmp_path):
    (tmp_path / "days.json").write_text(json.dumps({"2099-01-01": {"t": "x"}}))
    (tmp_path / "route.json").write_text(json.dumps({"stops": [dict(key="sleeper-se1", place="Night train")]}))
    errs = check_site.future_days(tmp_path)
    assert any("days.json" in e for e in errs) and any("sleeper-se1" in e for e in errs)


def test_check_site_catches_a_later_day_in_a_commit_message(tmp_path):
    def git(*a):
        return subprocess.run(["git", "-C", str(tmp_path), *a], check=True, capture_output=True, text=True).stdout

    git("init", "-q")
    who = ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m")
    git(*who, "first")
    base = git("rev-parse", "HEAD").strip()
    git(*who, "fix: Bangkok on 2099-01-12")
    head = git("rev-parse", "HEAD").strip()
    cwd = os.getcwd()
    try:
        os.chdir(tmp_path)
        assert check_site.commit_days(f"{base}..{head}")
        assert check_site.commit_days(f"{'0' * 40}..{head}")  # a new branch: its newest commit
        assert not check_site.commit_days(f"{base}..{base}")
    finally:
        os.chdir(cwd)


def test_cut_is_tomorrow_in_vietnam():
    import datetime as dt

    assert cut_day(dt.datetime(2026, 12, 24, 16, 30, tzinfo=dt.UTC)) == "2026-12-25"  # 23:30 ICT on the 24th
    assert cut_day(dt.datetime(2026, 12, 24, 17, 30, tzinfo=dt.UTC)) == "2026-12-26"  # 00:30 ICT on the 25th
