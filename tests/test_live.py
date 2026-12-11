"""Live Photos (Matt, 11 Dec 2026): the build marks a photo with its clip (lv) and fit (lf); videos never get one."""

from family_site.fm import build as B
from family_site.live import has_clip


def _node():
    return {"id": "x", "kind": "town", "first": "2026-12-05", "last": "2026-12-06", "lat": 23.0, "lon": 105.0}


def test_live_clip_and_fit_reach_the_page(monkeypatch):
    files = {
        "live.json": {"A": "a" * 32, "V": "b" * 32},
        "live-fit.json": {"a" * 32: [1.02, 0.01, 0.0], "b" * 32: [1.0, 0.0, 0.0]},
    }
    real = B._load
    monkeypatch.setattr(B, "_load", lambda name, d: files.get(name, real(name, d)))
    photos = [
        {
            "id": "A",
            "file": "a.jpg",
            "date": "2026-12-05",
            "taken": "2026-12-05T10:00:00",
            "off": "+07:00",
            "p": "c" * 32,
        },
        {
            "id": "V",
            "file": "v.jpg",
            "date": "2026-12-05",
            "taken": "2026-12-05T11:00:00",
            "off": "+07:00",
            "p": "d" * 32,
            "video": "v.mp4",
            "pv": "e" * 32,
        },
        {
            "id": "S",
            "file": "s.jpg",
            "date": "2026-12-05",
            "taken": "2026-12-05T12:00:00",
            "off": "+07:00",
            "p": "f" * 32,
        },
    ]
    nodes = [
        {"id": "s", "kind": "start", "first": "2026-12-02", "last": "2026-12-02", "lat": 51.5, "lon": 0.0},
        _node(),
    ]
    B.assign_photos(nodes, photos, "2026-12-11", set(), set())
    got = {p["file"]: p for p in nodes[1]["photos"]}
    assert got["a.jpg"]["lv"] == "a" * 32 and got["a.jpg"]["lf"] == [1.02, 0.01, 0.0]
    assert "lv" not in got["v.jpg"], "a video never gets a Live Photo clip"
    assert "lv" not in got["s.jpg"] and "lf" not in got["s.jpg"]


def test_only_live_photos_have_a_clip():
    assert has_clip({"fields": {"itemType": {"value": "public.heic"}, "resOriginalVidComplRes": {}}})
    assert not has_clip({"fields": {"itemType": {"value": "public.heic"}}})
    assert not has_clip({"fields": {"itemType": {"value": "com.apple.quicktime-movie"}, "resOriginalVidComplRes": {}}})
