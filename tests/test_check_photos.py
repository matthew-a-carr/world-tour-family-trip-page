from family_site.check_photos import problem, wanted

P = [
    {"id": "a", "file": "a.jpg", "date": "2026-12-08", "p": "1" * 32},
    {"id": "b", "file": "b.jpg", "date": "2026-12-09", "p": "2" * 32, "video": 1, "pv": "3" * 32},
    {"id": "c", "file": "c.jpg", "date": "2026-12-09", "video": 1},
]


def test_every_photo_video_and_clip_is_listed():
    got = wanted(P, {"a": "4" * 32, "zz": "5" * 32})
    assert ("1" * 32, "image/", "2026-12-08 a.jpg") in got
    assert ("3" * 32, "video/", "2026-12-09 b.jpg video") in got
    assert ("4" * 32, "video/", "2026-12-08 a.jpg live clip") in got
    assert ("5" * 32, "video/", "live clip zz") in got
    # a photo with no R2 id is a problem in itself, not skipped
    assert ("", "image/", "2026-12-09 c.jpg (no photo id)") in got
    assert ("", "video/", "2026-12-09 c.jpg video") in got


def test_problem_needs_200_the_right_type_and_some_bytes():
    assert problem((200, "image/webp", 1000), "image/") is None
    assert problem((404, "", 0), "image/") == "HTTP 404"
    assert problem((0, "", 0), "image/") == "HTTP no answer"
    assert problem((200, "text/html", 10), "image/") == "type text/html, expected image/*"
    assert problem((200, "video/mp4", 0), "video/") == "empty"
