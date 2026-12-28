"""The stories in familymap/films.json: every photo is on the page, every word is in both languages, music is credited
and allowed, and each story fits its song (docs/films.md)."""

import json
import re
import shutil
import wave

import pytest

from family_site import photolist
from family_site.fm import films
from family_site.paths import DATA

FILMS = json.loads((DATA / "films.json").read_text())
PHOTOS = {p["file"].split(".")[0]: p for p in photolist.load()}
LIVE = json.loads((DATA / "live.json").read_text())
FREE = r"CC0 1\.0|CC BY(-NC)?(-SA)? [34]\.0|free for non-commercial use"


def walk(x):
    yield x
    for v in x.values() if isinstance(x, dict) else x if isinstance(x, list) else ():
        yield from walk(v)


@pytest.mark.parametrize("cc", FILMS)
def test_every_photo_is_on_the_page_and_clips_exist(cc):
    f = FILMS[cc]
    shots = [x for x in walk(f["scenes"]) if isinstance(x, dict) and "k" in x]
    assert len(shots) > 20
    for x in shots:
        assert x["k"] in PHOTOS and not PHOTOS[x["k"]].get("hide")
        if "play" in x:
            p = PHOTOS[x["k"]]
            assert p.get("pv") or LIVE.get(p["id"]), f"{x['k']} has nothing to play"
    assert len(f["card"]) == 3 and set(f["card"]) <= set(PHOTOS)


@pytest.mark.parametrize("cc", FILMS)
def test_words_are_in_both_languages_and_private_things_stay_out(cc):
    said = [x for x in walk({k: v for k, v in FILMS[cc].items() if k != "out"}) if isinstance(x, dict)]
    said = [x for x in said if {"en", "vi"} & set(x)]
    assert said
    for x in said:
        assert x.get("en", "").strip() and x.get("vi", "").strip(), x
        assert x["en"].count("{") == x["vi"].count("{"), x
        for s in (x["en"], x["vi"]):
            assert not re.search(r"[£$€]|\d{4,}(?<!2026)(?<!2027)(?<!2028)|\b\d{1,2}:\d\d\b|@", s), s


@pytest.mark.parametrize("cc", FILMS)
def test_the_song_fits_the_story_and_is_free_to_use_with_its_credit(cc):
    f = FILMS[cc]
    s = f["song"]
    assert sum(x["beats"] for x in f["scenes"]) == sum(b - a for a, b in s["use"])
    assert re.fullmatch(FREE, s["licence"]) or s["licence"].startswith("Ours")
    if s["by"] == "mobygratis":  # its licence: one unbroken stretch of the song, and a file kept off the public repo
        assert len(s["use"]) == 1 and not s["file"].startswith("http")
    credit = " ".join(x["en"] for x in walk(f["scenes"]) if isinstance(x, dict) and "en" in x)
    for word in (s["name"], s["by"], s["licence"]):
        assert word in credit, f"the end of the film must name {word}"


@pytest.mark.parametrize("cc", FILMS)
def test_songs_being_tried_are_free_to_use_and_stay_on_previews(cc):
    f = FILMS[cc]
    for x in f.get("tries", []):
        # free for a page that earns nothing; never ND, as a film is an adaptation of its song
        assert re.fullmatch(FREE, x["licence"])
        assert x["link"].startswith("https://")
        # mobygratis has its own licence: free for a page like ours, credited by that name alone
        assert (x["licence"] == "free for non-commercial use") == (x["by"] == "mobygratis")
        assert set(x["out"]) in ({"start"}, {"start", "midway"}) and all(
            re.fullmatch(r"[0-9a-f]{32}", k) for k in x["out"].values()
        )
    countries, legs = {cc: ["Vietnam", ""]}, {"x": {"cc": cc}}
    stops = [{"leg": "x", "first": f["landed"], "last": f["landed"]}]
    shown = {**f, "tries": [{"name": "a song"}]}
    today = "2100-01-01"
    assert "tries" in films.on_page({cc: shown}, stops, countries, legs, today, preview=True)[cc]
    assert "tries" not in films.on_page({cc: shown}, stops, countries, legs, today, preview=False)[cc]


@pytest.mark.parametrize("cc", FILMS)
def test_every_journey_on_the_map_follows_the_real_way(cc):
    ways = json.loads((DATA / "film-ways.json").read_text())
    f = FILMS[cc]
    said = " ".join(x["en"] for x in walk(f["scenes"]) if isinstance(x, dict) and "en" in x)
    for leg in (leg for x in walk(f["scenes"]) if isinstance(x, dict) for leg in x.get("way", [])):
        assert any(k.startswith(f"{leg[0]} {leg[1]} ") for k in ways["km"]), leg
    for s in (x for x in f["scenes"] if x.get("map")):
        towns = [s["from"], *s.get("via", []), s["to"]]
        by = [s["by"]] * (len(towns) - 1) if isinstance(s["by"], str) else s["by"]
        for a, b, how in zip(towns[:-1], towns[1:], by, strict=True):
            kind = {"plane": "air", "aeroplane": "air", "train": "rail", "boat": "river", "cablecar": "wire"}.get(
                how, "road"
            )
            straight = kind in ("air", "wire")
            assert len(ways[f"{a} {b} {kind}"]) >= (2 if straight else 5), f"run film {cc} --ways"
            assert straight or kind == "rail" or "OpenStreetMap" in said


@pytest.mark.parametrize("cc", FILMS)
def test_scenes_stay_long_enough_to_look_at(cc):
    f = FILMS[cc]
    for x in f["scenes"]:
        assert x["beats"] * f["song"]["bp"] >= 1.9, x


@pytest.mark.parametrize("cc", FILMS)
def test_every_scene_starts_on_the_first_or_third_beat_of_a_bar(cc):
    assert not [x for x in FILMS[cc]["scenes"] if x["beats"] % 2]


@pytest.mark.parametrize("cc", FILMS)
def test_no_photo_appears_twice_except_the_clip_that_opens_and_ends_the_film(cc):
    ks = [x["k"] for s in FILMS[cc]["scenes"][:-1] for x in walk(s) if isinstance(x, dict) and "k" in x]
    assert len(ks) == len(set(ks))


def test_a_slide_starts_on_the_old_picture_and_ends_on_the_new_one():
    np = pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    from family_site.film import look

    old, new = (np.full((look.H, look.W, 3), v, "u1") for v in (50, 200))
    for up in (False, True):
        assert abs(look.slide(old, new, 0.0, up).mean() - 50) < 2
        assert (look.slide(old, new, 1.0, up) == new).all()


def test_a_flick_shows_every_photo_and_then_its_last_words():
    pytest.importorskip("cv2")
    from family_site.film import scenes
    from family_site.film.make import Film

    f = Film("vn", "en")
    for s in (s for s in f.scenes if isinstance(s, scenes.Flick)):
        lands = s.spec.get("land", [])
        assert len(lands) == len(s.spec["flick"]) and lands == sorted(lands)
        assert lands[-1] < s.spec.get("after_at", s.spec["beats"]) < s.spec["beats"] + 0.1


@pytest.mark.parametrize("cc", FILMS)
def test_the_finished_films_are_named(cc):
    out = FILMS[cc].get("out", {})
    for lang in {"en", "vi"} & set(out):
        assert all(re.fullmatch(r"[0-9a-f]{32}", out[lang][k]) for k in ("big", "small", "lite"))
        assert 30 <= out[lang]["s"] <= 240
    if out:
        assert all(re.fullmatch(r"[0-9a-f]{32}", out[k]) for k in ("trailer", "share", "poster"))


def test_a_film_has_an_address_that_a_chat_can_show():
    assert films.path(["Costa Rica", "🇨🇷"]) == "costa-rica"
    page = films.share_page(["Vietnam", "🇻🇳"], {"path": "vietnam", "out": {"share": "a" * 32}})
    assert f'og:image" content="{films.SITE}/_blob/{"a" * 32}"' in page
    assert "Our Vietnam film 🇻🇳" in page and 'location.replace("/?film=vietnam")' in page


def test_the_numbers_at_the_end_are_counted_from_the_page():
    pytest.importorskip("cv2")
    from family_site.film.make import Film

    f = Film("vn", "vi")
    n = f.facts()
    assert n["days"] == n["nights"] + 1
    a, b = FILMS["vn"]["days"]
    here = [p for p in PHOTOS.values() if a <= p["date"] <= b and not p.get("hide")]
    assert 0 < n["photos"] + n["videos"] <= len(here)
    assert 2000 < n["km"] < 6000 and n["places"] >= 5
    assert f.num(3500) == "3.500" and Film("vn", "en").num(3500) == "3,500"


def test_one_map_after_another_carries_on_from_the_one_before():
    pytest.importorskip("cv2")
    from family_site.film import scenes
    from family_site.film.make import Film

    f = Film("vn", "en")
    pairs = [(a, b) for a, b in zip(f.scenes, f.scenes[1:], strict=False) if type(a) is type(b) is scenes.Map]
    assert pairs
    for a, b in pairs:
        b.ready()
        assert b.v0 is a.v1


def test_close_up_maps_swap_in_the_detailed_islands_and_coast():
    pytest.importorskip("cv2")
    from family_site.film import atlas

    new = atlas.shapes()
    close, page = atlas.close_up(), atlas.countries()
    for _, island in new["land"]:
        spot = [float(v) for v in island.mean(0)]
        here = [p for _, p in close if atlas.cv2.pointPolygonTest(p.astype("f4"), spot, False) > 0]
        assert len(here) == 1 and here[0] is island
    size = lambda p: abs(atlas.cv2.contourArea(p.astype("f4")))  # noqa: E731
    main = [max((p for c, p in x if c == "vn"), key=size) for x in (page, close)]
    assert size(main[1]) == pytest.approx(size(main[0]), rel=0.01)  # one stretch of coast changed, not the country
    assert len(main[1]) > len(main[0])


def test_small_places_are_named_only_on_close_ups():
    pytest.importorskip("cv2")
    from family_site.film import scenes
    from family_site.film.make import Film

    f = Film("vn", "en")
    for m in (s for s in f.scenes if isinstance(s, scenes.Map)):
        small = {k for k, _ in f.seen(m) if f.towns[k].get("minor")}
        assert not small or m.spec["close"] > 40


def test_a_boomerang_clip_turns_round_at_both_ends_without_a_pause():
    from family_site.film.steps import there_and_back

    assert [there_and_back(i, 4) for i in range(10)] == [0, 1, 2, 3, 2, 1, 0, 1, 2, 3]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_a_film_can_start_part_way_into_its_song(tmp_path, monkeypatch):
    np = pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    from family_site.film import media

    # silent for 4 beats, then sound: a cut from beat 4 is loud from its own first beat
    x = np.zeros(48000 * 6, "i2")
    x[48000 * 2 :: 2] = 20000
    x[48000 * 2 + 1 :: 2] = -20000

    def write(path, data):
        with wave.open(str(path), "wb") as w:
            w.setparams((1, 2, 48000, 0, "NONE", ""))
            w.writeframes(data.tobytes())

    write(tmp_path / "in.wav", x)
    monkeypatch.setattr(media, "song_file", lambda name: tmp_path / name)
    secs = media.song({"file": "in.wav", "b0": 0.0, "bp": 0.5, "use": [[4, 12]], "fade": 1}, tmp_path / "out.wav")
    assert secs == 4.0
    with wave.open(str(tmp_path / "out.wav")) as w:
        y = np.frombuffer(w.readframes(w.getnframes()), "i2").reshape(-1, 2)
    assert abs(len(y) / 48000 - 4) < 0.01 and np.abs(y[0]).max() < 100 and np.abs(y[4800:9600]).mean() > 5000


LEGS = {"Vietnam": {"cc": "vn"}, "Cambodia": {"cc": "kh"}}
STOPS = [
    {"leg": "Vietnam", "first": "2099-12-02", "last": "2099-12-12"},
    {"leg": "Vietnam", "first": "2099-12-13", "last": "2099-12-27"},
    {"leg": "Cambodia", "first": "2099-12-28", "last": "2100-01-02"},
]


def film(last):
    words = dict(name="n", by="b", link="l", licence="CC0")
    return {
        "landed": "2099-12-03",
        "days": ["2099-12-02", last],
        "card": [],
        "out": {"en": {}, "vi": {}},
        "song": words,
    }


@pytest.mark.parametrize(
    ("last", "today", "shown"),
    [
        ("2099-12-28", "2099-12-28", False),  # still the day we leave
        ("2099-12-28", "2099-12-29", True),
        ("2099-12-23", "2099-12-29", False),  # a trial made while we were there
    ],
)
def test_a_film_shows_only_when_the_country_is_finished_and_all_in_it(last, today, shown):
    f = {"vn": film(last)}
    assert ("vn" in films.on_page(f, STOPS, {"vn": ["Vietnam", ""]}, LEGS, today, preview=False)) is shown
    assert "vn" in films.on_page(f, STOPS, {"vn": ["Vietnam", ""]}, LEGS, today, preview=True)


def test_a_film_that_ends_at_the_border_may_show_the_day_we_leave():
    f = {"vn": {**film("2099-12-28"), "until": "2099-12-28T13:00"}}
    legs = {"vn": ["Vietnam", ""]}
    assert "vn" in films.on_page(f, STOPS, legs, LEGS, "2099-12-28", preview=False)
    assert "vn" not in films.on_page(f, STOPS, legs, LEGS, "2099-12-27", preview=False)


def test_a_film_is_due_the_day_after_we_leave_until_it_is_finished():
    due = lambda f, today: [s["cc"] for s in films.due(f, STOPS, LEGS, today)]  # noqa: E731
    assert due({}, "2099-12-28") == []
    assert due({"vn": film("2099-12-23")}, "2099-12-29") == ["vn"]
    assert due({"vn": film("2099-12-28")}, "2099-12-29") == []
    assert due({"vn": film("2099-12-28")}, "2100-01-04") == ["kh"]


def test_the_trial_on_file_stays_off_the_real_page():
    route = json.loads((DATA / "route.json").read_text())["stops"]
    legs = json.loads((DATA / "places.json").read_text())["legs"]
    vn = {"vn": FILMS["vn"]}
    stay = next(s for s in films.stays(route, legs) if s["cc"] == "vn")
    if vn["vn"]["days"][1] < stay["leave"]:
        assert not films.on_page(vn, route, {"vn": ["Vietnam", ""]}, legs, "2099-06-01", preview=False)


@pytest.mark.parametrize("lang", ["en", "vi"])
@pytest.mark.parametrize("cc", list(FILMS))
def test_every_word_is_finished_and_stays_long_enough_to_read(cc, lang):
    """A shorter scene once cut "December 2026" off while it was still being written."""
    pytest.importorskip("cv2")
    from family_site.film.make import Film

    f = Film(cc, lang)
    said = [t for t, _, _ in f.reads()]
    for s in FILMS[cc]["scenes"]:  # nothing written is left out of the check
        for x in (s.get("title"), s.get("under"), s.get("after"), s.get("say"), s.get("credits")):
            assert not x or x[lang] in said
    assert f.unread() == []


def test_a_scene_too_short_for_its_words_is_caught():
    pytest.importorskip("cv2")
    from family_site.film.make import Film

    f = Film("vn", "en")
    m = next(s for s in f.scenes if s.spec.get("under"))
    assert not any("December" in x for x in f.unread())
    m.len = 5.0
    assert any("December" in x for x in f.unread())
