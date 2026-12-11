import json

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
        ("🚌 Long Phuong bus Saigon → Phnom Penh, 09:30 28 Dec", "🚌", ["bus"]),
        ("✈️ VN1827 SGN → PQC", "✈", ["flight"]),
        ("⛴️ Boat + van to Pakse 11:00, then 🚌 night bus to Vientiane", "⛴🚌", ["boat", "bus"]),
        ("🚍 Giant Ibis to Siem Reap", "🚌", ["bus"]),
        ("🚄 Fast train", "🚆", ["train"]),
        ("🛺 Tuk-tuk to the border", "🚗", ["car"]),
        ("Bus Phnom Penh → Siem Reap, ~08:00 31 Dec", "🚌", ["bus"]),
        ("Ferry then a minibus", "⛴🚐", ["boat", "van"]),
        ("Business class lounge", "", []),
        ("", "", []),
    ],
)
def test_route_mode_is_picked_up(how, want, mode):
    stop = dict(key="k", leg="L", place="P", first="2026-12-28", last="2026-12-30", firm="fixed", how=how)
    got = sanitise_route({"stops": [stop]})["stops"][0]["how"]
    assert got == want
    assert modes(got) == mode
