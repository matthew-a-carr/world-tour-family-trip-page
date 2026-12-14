"""Exercise the real album pagination and file writes without contacting iCloud or R2."""

import sys

import pytest

from family_site import album, ingest, live, photolist


@pytest.fixture
def sync(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["ingest"])
    for name in ("ALBUM_TOKEN", "CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"):
        monkeypatch.setenv(name, "test")
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.delenv("CONFIRM_REMOVALS", raising=False)
    for module, names in ((photolist, ("PHOTOS", "TRAIL")), (live, ("LIVE", "FIT")), (ingest, ("HQ", "V1080"))):
        for name in names:
            monkeypatch.setattr(module, name, tmp_path / getattr(module, name).name)
    monkeypatch.setattr(album, "resolve", lambda token: ("mock", "", {}))
    photolist.save([{"id": str(i)} for i in range(20)])
    live.save({"0": "clip"})

    def run(count, *pages):
        responses = iter(pages)

        def post(url, body):
            if body["query"]["recordType"] == "HyperionIndexCountLookup":
                return {"records": [{"fields": {"itemCount": {"value": count}}}]}
            return next(responses)

        monkeypatch.setattr(album, "_post", post)
        ingest.main()

    return run


def page(*ids):
    records = []
    for i in ids:
        fields = {"masterRef": {"value": {"recordName": str(i)}}, "assetDate": {"value": 1796601600000}}
        records.append({"recordType": "CPLAsset", "recordName": f"a{i}", "fields": fields})
        records.append({"recordType": "CPLMaster", "recordName": str(i), "fields": {}})
    return {"records": records}


@pytest.mark.parametrize(
    "last",
    [page(), {"serverErrorCode": "TRY_AGAIN"}, page(0), {"records": page(19)["records"][:1]}],
)
def test_incomplete_listing_never_writes(sync, tmp_path, monkeypatch, last):
    before = {p: p.read_bytes() for p in tmp_path.iterdir()}
    monkeypatch.setenv("CONFIRM_REMOVALS", "1")
    with pytest.raises(RuntimeError, match="Incomplete album"):
        sync(20, page(*range(19)), last, page())
    assert {p: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_complete_listing_allows_a_small_removal(sync):
    first = page(*range(10))
    first["records"][0]["fields"]["isHidden"] = {"value": 1}
    sync(19, first, page(*range(10, 20)), page())
    assert [p["id"] for p in photolist.load()] == sorted(str(i) for i in range(1, 20))
    assert live.load() == {}


def test_count_changed_during_pagination(sync, monkeypatch):
    counts = iter([19, 20])
    monkeypatch.setattr(album, "_count", lambda *args: next(counts))
    with pytest.raises(RuntimeError, match="Incomplete album"):
        sync(19, page(*range(1, 20)), page())
    assert len(photolist.load()) == 20


@pytest.mark.parametrize(("total", "removed"), [(20, 2), (200, 10)])
def test_bulk_removals_require_the_exact_count(sync, monkeypatch, total, removed):
    photolist.save([{"id": str(i)} for i in range(total)])
    monkeypatch.setenv("CONFIRM_REMOVALS", "3")
    with pytest.raises(SystemExit, match=f"{removed} removals"):
        sync(total - removed, page(*range(removed, total)), page())
    assert len(photolist.load()) == total
    monkeypatch.setenv("CONFIRM_REMOVALS", str(removed))
    sync(total - removed, page(*range(removed, total)), page())
    assert len(photolist.load()) == total - removed
