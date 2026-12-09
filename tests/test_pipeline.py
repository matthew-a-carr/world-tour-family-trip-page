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
