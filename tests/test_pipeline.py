import json
import re
from pathlib import Path

import pytest

from family_site import photolist as PL
from family_site.fm.build import build, modes
from family_site.sync_inputs import sanitise_route


def test_route_keeps_only_transport_emoji():
    r = sanitise_route(
        {
            "stops": [
                dict(
                    key="k",
                    leg="Vietnam",
                    place="Hanoi",
                    first="2026-12-02",
                    last="2026-12-03",
                    firm="fixed",
                    how="✈ VN056 11:00 Heathrow",
                    nights=2,
                    milly=False,
                )
            ]
        }
    )
    assert r["stops"][0]["how"] == "✈"
    assert set(r["stops"][0]) == {"key", "leg", "place", "first", "last", "firm", "how"}
    assert modes(r["stops"][0]["how"]) == ["flight"]


def test_area_is_rounded():
    assert PL.area((16.04071, 108.24693)) == [16.0, 108.2]


def test_photo_list_refuses_exact_gps(tmp_path, monkeypatch):
    monkeypatch.setattr(PL, "PHOTOS", tmp_path / "photos.json")
    with pytest.raises(RuntimeError):
        PL.save([{"id": "a", "gps": [16.04, 108.24]}])


def test_same_picture_twice_is_hidden_but_not_a_similar_one():
    a = {"id": "a", "taken": "2026-12-05T10:00:00", "dhash": "ff"}
    assert PL.is_reupload({"id": "b", "taken": "2026-12-05T10:00:01", "dhash": "ff"}, [a])
    assert not PL.is_reupload({"id": "c", "taken": "2026-12-05T10:00:09", "dhash": "ff"}, [a])
    assert not PL.is_reupload({"id": "d", "taken": "2026-12-05T10:00:01", "dhash": "fe"}, [a])


def test_built_page_has_no_photo_coordinates(tmp_path):
    data = build("2026-12-09", tmp_path)
    photos = [p for n in data["nodes"] for p in n["photos"]]
    assert photos, "seeded photo list should put photos on the page"
    assert not any(k in p for p in photos for k in ("area", "gps", "lat", "lon", "id", "dhash"))
    assert all(p["p"]["1080"] for p in photos)
    assert '"area"' not in json.dumps(photos)


def test_overnight_photos_stay_with_departure_town_even_without_location():
    from family_site.fm.build import assign_photos

    date = "2026-12-08"
    nodes = [
        {"kind": "start"},
        {"kind": "town", "first": "2026-12-07", "last": "2026-12-07"},
        {"kind": "transit", "first": date, "last": date},
        {"kind": "town", "first": "2026-12-09", "last": "2026-12-10"},
    ]
    photos = [{"date": date, "p": "still"}, {"date": date, "p": "poster", "area": [16.0, 108.2], "pv": "video"}]
    assign_photos(nodes, photos, date, set(), set())
    assert [p["p"]["1080"] for p in nodes[1]["photos"]] == ["still", "poster"]
    assert all(p["date"] == date for p in nodes[1]["photos"])
    assert not nodes[2]["photos"]


def test_every_page_text_is_marked_and_translated():
    """Matt 9 Dec 2026: no English left on the Vietnamese page. Fails CI (and previews) if the template has text that
    isn't marked for translation, or a UI string with no Vietnamese. Fix: mark it (data-u / U('...')), then translate
    it in the Claude project (i18n.py todo / set) so the nightly sync brings it here."""
    from family_site.fm.i18n import problems
    from family_site.paths import DATA

    bad = problems((DATA / "template.html").read_text(encoding="utf-8"))
    assert not bad, "\n".join(bad)


def test_check_catches_unmarked_text():
    from family_site.fm.i18n import unmarked

    tpl = '<div><button>▶ Play the trip</button><span data-u>Ok text</span></div><script>x.setAttribute("a",1);'
    tpl += "b.setAttribute('aria-label','Play again');c.innerHTML='<i aria-label=\"Zoom in\"></i>'</script>"
    bad = " ".join(unmarked(tpl))
    assert "Play the trip" in bad and "Play again" in bad and "Zoom in" in bad and "Ok text" not in bad


def test_day_name_follows_the_photos_not_the_plan():
    """Matt 10 Dec: the plan had a Hoi An day trip on the 10th; we rode around Da Nang and went on the 11th."""
    from family_site.fm.build import day_check

    def node():
        return dict(kind="town", name="Da Nang", cc="vn", lat=16.05, lon=108.2, _days={"2026-12-10": {"t": "Hoi An"}})

    in_da_nang = [dict(date="2026-12-10", area=[16.1, 108.2])] * 2 + [dict(date="2026-12-10", area=[16.0, 108.3])]
    n = node()
    assert "2026-12-10" in day_check([n], in_da_nang)
    assert n["_days"]["2026-12-10"] == {"t": "Da Nang"}

    in_hoi_an = in_da_nang + [dict(date="2026-12-10", area=[15.9, 108.3])]
    n = node()
    assert day_check([n], in_hoi_an) == {}
    assert n["_days"]["2026-12-10"] == {"t": "Hoi An"}


@pytest.mark.parametrize(
    ("how", "want", "mode"),
    [
        ("🚌 Acme Coaches bus Atown → Btown, 09:30 on the day", "🚌", ["bus"]),
        ("✈️ XX0000 AAA → BBB", "✈", ["flight"]),
        ("⛴️ Boat + van to Ctown 11:00, then 🚌 night bus to Dtown", "⛴🚌", ["boat", "bus"]),
        ("🚍 Acme Express to Etown", "🚌", ["bus"]),
        ("🚄 Fast train", "🚆", ["train"]),
        ("🛺 Tuk-tuk to the border", "🚗", ["car"]),
        ("Bus Atown → Etown, ~08:00 31 Dec 2099", "🚌", ["bus"]),
        ("Ferry then a minibus", "⛴🚐", ["boat", "van"]),
        ("Business class lounge", "", []),
        ("", "", []),
    ],
)
def test_route_mode_is_picked_up(how, want, mode):
    stop = dict(key="k", leg="L", place="P", first="2099-12-28", last="2099-12-30", firm="fixed", how=how)
    got = sanitise_route({"stops": [stop]})["stops"][0]["how"]
    assert got == want
    assert modes(got) == mode


def test_every_journey_in_the_route_has_a_mode_on_the_map():
    """Matt, 11 Dec 2026: the booked Saigon → Phnom Penh bus must show as a bus. Every stop whose 'Getting there' has
    a mode keeps it on the map, and every mode the build knows has a page label and a map doodle."""
    import re

    from family_site.fm.build import MODES, build_nodes
    from family_site.paths import DATA

    route = json.loads((DATA / "route.json").read_text(encoding="utf-8"))
    P = json.loads((DATA / "places.json").read_text(encoding="utf-8"))
    nodes = {n["id"]: n for n in build_nodes(route, P, "2026-12-02")}
    for s in route["stops"]:
        if s.get("how") and s["key"] in nodes:
            assert nodes[s["key"]]["mode"], f"{s['key']}: '{s['how']}' gave no mode"
    pnh = [s for s in route["stops"] if s["place"] == "Phnom Penh"]
    if pnh:
        assert "bus" in modes(pnh[0]["how"])
    tpl = (DATA / "template.html").read_text(encoding="utf-8")
    page = set(re.findall(r"(\w+):\['", re.search(r"const MODE=\{(.*?)\};", tpl).group(1)))
    doodle = set(re.findall(r"(\w+):'", re.search(r"const MDK=\{(.*?)\}", tpl).group(1)))
    for _, m in MODES:
        assert m in page, f"mode {m} has no label in the page's MODE"
        assert m in doodle, f"mode {m} has no map doodle in MDK"


def test_album_sync_commits_every_file_ingest_writes():
    """12 Dec 2026: ingest wrote live.json / live-fit.json, the workflow did not stage them, the pull then refused and
    two days of photos never reached the page while every run went green."""
    from family_site import live as LV
    from family_site import photolist as PL
    from family_site.ingest import HQ, V1080
    from family_site.paths import REPO

    wf = (REPO / ".github/workflows/album-sync.yml").read_text()
    add = next(line for line in wf.splitlines() if line.strip().startswith("git add "))
    for f in (PL.PHOTOS, PL.TRAIL, LV.LIVE, LV.FIT, HQ, V1080):
        assert f.relative_to(REPO).as_posix() in add.split(), f"album-sync.yml does not commit {f.name}"
    assert "--autostash" in wf and "exit 1" in wf, "a push that fails must fail the run"


def test_album_sync_can_rebase_onto_a_moved_main():
    """The rebase in `git pull --rebase` re-commits the sync commit, so the bot identity must be in the repo config
    (not only `git -c` on the commit), and a half-done rebase must be aborted before the next try."""
    from family_site.paths import REPO

    wf = (REPO / ".github/workflows/album-sync.yml").read_text()
    lines = [line.strip() for line in wf.splitlines()]
    pull = next(i for i, line in enumerate(lines) if "git pull" in line)
    for key in ("user.name", "user.email"):
        assert any(line.startswith(f"git config {key} ") for line in lines[:pull]), f"set {key} before the pull"
    assert "git rebase --abort" in wf


def test_ffmpeg_comes_from_the_shared_action():
    """23 Dec 2026: the Ubuntu mirror stalled and a photo sync failed before it began. The action keeps the packages."""
    from family_site.paths import REPO

    for name in ("album-sync.yml", "ci-cd.yml"):
        wf = (REPO / ".github/workflows" / name).read_text()
        assert "uses: ./.github/actions/ffmpeg" in wf, name
        assert "apt-get install" not in wf, f"{name} installs from the Ubuntu mirror directly"


def _split_day(caps):
    from family_site.fm.build import day_captions

    d = "2026-12-20"
    nodes = [{"id": "a", "photos": [{"date": d}]}, {"id": "b", "photos": [{"date": d}, {"date": d}]}]
    return {k: v.get(d) for k, v in day_captions(nodes, {k.replace("D", d): v for k, v in caps.items()}).items()}


def test_a_travel_day_never_shows_the_same_caption_twice():
    """22 Dec 2026: "Breakfast beside a gingerbread village" sat under both Phu Quoc and Saigon."""
    assert _split_day({"D": "Whole day"}) == {"b": "Whole day"}  # the part with most photos
    assert _split_day({"D": "Whole day", "D@b": "Arrived"}) == {"a": "Whole day", "b": "Arrived"}
    assert _split_day({"D": "Whole day", "D@a": "Left", "D@b": "Arrived"}) == {"a": "Left", "b": "Arrived"}
    assert _split_day({"D": "Same", "D@b": "Same"}) == {"b": "Same"}


def test_no_caption_repeats_on_the_built_page(tmp_path):
    caps = [c for n in build("2026-12-22", tmp_path)["nodes"] for c in (n.get("cap") or {}).values()]
    assert caps and len(caps) == len(set(caps))


def test_place_lines_never_count_nights():
    """22 Dec 2026: "Two more nights in Saigon" stayed on the card after the stop became one. The dates are on the card,
    so a line never says how many nights; the planning lines for stops ahead are held to it here."""
    from family_site.job.captions import LINE_BAD
    from family_site.paths import DATA

    P = json.loads((DATA / "places.json").read_text(encoding="utf-8"))
    bad = {k: v["line"] for g in ("stops", "legs") for k, v in P[g].items() if LINE_BAD.search(v.get("line", ""))}
    assert not bad, bad


def test_check_catches_a_word_joining_two_values():
    from family_site.fm.i18n import unmarked

    assert any("' of '" in x for x in unmarked("<script>s.textContent=k+' of '+n;</script>"))


def test_the_page_never_says_where_a_photo_was_taken(tmp_path):
    """Matt, 24 Dec 2026: no one needs to know. Places only pick doodles and help with captions."""
    from family_site.fm.build import build, ict_today

    data = build(ict_today(), tmp_path)
    assert sum(len(n["photos"]) for n in data["nodes"]) > 0
    assert not any("where" in n or any("place" in p for p in n["photos"]) for n in data["nodes"])
    page = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "data-place" not in page and '"near ' not in page


def test_day_title_does_not_repeat_itself():
    from family_site.job.days import label

    assert label({"t": "Ninh Binh", "s": "Ninh Binh, then south"}, "Hanoi") == "Ninh Binh, then south"
    assert label({"t": "To Saigon", "s": "Back to the city"}, "Saigon") == "To Saigon · Back to the city"


@pytest.mark.parametrize("today", ["2026-12-08", "2026-12-12", "2026-12-24", "2026-12-31", "2027-01-01"])
def test_stops_to_come_carry_only_a_month(tmp_path, no_weather, today):
    """Matt 24 Dec 2026: no exact day of a stop we haven't reached, nor the day we leave this one, anywhere in the
    page's data (it can be read by anyone). Includes days we board a night train or bus."""
    data = build(today, tmp_path)
    ahead = [n for n in data["nodes"] if "m" in n]
    assert ahead and all(len(n["m"]) == 7 and not {"first", "last", "leave"} & set(n) for n in ahead)
    assert all(m["d"] <= today for m in data["moments"] if len(m["d"]) == 10)
    rest = [{k: v for k, v in n.items() if k != "photos"} for n in data["nodes"]] + data["moments"]
    assert not [d for d in re.findall(r"20\d\d-\d\d-\d\d", json.dumps(rest)) if d > today]


def test_a_relatives_home_is_never_placed(monkeypatch):
    """The repo is public: near a family stay only the town's own area is kept, and no place name (review, 24 Dec)."""
    monkeypatch.setattr(PL, "FAMILY_STAYS", {"Atown": (10.0, 106.0)})
    monkeypatch.setattr(PL, "place_for", lambda *a: "near Somewhere")
    assert PL.where((10.21, 106.13), "2099-01-02", {}, {}) == ([10.0, 106.0], None)
    assert PL.where((10.6, 106.3), "2099-01-02", {}, {}) == ([10.6, 106.3], "near Somewhere")
    assert PL.where(None, "2099-01-02", {}, {})[0] is None


def test_the_family_stay_stops_short_of_halfway_to_saigon():
    from family_site.fm import geo

    town = PL.FAMILY_STAYS["Ben Tre"]
    assert geo.hav(town, (10.78, 106.70)) / 2 > PL.FAMILY_KM  # past halfway, a travel-day photo belongs to Saigon


def test_the_day_total_never_gives_the_distance_to_a_relatives_home(monkeypatch):
    monkeypatch.setattr(PL, "FAMILY_STAYS", {"Atown": (10.0, 106.0)})
    totals = [
        PL.trail({"2026-12-10": [("08:00", (10.8, 106.7)), ("12:00", home), ("18:00", (10.01, 106.02))]})
        for home in [(10.0, 106.0), (10.05, 106.0), (9.9, 105.9)]
    ]
    assert totals[0] and totals[0] == totals[1] == totals[2]


def test_a_day_trip_from_a_family_stay_keeps_its_name():
    from family_site.fm.build import day_check

    n = dict(kind="town", name="Ben Tre", cc="vn", lat=10.24, lon=106.38, _days={"2026-12-10": {"t": "My Tho"}})
    photos = [dict(date="2026-12-10", area=PL.area(PL.FAMILY_STAYS["Ben Tre"])) for _ in range(3)]
    assert day_check([n], photos) == {} and n["_days"]["2026-12-10"] == {"t": "My Tho"}


def test_every_new_photo_goes_through_the_family_stay_rule():
    for f in ("ingest.py", "seed_photos.py"):
        src = (Path(PL.__file__).parent / f).read_text(encoding="utf-8")
        assert "PL.where(" in src and "PL.area(" not in src and "PL.place_for(" not in src


def test_album_sync_looks_again_only_while_icloud_is_preparing_items():
    from family_site.paths import REPO

    steps = (REPO / ".github/workflows/album-sync.yml").read_text().split("\n      - ")
    again = next(i for i, step in enumerate(steps) if "album-sync.yml/dispatches" in step)
    assert "if: steps.ingest.outputs.waiting == 'true'" in steps[again]
    push, report = (
        next(i for i, step in enumerate(steps) if step.startswith(f"name: {name}"))
        for name in ("Commit and push", "Report remaining failures")
    )
    assert push < again < report, "publish what is ready first, and look again even when another item failed"
    assert steps[again].index("status=$status") < steps[again].index("/dispatches"), "never cancel a sync that waits"
    assert "waiting != 'true'" in steps[report], "one failed run, not one every few minutes while an item waits"


def test_an_old_town_is_found_by_its_own_name(monkeypatch):
    """GeoNames lists Phuket, not "Phuket Old Town"; a stop there still needs its pin. Its own listing wins."""
    from family_site.fm import places_auto

    towns = {
        "phuket": (75_000, 0, 7.891, 98.398, "Asia/Bangkok"),
        "lanta old town": (900, -1, 7.5, 99.1, "Asia/Bangkok"),
    }
    towns["lanta"] = (5_000, -2, 7.6, 99.0, "Asia/Bangkok")
    monkeypatch.setattr(places_auto, "_towns", lambda cc: towns)
    assert places_auto.find_town("Phuket Old Town", "th")["lat"] == 7.891
    assert places_auto.find_town("Lanta Old Town", "th")["lat"] == 7.5
    assert places_auto.find_town("Nowhere Old Town", "th") is None


def _trip(**last):
    """A made-up trip: Aland, Bland, back through Aland to Cland, whose beds aren't booked."""
    base = dict(leg="L", firm="fixed", how="🚌")
    stops = [
        base | dict(key="aland", place="Aland", first="2099-01-01", last="2099-01-03"),
        base | dict(key="bland", place="Bland", first="2099-01-04", last="2099-01-05"),
        base | dict(key="cland", place="Cland Old Town", first="2099-01-06", last="2099-01-08", how="🚐✈")
        | dict(firm="planned") | last,
    ]  # fmt: skip
    spot = {"aland": (18.0, 98.0), "bland": (19.0, 98.5), "cland": (8.0, 98.3)}
    P = {"start": {"lat": 51.0, "lon": 0.0}, "legs": {"L": {"cc": "th", "lat": 15.0, "lon": 100.0}}}
    P["stops"] = {k: {"lat": a, "lon": b} for k, (a, b) in spot.items()}
    return {"stops": stops}, P


VAN_THEN_FLIGHT = [
    {"mode": "van", "from": "Bland", "to": "Aland Airport", "at": "aland"},
    {"mode": "flight", "from": "Aland", "to": "Cland", "at": "cland"},
]


def test_a_booked_flight_is_on_the_map_before_its_bed_is(monkeypatch):
    """Matt, 2 Jan 2027: the flight to Phuket was booked and the map had neither. A ticket puts the stop on
    the map, and a journey with a change draws each part by its own mode."""
    from family_site.fm import build, geo

    raw, P = _trip(journey=VAN_THEN_FLIGHT)
    route = sanitise_route(raw, cut="2099-01-02")
    assert sanitise_route(route, cut="2099-01-02") == route
    assert route["stops"][2] == dict(
        key="cland", leg="L", place="Cland Old Town", firm="planned", how="🚐✈", booked=True, m="2099-01",
        hops=[{"how": "🚐", "to": "aland"}, {"how": "✈", "to": "cland"}],
    )  # fmt: skip
    n = build.build_nodes(route, P, "2099-01-01")[-1]
    assert (n["id"], n["mode"], n["end"], n["modes"]) == ("cland", "flight", "flight", ["van", "flight"])
    assert [(v["mode"], v["name"]) for v in n["via"]] == [("van", "Aland")]

    monkeypatch.setattr(geo, "load_cache", dict)
    monkeypatch.setattr(geo, "save_cache", lambda c: None)
    monkeypatch.setattr(geo, "leg_km", lambda a, b, mode, c: {"van": 100, "flight": 1000}.get(mode, 1))
    monkeypatch.setattr(geo, "leg_geo", lambda a, b, mode, c: [a, b] if mode == "van" else None)
    nodes = build.build_nodes(route, P, "2099-01-01")
    build.add_km(nodes, {})
    assert nodes[-1]["km"] == 1100
    assert nodes[-1]["via"][0]["geo"] == [(19.0, 98.5), (18.0, 98.0)] and "geo" not in nodes[-1]


def test_a_planned_stop_with_no_ticket_stays_off_the_map():
    from family_site.fm.build import build_nodes

    raw, P = _trip()
    route = sanitise_route(raw, cut="2099-01-02")
    assert "booked" not in route["stops"][2] and "hops" not in route["stops"][2]
    assert [n["id"] for n in build_nodes(route, P, "2099-01-01")][-1] == "bland"


@pytest.mark.parametrize(
    ("first", "how"),
    [
        ({"mode": "van", "from": "Bland", "to": "Acme depot", "at": ""}, "🚐✈"),  # a change off the route
        ({"mode": "car", "from": "Acme", "to": "Bland Airport", "at": "bland"}, "✈"),  # a ride to the airport
    ],
)
def test_a_journey_with_no_change_worth_drawing_is_one_flight(first, how):
    from family_site.fm.build import build_nodes

    raw, P = _trip(journey=[first, {"mode": "flight", "from": "Zed", "to": "Cland", "at": "cland"}], how="")
    route = sanitise_route(raw, cut="2099-01-02")
    assert "Acme" not in json.dumps(route) and "Zed" not in json.dumps(route)
    assert route["stops"][2]["how"] == how  # the booking, though the route's own words say nothing
    n = build_nodes(route, P, "2099-01-01")[-1]
    assert n["id"] == "cland" and n["mode"] == "flight" and "via" not in n


def test_a_flight_then_a_van_arrived_by_plane():
    from family_site.fm.build import build_nodes

    raw, P = _trip(journey=[VAN_THEN_FLIGHT[0] | {"mode": "flight"}, VAN_THEN_FLIGHT[1] | {"mode": "van"}])
    n = build_nodes(sanitise_route(raw, cut="2099-01-02"), P, "2099-01-01")[-1]
    assert (n["mode"], n["end"], n["via"][0]["mode"]) == ("flight", "van", "flight")


def test_a_rough_stop_with_a_ticket_still_shows_as_its_country():
    raw, P = _trip(journey=VAN_THEN_FLIGHT, firm="rough")
    assert "booked" not in sanitise_route(raw, cut="2099-01-02")["stops"][2]


def test_a_night_bus_that_ends_on_a_ferry_is_still_a_bus():
    """And the stop after it is drawn by the ride that follows the bus, which has its own stop."""
    from family_site.fm.build import build_nodes

    raw, P = _trip(
        journey=[
            {"mode": "bus", "from": "Bland", "to": "Zed", "at": ""},
            {"mode": "train", "from": "Zed", "to": "Cland", "at": "cland"},
        ]
    )
    raw["stops"][1] |= dict(key="acme-7", place="Night bus", how="🚌⛴")
    route = sanitise_route(raw, cut="2099-01-02")
    assert route["stops"][2]["how"] == "🚆"
    bus, town = build_nodes(route, P, "2099-01-01")[-2:]
    assert (bus["mode"], town["mode"]) == ("bus", "train")


@pytest.mark.parametrize(
    ("how", "main"), [("🚐✈", "flight"), ("🚐🚆", "train"), ("🚐🚌", "bus"), ("🚌", "bus"), ("", None)]
)
def test_a_journey_is_named_by_its_main_mode(how, main):
    from family_site.fm.build import main_mode

    assert main_mode(modes(how)) == main
