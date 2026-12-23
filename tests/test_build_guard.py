"""The build's privacy guard: hashes on the photos of the day are not booking numbers (23 Dec: v = 9c810782)."""

import json

from family_site.fm.build import potd_guard_view, privacy_hits

POTD = dict(
    k="2413b6f88c864a23",
    v="9c810782",
    lq="data:image/webp;base64,UklGRvIAAABXRUJQ123456789",
    date="2026-12-23",
    node="saigon",
)


def test_potd_hashes_are_not_scanned():
    view = potd_guard_view([POTD])
    assert view == [dict(date="2026-12-23", node="saigon")]
    assert privacy_hits(json.dumps(view)) == []


def test_potd_words_are_still_scanned():
    view = potd_guard_view([dict(POTD, node="VN123")])
    assert privacy_hits(json.dumps(view)) == ["VN123"]


def test_guard_still_catches_numbers_and_prices():
    assert privacy_hits("ref 6977058017 and £12") == ["6977058017", "£1"]
