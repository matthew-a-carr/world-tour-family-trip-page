"""Read the shared iCloud album's state without downloading anything: item count and newest item.

    ALBUM_TOKEN=... uv run album-status

Same CloudKit calls as the album-watcher Worker (worker/src/index.js), so you can check what it sees. Prints the
count, when the newest item was added and the change signature; never the token or any album address.
"""

import json
import os
import sys
import urllib.request
from datetime import UTC, datetime
from urllib.parse import quote

CK = "https://ckdatabasews.icloud.com/database/1/com.apple.photos.cloud/production"
Q = "remapEnums=true&clientBuildNumber=2642Build18&clientMasteringNumber=2642Build18"
HEADERS = {"Content-Type": "text/plain", "Origin": "https://photos.icloud.com", "User-Agent": "family-site/0.1"}
COUNT_INDEX = "CPLAssetByAssetDateWithoutHiddenOrDeleted"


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


def status(token: str) -> dict:
    base, qs, zone = resolve(token)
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
    newest_q = {
        "recordType": "CPLAssetAndMasterByAddedDate",
        "filterBy": [_flt("direction", "DESCENDING", "STRING"), _flt("startRank", 0, "INT64")],
    }
    recs = _post(f"{base}/records/query?{qs}", {"query": newest_q, "zoneID": zone, "resultsLimit": 2})["records"]
    asset = next(x for x in recs if x["recordType"] == "CPLAsset")
    n = int(count["itemCount"]["value"])
    added = asset["fields"].get("addedDate", {}).get("value", 0)
    return {
        "count": n,
        "newest_added": datetime.fromtimestamp(added / 1000, UTC).isoformat(timespec="minutes"),
        "signature": signature(n, asset["recordName"], asset["modified"]["timestamp"]),
    }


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
