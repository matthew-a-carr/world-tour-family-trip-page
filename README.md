# world-tour-family-trip-page

Matt and Tina's family trip page ("Matt and Tina's Race Across the World") on Cloudflare Pages,
the only family page since 10 Dec 2026 (the old Claude artifact link shows a "we've moved" button).

## How it fits together
- **Page:** built in CI from `familymap/` (`uv run build-site`) into `site/`. Plain HTML/CSS/JS.
- **Media:** R2 bucket `family-trip-media`, served at `/_blob/<id>` by `functions/_blob/[id].js`.
- **Infra:** Terraform in `infra/` (Cloudflare R2 + Pages + custom domain + album watcher Worker and its cron).
- **Album watcher:** `worker/`, a Cloudflare Worker that checks the iCloud album every 5 minutes and sends GitHub an
  `album-changed` event; `.github/workflows/album-sync.yml` runs `uv run ingest` (new photos → R2 → `familymap/photos.json`) and redeploys.
- **Nightly (Claude):** captions + Vietnamese, then `uv run sync-inputs` pushes them into `familymap/`.
- **Tooling:** Python 3.14 package `family_site` (`src/`), managed with [uv](https://docs.astral.sh/uv/):
  `uv sync`, then `uv run build-site | check-site | check-photos | prune-media | prune-previews | prune-branches | ingest | sync-inputs | album-status`, `uv run pytest`.
- **CI/CD:** `.github/workflows/ci-cd.yml`: check → deploy (live on `main`, preview on any other branch). When `infra/`, `worker/` or a workflow changed, Terraform runs between the two and deploys the Worker on `main`.
- **Watchdogs:** `photo-check.yml` checks nightly that every listed photo, video and clip loads from R2; CodeQL scans the
  code; Dependabot opens weekly update pull requests.

Docs: [architecture diagrams](docs/architecture.md) · [how it works](docs/how-it-works.md) · [setup](docs/setup.md) · [storage and limits](docs/storage-and-limits.md) · agents: [CLAUDE.md](CLAUDE.md)
