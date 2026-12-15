import datetime as dt

from family_site.notify import message, plan

NOW = dt.datetime(2026, 12, 10, 6, 0, tzinfo=dt.UTC)
P = [
    {"id": "a", "date": "2026-12-08"},
    {"id": "b", "date": "2026-12-09"},
    {"id": "c", "date": "2026-12-09", "video": 1},
]
DAYS = {"2026-12-09": {"t": "Da Nang", "s": "Morning arrival in Da Nang"}}
TR = {"Morning arrival in Da Nang": {"vi": "Sáng đến Đà Nẵng"}}


def test_first_run_only_records_what_is_there():
    assert plan(P, None, NOW) == ("baseline", [])


def test_nothing_new_sends_nothing():
    assert plan(P, {"ids": ["a", "b", "c"]}, NOW) == ("none", [])


def test_new_items_send_once_then_wait_for_the_gap():
    assert plan(P, {"ids": ["a"], "sent": None}, NOW)[0] == "send"
    recent = (NOW - dt.timedelta(minutes=40)).isoformat()
    assert plan(P, {"ids": ["a"], "sent": recent}, NOW) == ("wait", P[1:])
    old = (NOW - dt.timedelta(hours=3)).isoformat()
    assert plan(P, {"ids": ["a"], "sent": old}, NOW) == ("send", P[1:])


def test_message_counts_and_names_the_day_in_both_languages():
    assert message(P[1:], "en", DAYS, TR) == {
        "title": "📸 2 new photos and videos", "body": "Morning arrival in Da Nang", "url": "/#photos", "tag": "photos"
    }  # fmt: skip
    assert message(P[1:], "vi", DAYS, TR)["body"] == "Sáng đến Đà Nẵng"
    assert message(P[:1], "en", DAYS, TR) == {
        "title": "📸 1 new photo", "body": "Matt and Tina’s Race Across the World", "url": "/#photos", "tag": "photos"
    }  # fmt: skip
    assert message(P[2:], "vi", {}, {})["title"] == "🎬 1 video mới"


def test_a_tap_opens_the_page_at_the_first_of_the_new_photos():
    new = [{**P[1], "added": "2026-12-15T11:01Z"}, {**P[2], "added": "2026-12-15T09:01Z"}]
    assert message(new, "en", DAYS, TR)["url"] == "/#new=2026-12-15T09:01Z"
    assert message(P[1:], "en", DAYS, TR)["url"] == "/#photos"  # older items with no "added" still open the photos
