# CLAUDE.md

Public family page for Matt and Tina's 2026–28 trip, on Cloudflare Pages + R2. Read `docs/how-it-works.md` first.

## Rules
- **Don't edit `site/index.html` or `site/geo.json` by hand.** They are build output of
  `travel-plan/family-map/build.py` in the Claude project folder (`/mnt/project-files/`). Change the template/data there,
  then run `uv run build-site`. The Claude artifact (5ATCrKSth9T8zL5ty326b9) is built from the same sources and
  runs in parallel: keep them identical.
- **Never commit media** (jpg/webp/avif/mp4). Photos and videos go to R2 via `uv run sync-media`, then `uv run video-1080` / `uv run photo-hq` upgrade them in place (1080p video, 2048 px photos, Cloudflare only); the page loads them from `/_blob/<id>`.
- **PUBLIC page.** No hotels, booking refs, flight/bus/train numbers, times, prices, third-party names, email addresses,
  the iCloud album link, or anything with GPS. `uv run check-site` must pass before any push.
- **Production = `main`** (GitHub Actions deploys it). Design, layout or caption-style changes go on a branch first: give
  Matt the preview link from the Actions run summary and merge only after he says go. Routine nightly updates push straight to `main`.
- **Infrastructure is Terraform in `infra/`**, applied by Actions on `main`. Never change Cloudflare by hand or with another
  tool (the Vercel `world-tour` CNAME is the one exception, see docs/setup.md); never run `terraform apply` locally. Don't remove `prevent_destroy` on the media bucket.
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
- Keep `docs/` current when setup, limits or the pipeline change. UK spelling.
