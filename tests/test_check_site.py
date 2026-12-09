from pathlib import Path

from family_site.album import signature
from family_site.check_site import check
from family_site.paths import SITE


def _site(tmp_path: Path, html: str = "<p>hi</p>") -> Path:
    for name, body in {"index.html": html, "geo.json": "{}", "_headers": "", "robots.txt": ""}.items():
        (tmp_path / name).write_text(body)
    return tmp_path


def test_clean_site_passes(tmp_path):
    n, errs = check(_site(tmp_path))
    assert (n, errs) == (4, [])


def test_album_link_and_token_fail(tmp_path):
    site = _site(tmp_path, "see https://photos.icloud.com/shared/album/x and SECRETTOKEN123")
    _, errs = check(site, "SECRETTOKEN123")
    assert any("album link" in e for e in errs)
    assert any("album token" in e for e in errs)


def test_media_and_missing_fail(tmp_path):
    (tmp_path / "a.jpg").write_bytes(b"x")
    _, errs = check(tmp_path)
    assert "a.jpg: media belongs in R2, not git" in errs
    assert "missing site/index.html" in errs


def test_real_site_passes():
    _, errs = check(SITE)
    assert errs == []


def test_signature_changes_with_count():
    assert signature(1, "a", 1) != signature(2, "a", 1)
