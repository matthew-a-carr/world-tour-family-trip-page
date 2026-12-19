"""One family-page run at a time. The nightly job starts in a new thread each night and a person may start one too;
the state they share (captions, translations, day names) is in the project folder, where the lock file lives.

    uv run run-lock acquire <who>   # exit 0 = you hold it; exit 1 = another run holds it (prints who and when): stop
    uv run run-lock release <who>   # at the end of the run, whatever happened
    uv run run-lock status

A lock older than 3 hours is stale (a run that died) and is taken over.
"""

import datetime as dt
import json
import sys

from family_site.paths import FAMILY_MAP

STALE_H = 3


def read():
    try:
        return json.loads((FAMILY_MAP / "run.lock").read_text())
    except FileNotFoundError, ValueError:
        return None


def main(argv: list[str] | None = None) -> None:
    a = sys.argv[1:] if argv is None else argv
    lock, now, cur = FAMILY_MAP / "run.lock", dt.datetime.now(dt.UTC), read()
    if a[:1] == ["acquire"] and len(a) == 2:
        if cur and cur["who"] != a[1]:
            age = (now - dt.datetime.fromisoformat(cur["at"])).total_seconds() / 3600
            if age < STALE_H:
                print("LOCKED by {} since {} ({:.1f} h)".format(cur["who"], cur["at"], age))
                sys.exit(1)
            print("taking over stale lock from {} ({:.1f} h old)".format(cur["who"], age))
        lock.write_text(json.dumps({"who": a[1], "at": now.isoformat(timespec="seconds")}))
        if read()["who"] != a[1]:
            print("LOCKED (lost a race)")
            sys.exit(1)
        print("lock held by", a[1])
    elif a[:1] == ["release"] and len(a) == 2:
        if cur and cur["who"] == a[1]:
            lock.unlink()
            print("released")
        else:
            print("not held by", a[1], "(nothing to release)")
    elif a[:1] == ["status"]:
        print(json.dumps(cur))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
