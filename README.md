# world-tour-family-trip-page

Matt and Tina's family trip page ("Matt and Tina's Race Across the World") on Cloudflare Pages,
running **in parallel** with the Claude artifact (5ATCrKSth9T8zL5ty326b9) for now.

## How it fits together
- **Page:** `site/index.html` + `site/geo.json`, built by the SAME script as the artifact
  (`travel-plan/family-map/build.py` in the project folder). No framework: plain HTML/CSS/JS.
- **Photos and videos:** R2 bucket `family-trip-media`, one object per asset, key = the artifact's asset id.
  `functions/_blob/[id].js` serves them at `/_blob/<id>`, the URL the page already uses, with Range support
  and year-long immutable caching. Media never goes in git.
- **Deploys:** Cloudflare Pages Git integration. Push to `main` = live. Any other branch gets its own
  preview URL, so design changes are checked on a phone before family see them.
- **Privacy:** photos are the same ≤1600px GPS-stripped copies as the artifact. `noindex` + robots.txt keep it out of search.

## Nightly (once switched on)
1. The family page job builds as today and publishes the artifact (unchanged).
2. `scripts/sync_media.py` uploads new assets to R2.
3. `scripts/build_site.sh`, then commit `site/` and push to `main`.

## One-off setup (Matt)
1. Cloudflare → R2 → create bucket `family-trip-media`.
2. Cloudflare → Workers & Pages → Create → Pages → Connect to Git → this repo.
   Build command: none. Output directory: `site`. Then Settings → Bindings → R2 bucket:
   variable `MEDIA` → `family-trip-media` (Production and Preview).
3. API token (My Profile → API Tokens): Account › Cloudflare Pages: Edit, Account › Workers R2 Storage: Edit.
   Add it in the Claude project's cloud environment as `CLOUDFLARE_API_TOKEN`, plus `CLOUDFLARE_ACCOUNT_ID`.
