"""Read the shared iCloud album's state without downloading anything: item count and newest item.

    ALBUM_TOKEN=... uv run album-status

Same CloudKit calls as the album-watcher Worker (worker/src/index.js), so you can check what it sees. Prints the
count, when the newest item was added and the change signature; never the token or any album address.
"""

import base64
import json
import os
import plistlib
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

CK = "https://ckdatabasews.icloud.com/database/1/com.apple.photos.cloud/production"
Q = "remapEnums=true&clientBuildNumber=2642Build18&clientMasteringNumber=2642Build18"
HEADERS = {"Content-Type": "text/plain", "Origin": "https://photos.icloud.com", "User-Agent": "family-site/0.1"}
COUNT_INDEX = "CPLAssetByAssetDateWithoutHiddenOrDeleted"
PAGE_RECORDS = 200  # the most iCloud gives in one page: 100 items, each an asset and its master
PAGES_AT_ONCE = 5


class IncompleteAlbum(RuntimeError):
    """The listing can't be trusted. Usually the album changed while it was read, so reading it again can work."""


def _post(url: str, body: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=HEADERS, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def _flt(name: str, value, kind: str) -> dict:
    return {"fieldName": name, "comparator": "EQUALS", "fieldValue": {"value": value, "type": kind}}


def signature(count: int, newest: str, modified: int) -> str:
    """What the Worker compares between checks: changes when items are added, removed or the newest is edited."""
    return f"{count}:{newest}:{modified}"


def resolve(token: str) -> tuple[str, str, dict]:
    """Anonymous access to the shared album: (base URL, query string, zone). Same calls photos.icloud.com makes."""
    r = _post(f"{CK}/public/records/resolve?{Q}", {"shortGUIDs": [{"value": token}]})["results"][0]
    if "anonymousPublicAccess" not in r:
        raise RuntimeError(f"album not public: {r.get('serverErrorCode')} (Sharing Options › Anyone with the Link)")
    apa = r["anonymousPublicAccess"]
    base = apa["databasePartition"].rstrip("/") + "/database/1/com.apple.photos.cloud/production/shared"
    return base, f"{Q}&publicAccessAuthToken={quote(apa['token'], safe='')}", r["zoneID"]


def lookup(token: str, record_names: list[str]) -> dict[str, dict]:
    """Fetch album records (e.g. CPLMaster) by name: {recordName: record}."""
    base, qs, zone = resolve(token)
    out: dict[str, dict] = {}
    for i in range(0, len(record_names), 50):
        body = {"records": [{"recordName": n} for n in record_names[i : i + 50]], "zoneID": zone}
        for rec in _post(f"{base}/records/lookup?{qs}", body).get("records", []):
            out[rec["recordName"]] = rec
    return out


def _count(base: str, qs: str, zone: dict) -> int:
    count_q = {
        "recordType": "HyperionIndexCountLookup",
        "filterBy": [
            {
                "fieldName": "indexCountID",
                "comparator": "IN",
                "fieldValue": {"value": [COUNT_INDEX], "type": "STRING_LIST"},
            }
        ],
    }
    count = _post(f"{base}/records/query?{qs}", {"query": count_q, "zoneID": zone})["records"][0]["fields"]
    return int(count["itemCount"]["value"])


def status(token: str) -> dict:
    base, qs, zone = resolve(token)
    n = _count(base, qs, zone)
    newest_q = {
        "recordType": "CPLAssetAndMasterByAddedDate",
        "filterBy": [_flt("direction", "DESCENDING", "STRING"), _flt("startRank", 0, "INT64")],
    }
    recs = _post(f"{base}/records/query?{qs}", {"query": newest_q, "zoneID": zone, "resultsLimit": 2})["records"]
    asset = next(x for x in recs if x["recordType"] == "CPLAsset")
    added = asset["fields"].get("addedDate", {}).get("value", 0)
    return {
        "count": n,
        "newest_added": datetime.fromtimestamp(added / 1000, UTC).isoformat(timespec="minutes"),
        "signature": signature(n, asset["recordName"], asset["modified"]["timestamp"]),
    }


def all_records(token: str) -> tuple[dict, dict]:
    """Every item in the album: ({asset recordName: CPLAsset}, {master recordName: CPLMaster}).

    Raises IncompleteAlbum rather than return a partial list, e.g. when photos are added or removed while it is read.
    """
    base, qs, zone = resolve(token)
    expected = _count(base, qs, zone)
    assets: dict[str, dict] = {}
    masters: dict[str, dict] = {}

    def page(rank: int) -> list[dict]:
        q = {
            "recordType": "CPLAssetAndMasterByAddedDate",
            "filterBy": [_flt("direction", "ASCENDING", "STRING"), _flt("startRank", rank, "INT64")],
        }
        r = _post(f"{base}/records/query?{qs}", {"query": q, "zoneID": zone, "resultsLimit": PAGE_RECORDS})
        recs = r.get("records")
        if "serverErrorCode" in r or not isinstance(recs, list) or any("serverErrorCode" in x for x in recs):
            raise IncompleteAlbum("Incomplete album: invalid records page")
        return recs

    def keep(recs: list[dict]) -> int:
        before = len(assets)
        for r in recs:
            if r.get("recordType") == "CPLAsset":
                assets.setdefault(r["recordName"], r)
            elif r.get("recordType") == "CPLMaster":
                masters[r["recordName"]] = r
        return len(assets) - before

    # One page at a time takes over a minute, long enough for an upload to shift the list. The first page shows how many
    # items a page holds; the rest are asked for together.
    step = keep(page(0))
    if step:
        with ThreadPoolExecutor(PAGES_AT_ONCE) as pool:
            for recs in pool.map(page, range(step, expected, step)):
                keep(recs)
    # Then on from there until an empty page: hidden items are listed but not in the count.
    for _ in range(500):
        recs = page(len(assets))
        if not recs:
            break
        if not keep(recs):
            raise IncompleteAlbum("Incomplete album: pagination stalled")
    else:
        raise IncompleteAlbum("Incomplete album: pagination limit reached")
    # The index counts visible assets, not masters. Never infer deletions from a partial or changing listing.
    visible = [a for a in assets.values() if is_live(a)]
    if len(visible) != expected or _count(base, qs, zone) != expected:
        raise IncompleteAlbum("Incomplete album: visible count changed or does not match the listing")
    if any(master_of(a) not in masters for a in visible):
        raise IncompleteAlbum("Incomplete album: missing master")
    return assets, masters


def master_of(asset: dict) -> str | None:
    return asset["fields"].get("masterRef", {}).get("value", {}).get("recordName")


def is_live(asset: dict) -> bool:
    f = asset["fields"]
    return not (f.get("isHidden", {}).get("value") or f.get("trashReason", {}).get("value"))


def meta(master: dict) -> dict:
    try:
        return plistlib.loads(base64.b64decode(master["fields"]["mediaMetaDataEnc"]["value"]))
    except Exception:
        return {}


def when(asset: dict, m: dict) -> tuple[datetime | None, str]:
    """Local time the photo was taken, and its UTC offset ('+07:00')."""
    ex = m.get("{Exif}", {})
    t, off = ex.get("DateTimeOriginal"), ex.get("OffsetTimeOriginal")
    if t:
        return datetime.strptime(t, "%Y:%m:%d %H:%M:%S"), off or ""
    ms = asset["fields"].get("assetDate", {}).get("value")
    tz = asset["fields"].get("timeZoneOffset", {}).get("value", 0) or 0
    if ms is None:
        return None, ""
    local = datetime.fromtimestamp(ms / 1000, UTC).replace(tzinfo=None) + timedelta(seconds=tz)
    return local, f"{tz // 3600:+03d}:{abs(tz) % 3600 // 60:02d}"


def gps(m: dict, asset: dict | None = None) -> tuple[float, float] | None:
    """EXACT location. Use in memory only (place name, area, trail km); never store or print it."""
    g = m.get("{GPS}", {})
    if "Latitude" not in g:
        try:
            loc = plistlib.loads(base64.b64decode(asset["fields"]["locationEnc"]["value"]))
            return loc["lat"], loc["lon"]
        except Exception:
            return None
    la = g["Latitude"] * (-1 if g.get("LatitudeRef") == "S" else 1)
    lo = g["Longitude"] * (-1 if g.get("LongitudeRef") == "W" else 1)
    return la, lo


def is_video(master: dict) -> bool:
    t = master["fields"].get("itemType", {}).get("value", "")
    return "movie" in t or "mpeg" in t


def album_token() -> str:
    """ALBUM_TOKEN (GitHub/Worker) or ICLOUD_ALBUM_TOKEN (Claude environment)."""
    return (os.environ.get("ALBUM_TOKEN") or os.environ.get("ICLOUD_ALBUM_TOKEN") or "").strip()


def main() -> None:
    token = album_token()
    if not token:
        sys.exit("ALBUM_TOKEN not set (Claude environment secret ICLOUD_ALBUM_TOKEN, or GitHub secret ALBUM_TOKEN)")
    print(json.dumps(status(token), indent=2))


if __name__ == "__main__":
    main()
