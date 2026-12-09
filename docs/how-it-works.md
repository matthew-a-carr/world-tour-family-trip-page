# How it works

The family page ("Matt and Tina's Race Across the World") is one static page plus a photo/video store.

```
iCloud shared album ──(nightly job, Claude)──▶ family-map/ in the Claude project folder
                                               │  fetch_photos.py: ≤1600px copies, EXIF/GPS stripped
                                               │  build.py: Route tab + captions + i18n ▶ index.html, geo.json
                                               ├──▶ Claude artifact 5ATCrKSth9T8zL5ty326b9 (current live page)
                                               └──▶ this repo
                                                     site/index.html, site/geo.json  (git → Cloudflare Pages)
                                                     photos/videos                   (wrangler → R2 bucket)
```

## Pieces

| Piece | Where | What it does |
|---|---|---|
| Page | `site/` | Plain HTML/CSS/JS, no framework. Built by `travel-plan/family-map/build.py` (same as the artifact), copied in by `scripts/build_site.sh`. |
| Media | R2 bucket `family-trip-media` | One object per photo/video. Key = the artifact's asset id (32 hex). Never in git. |
| Media server | `functions/_blob/[id].js` | Pages Function bound to R2 as `MEDIA`. Serves `/_blob/<id>` (the URL the page already uses) with Range support (videos stream on iOS) and `immutable` year-long caching. |
| Upload | `scripts/sync_media.py` | Uploads assets not yet in R2 (from `family-map/assets.json` + `family-map/photos/`), records ids in `media-uploaded.json`. |
| Headers | `site/_headers`, `site/robots.txt` | `noindex`, no referrer, HTML never cached so updates show at once. |

## CI/CD

- **CD = Cloudflare Pages Git integration.** No GitHub Action deploys anything.
  - Push to `main` → production (`world-tour.matthewcarr.dev`, ~1 min).
  - Push any other branch → a preview URL `<branch>.<project>.pages.dev`. Design/caption changes go on a branch, Matt checks the preview on his phone, then it's merged.
- **CI = `.github/workflows/check.yml`** on every push/PR: privacy guard and size limits (`scripts/check_site.py`), function syntax, script syntax. A failing check on a branch means don't merge.
- There is no build step on Cloudflare: `site/` is committed already built (the build needs the Claude project folder, which Cloudflare can't see).

## Nightly (once switched on; artifact keeps running in parallel)

The family page job (`travel-plan/jobs/family-page.md` in the Claude project) adds, after its artifact publish:
1. `python3 -I scripts/sync_media.py`
2. `scripts/build_site.sh`
3. `python3 scripts/check_site.py`, then commit `site/` + `media-uploaded.json` and push to `main` (only if changed).

## Privacy

Same rules as the artifact (see `family-map/README.md`): no hotels, refs, flight/bus numbers, prices, or third-party names; towns only once fixed/started; photos are GPS-free copies. The iCloud album link must never appear here (CI blocks it).
