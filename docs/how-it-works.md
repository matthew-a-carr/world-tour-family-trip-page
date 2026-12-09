# How it works

The family page ("Matt and Tina's Race Across the World") is one static page plus a photo/video store.
Mermaid diagrams of the whole flow: [architecture.md](architecture.md).

```
iCloud shared album ──(nightly job, Claude)──▶ family-map/ in the Claude project folder
                                               │  fetch_photos.py: ≤1600px copies, EXIF/GPS stripped
                                               │  build.py: Route tab + captions + i18n ▶ index.html, geo.json
                                               ├──▶ Claude artifact 5ATCrKSth9T8zL5ty326b9 (current live page)
                                               └──▶ this repo
                                                     site/index.html, site/geo.json  (git → Actions → Cloudflare Pages)
                                                     photos/videos                   (wrangler → R2 bucket)
                                                     infra/ (Terraform)              (Actions → Cloudflare)
```

## Pieces

| Piece | Where | What it does |
|---|---|---|
| Page | `site/` | Plain HTML/CSS/JS, no framework. Built by `travel-plan/family-map/build.py` (same as the artifact), copied in by `uv run build-site`. |
| Media | R2 bucket `family-trip-media` | One object per photo/video. Key = the artifact's asset id (32 hex). Never in git. |
| Media server | `functions/_blob/[id].js` | Pages Function bound to R2 as `MEDIA`. Serves `/_blob/<id>` (the URL the page already uses) with Range support (videos stream on iOS) and `immutable` year-long caching. |
| Upload | `uv run sync-media` (`src/family_site/sync_media.py`) | Uploads assets not yet in R2 (from `family-map/assets.json` + `family-map/photos/`), records ids in `media-uploaded.json`. |
| Headers | `site/_headers`, `site/robots.txt` | `noindex`, no referrer, HTML never cached so updates show at once. |
| Album watcher | `worker/src/index.js`, deployed by Terraform `infra/worker.tf` (cron every 30 min) | Asks iCloud for the album's item count and newest item (no downloads). When that changes and holds for one check, sends GitHub `repository_dispatch` `album-changed`. State in R2 `_state/album-watch.json`. |
| Album sync | `.github/workflows/album-sync.yml` | Runs on `album-changed`. **For now it only records the change**; the nightly Claude job still publishes photos and captions. |
| Tooling | `src/family_site/`, `pyproject.toml`, `uv.lock` | Python 3.14 via uv: `check-site`, `build-site`, `sync-media`, `album-status`. |

## CI/CD

One GitHub Actions workflow, `.github/workflows/ci-cd.yml`, on every push:

| Job | Branch | Main |
|---|---|---|
| **check** | `uv sync --locked`, ruff, pytest, privacy + size guard (`uv run check-site`), function + Worker syntax and tests | same |
| **infra** | `terraform plan` (shown in the run summary) | `terraform plan` then `apply` |
| **deploy** | `wrangler pages deploy --branch <branch>` → preview URL in the run summary | production: `world-tour.matthewcarr.dev` |

- Design or caption-style changes go on a branch: Matt opens the preview link on his phone, then it's merged.
- Infrastructure lives only in `infra/` (Terraform, state in R2 bucket `world-tour-tfstate`). Don't change Cloudflare in
  a dashboard: change `infra/` and push. The one DNS record (`world-tour` CNAME on Vercel) is managed with Claude's Vercel connector.
- `site/` is committed already built (the build needs the Claude project folder, which Actions can't see).
- Secrets: GitHub Actions secrets for the pipeline; Claude environment secrets for the nightly job (`docs/setup.md`).

## Nightly (live since 9 Dec 2026; artifact keeps running in parallel)

The family page job (`travel-plan/jobs/family-page.md` step (3b) in the Claude project) runs, after its artifact publish and under the same lock:
1. `uv run sync-media`, then `uv run video-1080` and `uv run photo-hq` (Cloudflare-only quality upgrade, same ids)
2. `uv run build-site`
3. `uv run check-site`, then commit `site/` + `media-uploaded.json` and push to `main` (only if changed). Actions deploys it.

## Next step: updates within ~30–60 minutes (not built yet)

The Worker already notices new photos within 30–60 minutes. To publish them that fast, `album-sync.yml` would run
fetch → 1080p encode → `sync-media` → build → deploy itself, which means moving the family-map code into this repo.
Captions and Vietnamese stay in the nightly Claude job until then (Matt, 9 Dec 2026).

## Privacy

Same rules as the artifact (see `family-map/README.md`): no hotels, refs, flight/bus numbers, prices, or third-party names; towns only once fixed/started; photos are GPS-free copies. The iCloud album link must never appear here (CI blocks it).
