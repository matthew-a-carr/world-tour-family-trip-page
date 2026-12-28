# CLAUDE.md

Public family page for Matt and Tina's 2026–28 trip, on Cloudflare Pages + R2. Read `docs/how-it-works.md` first.

## Rules
- **The page is built in CI from `familymap/`** (`uv run build-site`); `site/index.html` and `site/geo.json` are not committed.
  New album photos arrive by `uv run ingest` (GitHub Actions `album-sync.yml`, started by the Worker). Captions, Vietnamese,
  places and route come from the Claude project via `uv run sync-inputs` in the nightly job. **`familymap/template.html`
  in this repo is the master template** (since 10 Dec 2026 the Claude artifact 5ATCrKSth9T8zL5ty326b9 is only a
  "we've moved" page; the project's family-map/template.html is no longer used). New page text needs Vietnamese:
  `uv run i18n-todo` lists what's missing; translations are stored in the project's i18n.json (`uv run i18n-set`) and synced.
- **`familymap/photos.json` never holds exact GPS** (only a 0.1° area and a place name; `photolist.save` refuses `gps`).
- **Never commit media** (jpg/webp/avif/mp4). Photos and videos live in R2 (2048 px WebP, 1080p video); the page loads them from `/_blob/<id>`.
- **PUBLIC repo (Matt, 18 Dec 2026, so Actions stay free).** Everything here can be read by anyone: files, commit
  messages, pull request titles and text, and Actions logs. The page rules below apply to all of them. No ids of
  Claude threads, tasks or private pages (the attribution lines Claude adds to commits and pull requests are fine), no money, nothing from Gmail or the calendar; workflows must never print secrets.
  `main` has a ruleset (no force pushes, no deletion); direct pushes stay allowed for the nightly job and album sync.
- **PUBLIC page.** No hotels, booking refs, flight/bus/train numbers, times, prices, third-party names, email addresses,
  the iCloud album link, or anything with GPS. `uv run check-site` must pass before any push.
- **Production = `main`** (GitHub Actions deploys it). Design, layout or caption-style changes go on a branch first: finish
  and check them, then give Matt the preview link from the Actions run summary and merge only after he says go, through a
  pull request so GitHub deletes the branch on merge (Matt, 14 Dec: no branches left behind). Routine nightly updates
  push straight to `main`.
- **Right first time** (Matt, 22 Dec). Before a long job, tell Matt the plan. Before a preview link goes to him:
  - Look at the built page at phone and laptop width, light and dark, with the real photos. The family uses iPhones,
    often from the home screen, on poor signal: check touch, sideways panning, and a slow or failed download. Say what
    only a real iPhone can confirm.
  - For ingest and workflow changes, allow for `main` moving mid-run, a failed upload and a photo edited after it was added.
  - Run the tests for the change once, then the full suite (`uv run pytest` and `tests/layout/`) once at the end; run
    them again only after a fix. Changes that move or delete photos or data still get thorough checks.
- **Keep the photo of the day smooth** (Matt, 25 Dec: it must not regress). Nothing on the page may run every frame while
  it rests (no `requestAnimationFrame` loop, no canvas redrawn to pulse something): draw only when something changes. Animate
  only `transform` and `opacity`, never with a CSS `linear()` or `steps()` easing, which iPhones run on the page's own thread (the film card's
  `steps()` line is the one exception: it stops whenever its card is off screen).
  Never swap a photo on a card that shows. `tests/layout/potd-swipe.test.cjs` checks this; fix the page, never loosen the test.
- **Bigger or riskier changes get a second review** by a separate Claude session, without Matt asking: security, workflows,
  `infra/`, the Worker, the privacy checks, anything that moves or deletes photos or data, or a wide change. Not captions,
  photos, wording or looks. Claude judges which, and starts it, by the trip plugin's `change-review` skill.
  A change the reviewer signs off is merged without asking Matt, as the skill says (Matt, 25 Dec), except how the page
  looks or reads, and country films: those still wait for his go on the preview. A change with no review waits for his go too,
  except Dependabot's updates: the trip plugin's `dependabot-updates` skill finishes and merges those (and
  a revert of one that broke `main`), and he is not told or asked.
- **Infrastructure is Terraform in `infra/`**, applied by Actions on `main`. Never change Cloudflare by hand or with another
  tool (the Vercel `world-tour` CNAME is the one exception, see docs/setup.md); never run `terraform apply` locally. Don't remove `prevent_destroy` on the media bucket.
- **Cloudflare connector** (on Matt's Claude account): read only. Use it to check Pages deploys, the album watcher's
  logs and cron, and whether a `/_blob/` object exists in R2. Never deploy, upload, delete or change anything through it,
  and never touch API tokens; a hand fix to a broken page needs Matt's go first and a Terraform or CI change after.
- Matt's rules for this page: every photo stays, full quality, no archiving or per-leg pages; days at a place, never
  nights; captions short, based on what we did, witty but heartfelt (Matt, 9 Dec; replaces "factual, no humour"), no AI-slop words; Vietnamese + English.
- Secrets come from GitHub Actions secrets or the Claude environment (`docs/setup.md`), never from files. Never print, log or
  commit them. That includes the iCloud album token (`ICLOUD_ALBUM_TOKEN` / `ALBUM_TOKEN`).
- **Python = uv + the latest Python (3.14, `.python-version`).** All tooling is the `family_site` package in `src/`
  with entry points in `pyproject.toml`; run it with `uv run <command>`, add deps with `uv add`, commit `uv.lock`.
  No bare `python3`/`pip`, no loose scripts. Lint/format with `uv run ruff`, test with `uv run pytest`.
- **Album watcher Worker**: code in `worker/src/index.js` (JS, no build step); the script, bindings, secrets, cron and
  "no public URL" are Terraform in `infra/worker.tf` (applied on `main`). Never `wrangler deploy` it. Its state lives in R2 under `_state/` (never a 32-hex key). It must never
  log the album token or address.
- **The nightly job's steps are `jobs/family-page.md`** (instructions only, 25 KB at most; change them by pull request,
  never in the Claude project folder, whose `travel-plan/jobs/family-page.md` is only a pointer here).
- **Country films** (one per country, made and shown only once we have left it, for the whole stay; never started or published without Matt's go: each gets its own thread, branch and preview; Matt, 23 Dec): `docs/films.md`. The story is `familymap/films.json`, the
  finished videos live in R2, and the song must have a licence that lets us use it in full on a public page.
- **Claude skills** for this page live with the trip plugin in the private world-trip-tools repo (`plugins/trip/skills/`),
  changed only by pull request there; never as a claude.ai account skill, and never in this repo.
- Keep `docs/` current when setup, limits or the pipeline change. UK spelling.
- **Commit messages: Conventional Commits 1.0.0** (Matt, 14 Dec; https://www.conventionalcommits.org/en/v1.0.0/), for
  every commit and PR title, by people, Claude sessions, scheduled jobs and workflows. `type(scope): summary`: lower-case
  type, summary in the imperative, no full stop, about 72 characters at most; `!` after the type/scope (or a
  `BREAKING CHANGE:` footer) for anything that breaks the page or the pipeline. Allowed types:
  `feat` (something new on the page or in the tooling), `fix` (a bug), `content` (photos, captions, Vietnamese, route,
  places: the nightly job and album sync), `docs`, `style` (code formatting only; a design change is `feat` or `fix`),
  `refactor`, `perf`, `test`, `build` (uv, deps, lockfile), `ci` (Actions workflows), `chore` (anything else), `revert`.
  Scopes (optional): `page`, `map`, `feed`, `viewer`, `sidebar`, `potd`, `doodles`, `i18n`, `photos`, `ingest`,
  `worker`, `infra`, `deps`. E.g. `feat(sidebar): fold the laptop sidebar away until hovered`, `content(photos): album sync 2026-12-14T12:03Z`.
