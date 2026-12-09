# world-tour-family-trip-page

Matt and Tina's family trip page ("Matt and Tina's Race Across the World") on Cloudflare Pages,
running **in parallel** with the Claude artifact (5ATCrKSth9T8zL5ty326b9) for now.

## How it fits together
- **Page:** `site/`, built by the same `build.py` as the artifact. Plain HTML/CSS/JS.
- **Media:** R2 bucket `family-trip-media`, served at `/_blob/<id>` by `functions/_blob/[id].js`.
- **Infra:** Terraform in `infra/` (Cloudflare R2 + Pages + custom domain, Vercel DNS record).
- **CI/CD:** `.github/workflows/ci-cd.yml`: check → terraform plan/apply → deploy (preview on branches, live on `main`).

Docs: [how it works](docs/how-it-works.md) · [setup](docs/setup.md) · [storage and limits](docs/storage-and-limits.md) · agents: [CLAUDE.md](CLAUDE.md)
