# How it works

The family page ("Matt and Tina's Race Across the World") is one static page plus a photo/video store.
Mermaid diagrams of the whole flow: [architecture.md](architecture.md).

```
iCloud shared album
  │  album watcher Worker (Cloudflare, every 5 min): count + newest item changed?
  ▼  repository_dispatch album-changed
GitHub Actions album-sync.yml: uv run ingest
  │  new items → 2048 px WebP / 1080p video (no EXIF/GPS) → R2 bucket family-trip-media
  │  familymap/photos.json + trail.json (no exact GPS) → commit to main → start CI/CD
  ▼
GitHub Actions ci-cd.yml: check → build site/ from familymap/ → privacy check → (Terraform when infra changed) → Cloudflare Pages

Claude nightly job (23:03 ICT): captions + Vietnamese in the Claude project → uv run sync-inputs → familymap/ → push
```

## Pieces

| Piece | Where | What it does |
|---|---|---|
| Page inputs | `familymap/` | `template.html`, `places.json`, `captions.json`, `i18n.json`, `geo.json`, `km-cache.json`, `route.json` (sanitised), `days.json` (from the nightly job) and `photos.json` + `trail.json` (from album sync). |
| Photo list | `familymap/photos.json` | One entry per album item, keyed by its permanent iCloud master id: date/time taken, R2 ids, size, blurred preview, place name, rounded area (0.1°, ~11 km). **No exact GPS.** `trail.json` holds only km of day trips per day. |
| Build | `uv run build-site` (`src/family_site/fm/`) | Started as a port of the project's `family-map/build.py` (the repo is now the master). Runs in CI. `site/index.html` and `site/geo.json` are build output and not committed. |
| Media | R2 bucket `family-trip-media` | One object per photo/video, key = 32 hex (artifact asset id for older items, `sha256(content)[:32]` for new ones). Never in git. |
| Media server | `functions/_blob/[id].js` | Serves `/_blob/<id>` from R2 with Range support and year-long `immutable` caching. |
| Album watcher | `worker/src/index.js`, Terraform `infra/worker.tf` (cron every 5 min) | Reads the album's item count and newest item (no downloads). Any change is sent to GitHub as `repository_dispatch` `album-changed` at the next check. Needs the `WORKER_GITHUB_TOKEN` secret; without it the change is held and sent once the token is added. State in R2 `_state/album-watch.json`. |
| Album sync | `.github/workflows/album-sync.yml` → `uv run ingest` | Adds new album items (late uploads land on the day they were taken), drops removed ones, swaps in Photos edits (a new Live Photo key frame, crop or filter: the asset's edited still (HEIC if that is all iCloud has) and clip, or, when iCloud has only the recipe of a new key frame, that frame cut from the clip; if an edited copy sits beside the original, the newest copy wins), hides only an identical re-upload (same look, taken within 2 s), commits, then starts CI/CD. Safe to repeat; one run at a time. |
| Photo check | `.github/workflows/photo-check.yml` → `uv run check-photos` | Nightly at 04:37 ICT (or by hand): a HEAD request through `/_blob/` for every photo, video and Live Photo clip in `photos.json` and `live.json` (~1,300 now). Fails, naming each item's date and file, if one is missing, empty or the wrong type; GitHub then emails Matt. No secrets. |
| Prune media | `.github/workflows/prune-media.yml` → `uv run prune-media` | Daily at 03:47 ICT (or by hand, dry run by default): lists the media bucket and every R2 key named under `familymap/` on `main` and every other branch. An object no branch uses (an older render, an item taken out of the album) is marked in `_state/prune-marks.json`, then deleted once it has stayed unused for 14 days and was uploaded over 14 days ago. Never touches `_state/`. Stops without deleting if a run would remove more than 10% of the bucket, unless a manual run confirms the exact count. Logs only hash keys and sizes. |
| Nightly words | `uv run run-lock`, `day-photos`, `places-fill`, `day-names`, `captions`, `i18n-set` (`src/family_site/job/`, Claude nightly job) | One run at a time; what album sync added since the last run, and a day's pictures fetched from the site to look at; a place the route has gained saved to the project's places file; day names from the plan with other people's names left out; captions and place lines checked for anything the public page must not say; translations saved without replacing one that exists. They read and write the Claude project's `family-map/` folder, never this repo. |
| Nightly inputs | `uv run sync-inputs` (Claude nightly job) | Copies places, captions, Vietnamese, geo, photo of the day from the Claude project (not the template: the repo's is the master); writes the sanitised route (transport emoji only) and day names. |
| Route between nightlies | `uv run sync-inputs --route` (6:41 brief) | Right after the brief rebuilds route.json from the route's records, writes only the sanitised `familymap/route.json` and pushes it, so a booking made in the evening is on the map that morning, not the next night. |
| Add to home screen, notifications | [home-screen.md](home-screen.md), [notifications.md](notifications.md) | Install card and iPhone guide; opt-in push when new photos are live. |
| Live Photos | `src/family_site/live.py`, `familymap/live.json` | Each Live Photo's ~3 s clip, silent 1080p H.264 in R2 ({master id: key}); `ingest` adds new ones, `uv run live-photos` backfills. LIVE badge top left; clips lined up with their still (`live-fit.json`, `uv run live-photos --fit`); press and hold (or hover / tap the badge) plays it; plays once on arrival in the full-screen view. Regression: `tests/layout/live-photos.test.cjs` (badge position, hold, Android tab bar) and `tests/test_live.py`. |
| Country films | [films.md](films.md) | Once we have left a country, a card at its end opens our two to three minute film of it: real videos and photos, a hand-drawn map, and a full song, made with `uv run film` from `familymap/films.json`. |
| Pinch to zoom | `familymap/template.html` (`PZ`) | The page itself never zooms (`touch-action: pan-x pan-y` on html and body, Safari's `gesturestart` cancelled). Two fingers on a photo (feed, full-screen view, photo of the day) lift a copy of just that photo above the page, follow the fingers and spring back on release, like Instagram. Regression: `tests/layout/photo-zoom.test.cjs`. |
| Phone bar | `familymap/template.html` (`.jump`, `size()`) | The floating bar at the bottom shrinks to 86% after 10 px of scrolling down and returns to full size after 10 px up, at the top, or when a tab is tapped, like Instagram's. Only a `transform` moves. Reduced motion and laptops keep one size. Regression: `tests/layout/bar-shrink.test.cjs`. |
| Photo of the day | `familymap/potd.json`, picked by the Claude nightly job | Each day holds the photo of the day and a spare. The page follows the album, so when the chosen photo is taken out of it the next build shows the spare, and `day-photos new` prints `POTD_GONE` so that the nightly job picks again. Older days hold one file name and have no spare. Tests: `tests/test_potd.py`. |
| Photo of the day swipe | `familymap/template.html` | Four cards: the top one, the older and newer photo already drawn behind it, and one still flying to the back. Its animations must stay plain keyframes: iPhones run a CSS `linear()` spring on the page's own thread, where it stutters. The map above the feed is drawn only when it changes (its pulsing dot is an element, `#hdot`), because a map redrawn every frame slows the swipe. Regression: `tests/layout/potd-swipe.test.cjs`. |
| Headers | `site/_headers`, `site/robots.txt` | `noindex`, no referrer, HTML never cached. |
| Tooling | `src/family_site/`, `pyproject.toml`, `uv.lock` | Python 3.14 via uv: `build-site`, `check-site`, `ingest`, `sync-inputs`, `album-status`, plus one-offs `seed-photos`, `sync-media`, `video-1080`, `photo-hq`. |

## Day names follow the photos

Day headings come from the day-by-day plan (`days.json`), but the photos win: if a day's title is a day-trip town (more
than 10 km from where we stay) and 3+ photos that day were all taken more than 10 km from it, the build shows the stay
town instead and prints `DAY CHECK:` (Matt, 10 Dec 2026: Hoi An was planned for the 10th, we went on the 11th). The
nightly job then writes the real day name into the project's `family-map/days-extra.json`, which overrides the plan.
Where we sleep still comes only from the route.

On a travel day the photos are split between the stop we left and the one we reached, so the day shows twice. Each part
has its own caption, stored as `"<date>@<stop key>"` in `captions.json` and listed separately by `uv run captions todo`.
A part without one shows the day's caption only if the other part doesn't: the same words never appear twice.

## Photo place names

`geo.tidy_place` turns GeoNames names into ones a reader knows: Saigon's districts are numbers ("near District 1", from
"Quận Một"), and a few sights get their usual English name.

At a relative's home (`FAMILY_STAYS` in `photolist.py`) a photo within 33 km of the town keeps only the town's own area
and no place name, and `trail.json` measures from the town, so nothing in this public repo says where the home is. Add a
town there the day before the stay starts, not earlier: until then the repo shows only the month of a stop.

The page never shows or holds them (Matt, 24 Dec 2026): the build uses them to pick doodles, then drops them, and stops
if one is left in the page data. The nightly job reads them from `photos.json` when it writes captions.

## How it knows what's new

Each album item has a permanent iCloud master record id. `photos.json` lists the ids already on the page; anything in the
album that isn't listed is new, anything listed that isn't in the album any more is dropped. The date comes from the
photo's own "taken" time and offset, so a photo uploaded days later goes on the right day.
On overnight train and bus journeys, boarding-day photos stay in the departure stop's gallery with their original date.

Before changing the list, ingest checks every visible item has a master and the visible count matches iCloud both
before and after pagination. The album's pages are read five at a time (about 20 s in all). Photos that arrive meanwhile
make the read incomplete: ingest then reads the whole album again, up to four more times with longer waits (`LISTING_WAITS`). If the
album still hasn't settled, the run stops with nothing changed. Removing 10 or more items or at least 10% of the list
also stops automatic sync. Check the album first, then run **Album sync** manually with the exact removal count
in `confirm_removals` (locally, set `CONFIRM_REMOVALS`). This never overrides an incomplete read.

If individual uploads or Live Photo clips fail, `ingest` saves successes and exits with code 3. Album sync tries
once more after 15 seconds with fresh links, skipping completed items. If failures remain, the workflow pushes
successful changes, starts CI/CD for them and marks the sync failed. A new item whose files iCloud is still making
(they follow within minutes) is not a failure: the run stays green and starts another sync four minutes later. It becomes
one if the files are still missing an hour after the upload or edit (`ICLOUD_GRACE`). While an item waits, other failed
items are tried again with it, and only the last run is marked failed. A daily run at 03:17 ICT catches missed
changes and missing clips even when nobody adds another photo.

## CI/CD

`.github/workflows/ci-cd.yml`, on every push, on `workflow_dispatch` (album sync starts it) and daily at 00:05 ICT
(so "today" moves on):

One `check` job does the lot on an ordinary run (kept short so a change is live sooner; the repo is public, so Actions minutes are free):

| Step | When |
|---|---|
| `uv sync --locked`, ruff, pytest, `uv run build-site`, `uv run check-site`, Function and Worker tests | every run |
| Browser layout + Live Photos tests (`tests/layout/`) | when anything but data changed (template, doodles, build code, tests, workflows, and the words on the page: captions, Vietnamese, day names, place lines, so the nightly push is tested before it deploys), on the daily 00:05 rebuild, on a new branch, or a hand-started run with **full** ticked. Not when only data changed (photo list, Live Photo lists, route, km cache, photo of the day, docs), as on most album syncs |
| Deploy (`.github/actions/deploy`): preview on a branch (URL in the run summary), production on `main`, then `notify-photos` | every run, in the `check` job |
| Terraform (`infra` job: plan on branches, apply on `main`), then a separate `deploy` job | only when `infra/`, `worker/` or `.github/` changed, on a new branch, or **full** (not on the 00:05 rebuild unless one of those changed) |
| Dependabot branches | checks, tests and browser tests only: Dependabot's runs get no Actions secrets, so no Terraform and no preview deploy (both run on `main` after the merge) |

The first step of the run ("What changed") compares this commit with the last green CI/CD run on the same branch and
writes "Layout tests: … · Terraform: …" and the commit it compared with in the run summary. Comparing with the last
green run, not the previous push, matters because of how runs queue: one run per branch at a time, and GitHub keeps
only the newest waiting run and cancels the others (an album sync often replaces a waiting nightly or code push). The
newer run then still tests and applies everything the cancelled ones would have. A failed run's changes are also
covered again by the next run.

On a branch a newer push also stops the running run (only the latest preview matters). `main` never stops a running
run: a half-done Terraform apply (the R2 state has no lock) or production deploy is worse than waiting a few minutes.
Album sync is one run at a time across the repo and never stops a running ingest; a waiting one that gets replaced
loses nothing, because each ingest compares the whole album with `photos.json`. The one exception is a hand-started sync
with `confirm_removals`: if it was replaced while waiting, start it again.

**ffmpeg** (album sync and the layout tests) comes from `.github/actions/ffmpeg`, which keeps the Ubuntu packages in
the Actions cache. Only a new runner image downloads them again, and if the Ubuntu mirror stalls then, the last saved
set is used. The mirror is needed only when nothing is saved (GitHub drops a cache nobody has used for 7 days).

A photo update takes about 2 runner minutes instead of 8. If the daily layout run fails, GitHub emails Matt; fix forward.

"Today", the newest town and the photos change with no change to the code, so a layout that only fits today's content
fails on a later night. A test beside such content must try more than today's: the camera doodle test puts names of every
length, in both languages, into the newest stop at every width.

- **Previews** (design/theme): edit `familymap/template.html` on a `claude/<topic>` branch and push. The preview link is
  in the run summary (`https://<branch-with-dashes>.world-tour-family-trip-page.pages.dev`). Merge to `main` after Matt says go.
  `familymap/template.html` is the master (the Claude artifact became a "we've moved" page on 10 Dec 2026).
- **Dependabot** (`.github/dependabot.yml`): one grouped pull request a week (Mondays 06:00 ICT) for GitHub Actions
  (`ci(deps): …`) and one for uv packages (`build(deps): …`), plus security updates as soon as GitHub knows of one.
  A weekly Claude job merges it when CI is green, or fixes what it breaks, by the trip plugin's `dependabot-updates` skill.
- **CodeQL** (`.github/workflows/codeql.yml`): code scanning of the Python, the JavaScript (template, Functions, Worker) and
  the workflows on pushes to `main` that change code, on pull requests and weekly. Results: Security › Code scanning.
- Infrastructure lives only in `infra/` (Terraform). The one DNS record (`world-tour` CNAME on Vercel) is managed with Claude's Vercel connector.

## Nightly Claude job (captions and Vietnamese stay in Claude, Matt 9 Dec 2026)

Its steps are `jobs/family-page.md` in this repo (the scheduled task names a pointer file in the Claude project
folder, which sends the session here). Under the job's lock: captions and photo of the day for days that are over (rechecked when late photos land), `uv run i18n-todo`
(page text with no Vietnamese, from the repo build) → translate into the project's i18n.json →
`uv run sync-inputs` → pytest (includes the translation check) → commit `familymap/` → push to `main`. New photos show with no caption and in English
until that night's run.

## Transport emoji (11 Dec 2026)

The mode on the map, on the stops we've reached and in the journeys count comes from the "Getting there" of the route's record
for the stop we arrive at. "Next" and the coming-up cards show only the place and its month, not the transport.
`sync_inputs.transport()` keeps only the transport emoji, in order (`⛴ … then 🚌` = boat + bus).
Other emoji for the same thing are mapped to the page's own (🚍→🚌, 🚄→🚆, 🚕/🛺→🚗, 🚢→⛴, 🛵→🏍); with no emoji at all it
falls back to words (bus, coach, train, flight, ferry, minibus, taxi, motorbike). A stop with text but no mode prints
`MODE?`. The route reaches the page twice a day: the 6:41 brief (`--route`) and the 23:03 nightly (full sync).

A town still to come is on the map once its beds are booked (`firm: fixed`), or, for a `planned` one, once its way there is
(`booked`, 2 Jan 2027: a booked flight was missing because only the beds counted). A `rough` stop shows as its country,
ticket or not. The booked way is `journey` in the project's `route.json`, made from the booking records by the tools repo's
`route-check`, which also says at which stop of the route each part ends; its transport wins over the typed "Getting
there". When we change at another stop of the route, `hops` holds each part's emoji and the key of the stop it ends at,
never any other name; the map then draws each part its own way, with its own icon (a van by road, then a flight). A change
anywhere else is not drawn: the whole way is one line. A journey is named by its main mode (`main_mode`: a flight before a
train, boat, bus, van, car), a night train or bus by what we sleep on.

On the map every journey gets its transport icon (11 Dec 2026; before, legs under 70 px on screen had none, so the booked
Saigon → Phnom Penh bus showed no bus). Icons sit on or just beside their line, clear of town dots, names and other icons;
short legs get a smaller one; a leg under 26 px on screen shows one only where there is room. There and back between the
same towns by the same mode share one. Regression: `tests/layout/map-icons.test.cjs` (phones to laptops, "Where we are"
and "Whole trip") and `test_every_journey_in_the_route_has_a_mode_on_the_map`.

## Privacy

**Stops to come show only a month** (Matt, 24 Dec 2026), booked or not: no days, no countdown, and where we are now says
"Now" with no leaving date. `hide_dates` in `fm/build.py` takes the days out of the page's data, not just off the
screen, and the build stops if a day still to come is left in. Places we have been keep their dates.

**The repo holds no day after tomorrow either** (security review, 24 Dec 2026). `uv run sync-inputs`
(`sanitise_route`) keeps a stop's days only up to tomorrow, Vietnam time: a stop that starts later keeps only its month
(`"m": "2027-01"`), and the stop we're at, if its last night is tomorrow or later, keeps `last` = tomorrow and
`cont: true` (no leaving day yet). Tomorrow, not today, so the 00:05 rebuild and the next day's album syncs still work
without a nightly run; the 6:41 brief also re-syncs the route each morning. If syncs are missed for longer, the build
lets the last stop with days run on to today, so photos still land on a stop, and it stops ("PHOTO CHECK") if any
photo for the page would belong to none. `days.json` stops at tomorrow too. Night trains and buses are keyed
`night-train-<n>` / `night-bus-<n>`, because the plan's own keys named train numbers. The full plan stays in the
Claude project.

`uv run check-site` (and a test) fail if any `familymap/*.json`, the built page, any other tracked text file (code,
tests and docs are public too) or the messages of the commits being pushed name a day after tomorrow. It finds
`2099-01-12` (also with `/` or `.`, and inside timestamps), `12 Jan 2099` and `Jan 12, 2099`. A day and month with no year (taken as the nearest such day) counts only in commit messages. In a
file it isn't caught, because an old one would turn into a day to come as the year moves on: never write one that is
still ahead of us. Tests and examples use made-up places and years from 2090 on, which never count; the few real
days that say nothing about where we'll be (the trip's planned end in the template, Cloudflare's price change) are in
`ALLOWED` in `check_site.py`. CI passes the push's range as `COMMITS` (a new branch: everything it adds to `main`);
it runs after the push, so for commit messages it raises the alarm rather than stops it. Its errors never quote the
day or key they found, because Actions logs are public. Earlier versions of `route.json` are still in the git
history.

No hotels, refs, flight/bus numbers, times, prices or third-party names; towns only once fixed/started; photos are
re-encoded without EXIF/GPS; exact GPS is used in memory during ingest only (place name, area, trail km) and never
stored; the page never says where a photo was taken. The iCloud album link and token never appear in the repo (CI blocks them).

## The feed builds days as you reach them (12 Dec 2026)

At about 36 photos a day the trip ends near 14,000. Built all at once, a page that size took ~19 s to open on a mid-range
phone (measured with a 12,565-photo copy). So each day's post starts with only its first photo; the rest of that day's
slides are built when the post is within two screens of the viewport and stays there for a quarter of a second (`LZ` / `hyd()` in `template.html`; a jump down the page does not build the days it passes), and at once
if the day is tapped, opened in the viewer or holds photos that are new since the last visit. The same copy now opens in
~1.7 s. Nothing is archived or moved: every photo is on the one page at full quality (Matt's rule).
Regression: `tests/layout/lazy-feed.test.cjs`.

## Album sync must push what it processed (12 Dec 2026)

`ingest` writes `photos.json`, `trail.json`, `live.json`, `live-fit.json`, `media-hq.json` and `media-1080.json`. The
workflow stages all six, pulls with `--autostash` and **fails the run** if the push to `main` does not happen. Before,
the two Live Photo files were left unstaged, the pull refused, nothing was pushed and the run still went green, so a
morning's photos never reached the page (`test_album_sync_commits_every_file_ingest_writes`). The album's download links
expire after ~20 minutes, so during a big batch `ingest` fetches fresh ones every 10 minutes for the items still to do.
