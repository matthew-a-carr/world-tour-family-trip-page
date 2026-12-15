# New-photo notifications

Family can switch on one notification per batch of new photos ("📸 12 new photos", with the day's public name).
Added 10 Dec 2026 (Matt). No app store, no accounts: it is standard Web Push.

| Phone | Works where |
|---|---|
| Android (Chrome, Samsung Internet, Edge) | In the browser and in the installed app. |
| iPhone / iPad (iOS 16.4+) | Only in the home-screen app, so the switch is not shown in a Safari tab. Add to home screen first ([home-screen.md](home-screen.md)). |

## Pieces

| Piece | Where | What it does |
|---|---|---|
| Switch | `familymap/template.html` (end of the script) | "Get a ping when we add photos" note at the bottom of the page, plus a small card on the first two opens of the home-screen app. Asks the phone's permission only after a tap. `?push=show` previews it anywhere. |
| Service worker | `site/sw.js` | Shows the pushed notification and opens the page when tapped, at `/#new=<when the batch was added>`: the page scrolls to the first of those photos (Matt, 15 Dec; test `tests/layout/new-photos-jump.test.cjs`). Caches nothing. |
| Subscriptions | `functions/api/push.js` (`/api/push`) | Gives the public key, stores or forgets a subscription. Only real push services (Google, Apple, Mozilla, Microsoft) are accepted, only from our own page, 300 at most. |
| Sender | `uv run notify-photos` (`src/family_site/notify.py`), last step of the main deploy in `ci-cd.yml` | Compares `familymap/photos.json` with the ids already announced and sends one notification for the rest, in each phone's language. |

## State (private media bucket, `_state/push/`, never public)

- `vapid.json`: the key pair that signs our pushes. Made by the function on first use, so there is no manual step.
  The private half is a secret that lives only here (not in the repo, not in logs). Deleting the file makes a new
  pair and silently ends every existing subscription, so don't.
- `subs.json`: one entry per phone: push address, its two keys, language, date. No names, no IP addresses.
- `notified.json`: photo ids already announced and when the last notification went.
- `gone.json`: subscriptions the push service says are dead; the function removes them on its next write.

## Rules

- The first run only records what is already on the page (no notification).
- It sends only on deploys started by album sync, after the page is live. Nightly and scheduled rebuilds never send.
- At most one notification every 2 hours; photos that arrive sooner are counted in the next one.
- The text is a count plus the day's public name from `days.json` (the same one the page shows). No places from
  the photos, nothing private.
- A failed send never fails the deploy. Subscription addresses and the key are never printed.
- `uv run notify-photos` alone says what it would send; `--test` sends a test to every subscribed phone.
