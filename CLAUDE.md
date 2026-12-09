# CLAUDE.md

Public family page for Matt and Tina's 2026–28 trip, on Cloudflare Pages + R2. Read `docs/how-it-works.md` first.

## Rules
- **Don't edit `site/index.html` or `site/geo.json` by hand.** They are build output of
  `travel-plan/family-map/build.py` in the Claude project folder (`/mnt/project-files/`). Change the template/data there,
  then run `scripts/build_site.sh`. The Claude artifact (5ATCrKSth9T8zL5ty326b9) is built from the same sources and
  runs in parallel: keep them identical.
- **Never commit media** (jpg/webp/avif/mp4). Photos and videos go to R2 via `scripts/sync_media.py`; the page loads them from `/_blob/<id>`.
- **PUBLIC page.** No hotels, booking refs, flight/bus/train numbers, times, prices, third-party names, email addresses,
  the iCloud album link, or anything with GPS. `scripts/check_site.py` must pass before any push.
- **Production = `main`** (GitHub Actions deploys it). Design, layout or caption-style changes go on a branch first: give
  Matt the preview link from the Actions run summary and merge only after he says go. Routine nightly updates push straight to `main`.
- **Infrastructure is Terraform in `infra/`**, applied by Actions on `main`. Never change Cloudflare by hand or with another
  tool (the Vercel `world-tour` CNAME is the one exception, see docs/setup.md); never run `terraform apply` locally. Don't remove `prevent_destroy` on the media bucket.
- Matt's rules for this page: every photo stays, full quality, no archiving or per-leg pages; days at a place, never
  nights; captions short and factual, no humour or AI-slop words; Vietnamese + English.
- Secrets come from GitHub Actions secrets or the Claude environment (`docs/setup.md`), never from files. Never print, log or
  commit them. That includes the iCloud album token (`ICLOUD_ALBUM_TOKEN` / `ALBUM_TOKEN`).
- Keep `docs/` current when setup, limits or the pipeline change. UK spelling.
