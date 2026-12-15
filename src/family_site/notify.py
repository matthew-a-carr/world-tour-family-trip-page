"""Tell subscribed phones when new photos are on the page (Web Push; docs/notifications.md).

    uv run notify-photos            # say what would be sent, change nothing
    uv run notify-photos --send     # send one notification for the photos not announced yet
    uv run notify-photos --test     # send a test notification to every subscription

Runs at the end of the main deploy, so the photos are live before anyone taps. State is in the private media bucket
under _state/push/: vapid.json and subs.json (written by functions/api/push.js), notified.json (photo ids already
announced, here) and gone.json (subscriptions the push services say are dead; the function removes them).
The first run only records what is already on the page. At most one notification every GAP_H hours: photos that
arrive sooner are counted in the next one. Never prints a subscription address or the private key.
"""

import datetime as dt
import hashlib
import json
import sys

from family_site import r2
from family_site.paths import DATA

P = "_state/push/"
GAP_H = 2
SUBJECT = "https://world-tour.matthewcarr.dev"  # VAPID contact: the page itself, no email address
TEXT = {
    "en": {"p1": "📸 1 new photo", "pn": "📸 {n} new photos", "mix": "📸 {n} new photos and videos",
           "v1": "🎬 1 new video", "vn": "🎬 {n} new videos", "body": "Matt and Tina’s Race Across the World",
           "test": "🔔 Notifications are on", "testb": "You’ll get one of these when we add photos."},
    "vi": {"p1": "📸 1 ảnh mới", "pn": "📸 {n} ảnh mới", "mix": "📸 {n} ảnh và video mới",
           "v1": "🎬 1 video mới", "vn": "🎬 {n} video mới", "body": "Matt và Tina vòng quanh thế giới",
           "test": "🔔 Đã bật thông báo", "testb": "Bạn sẽ nhận một thông báo như thế này khi tụi mình thêm ảnh."},
}  # fmt: skip


def _load(key: str, default):
    raw = r2.get(P + key)
    try:
        return json.loads(raw) if raw else default
    except ValueError:
        return default


def message(new: list[dict], lang: str, days: dict, tr: dict) -> dict:
    """The notification for these new items: a count, and the public name of the newest day they belong to."""
    t = TEXT[lang]
    n, v = len(new), sum(1 for p in new if p.get("video"))
    title = (t["v1"] if n == 1 else t["vn"]) if v == n else t["mix"] if v else t["p1"] if n == 1 else t["pn"]
    day = (days.get(max(p.get("date", "") for p in new)) or {}).get("s", "")
    if lang != "en":
        day = (tr.get(day) or {}).get(lang, "") if day else ""
    # Matt 15 Dec: a tap opens the page at the first of these photos, not the start (the page reads #new=<added>)
    added = min((p["added"] for p in new if p.get("added")), default="")
    url = f"/#new={added}" if added else "/#photos"
    return {"title": title.format(n=n), "body": day or t["body"], "url": url, "tag": "photos"}


def plan(photos: list[dict], state: dict | None, now: dt.datetime) -> tuple[str, list[dict]]:
    """('baseline' | 'none' | 'wait' | 'send', new items). Pure, so it can be tested."""
    if state is None:
        return "baseline", []
    seen = set(state.get("ids", []))
    new = [p for p in photos if p["id"] not in seen]
    if not new:
        return "none", []
    last = state.get("sent")
    if last and now - dt.datetime.fromisoformat(last) < dt.timedelta(hours=GAP_H):
        return "wait", new
    return "send", new


def deliver(subs: dict, payload_for) -> tuple[int, list[str]]:
    """Send to every subscription. Returns (delivered, ids the push service says no longer exist)."""
    from pywebpush import WebPushException, webpush

    key = (_load("vapid.json", {}) or {}).get("private")
    if not key:
        print("no VAPID key yet (nobody has opened the notification switch)")
        return 0, []
    ok, gone = 0, []
    for sid, s in subs.items():
        try:
            webpush(
                subscription_info={"endpoint": s["endpoint"], "keys": s["keys"]},
                data=json.dumps(payload_for(s.get("lang", "en")), ensure_ascii=False),
                vapid_private_key=key,
                vapid_claims={"sub": SUBJECT},
                ttl=24 * 3600,
                headers={"Urgency": "normal", "Topic": "photos"},
                timeout=20,
            )
            ok += 1
        except WebPushException as e:
            code = getattr(e.response, "status_code", 0)
            if code in (404, 410):
                gone.append(sid)
            print(f"subscription {sid[:6]}: push service answered {code or 'no reply'}")
        except Exception as e:  # noqa: BLE001  one bad subscription must not stop the rest
            print(f"subscription {sid[:6]}: {type(e).__name__}")
    return ok, gone


def _subs() -> dict:
    dead = set(_load("gone.json", {}).get("ids", []))
    return {k: v for k, v in _load("subs.json", {}).get("subs", {}).items() if k not in dead}


def _mark_gone(gone: list[str]) -> None:
    if gone:
        ids = sorted(set(_load("gone.json", {}).get("ids", [])) | set(gone))
        r2.put_bytes(json.dumps({"ids": ids}).encode(), P + "gone.json")


def main() -> None:
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "--test":
        ok, gone = deliver(_subs(), lambda lg: {"title": TEXT[lg]["test"], "body": TEXT[lg]["testb"], "url": "/"})
        _mark_gone(gone)
        print(f"test sent to {ok} subscription(s), {len(gone)} dead")
        return
    photos = json.loads((DATA / "photos.json").read_text(encoding="utf-8"))
    days = json.loads((DATA / "days.json").read_text(encoding="utf-8"))
    tr = json.loads((DATA / "i18n.json").read_text(encoding="utf-8")).get("strings", {})
    now = dt.datetime.now(dt.UTC).replace(microsecond=0)
    state = _load("notified.json", None)
    action, new = plan(photos, state, now)
    print(f"{action}: {len(new)} new item(s)")
    if action in ("none", "wait") or arg != "--send":
        if new:
            print("would send:", message(new, "en", days, tr)["title"])
        return
    sent = (state or {}).get("sent")
    if action == "send":
        ok, gone = deliver(_subs(), lambda lg: message(new, lg, days, tr))
        _mark_gone(gone)
        print(f"sent to {ok} subscription(s), {len(gone)} dead")
        sent = now.isoformat()
    ids = sorted({p["id"] for p in photos})
    body = {"ids": ids, "sent": sent, "sha": hashlib.sha256("".join(ids).encode()).hexdigest()[:12]}
    r2.put_bytes(json.dumps(body).encode(), P + "notified.json")
