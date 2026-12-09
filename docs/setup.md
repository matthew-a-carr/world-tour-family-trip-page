# One-off setup

## 1. Cloudflare (Matt)
1. **R2** → Create bucket `family-trip-media` (Standard storage, automatic location).
2. **Workers & Pages** → Create → Pages → Connect to Git → `matthew-a-carr/world-tour-family-trip-page`.
   - Production branch `main`. Framework preset: None. **Build command: empty. Output directory: `site`.**
   - After the first deploy: Settings → Bindings → Add → R2 bucket, variable name `MEDIA`, bucket `family-trip-media`,
     for **Production and Preview**. Redeploy once so the binding takes effect.
3. **API token** (My Profile → API Tokens → Create custom token): Account › Cloudflare Pages › Edit,
   Account › Workers R2 Storage › Edit, scoped to this account.
   Add it in the Claude project's cloud environment as `CLOUDFLARE_API_TOKEN`, plus `CLOUDFLARE_ACCOUNT_ID`
   (shown on the Cloudflare dashboard home). Never paste them into a chat.

## 2. Custom domain `world-tour.matthewcarr.dev`
`matthewcarr.dev` is registered and its DNS is hosted on **Vercel** (team "matthewacarr's projects"). It stays there.
1. Pages project → Custom domains → Set up a domain → `world-tour.matthewcarr.dev`.
2. Vercel DNS: `CNAME world-tour → <project>.pages.dev` (Claude adds this with the Vercel connector).
   An explicit record overrides Vercel's `*` wildcard. The apex CAA records allow `pki.goog` and `letsencrypt.org`,
   which Cloudflare uses, so the certificate can issue. `.dev` is HTTPS-only, which Cloudflare handles.
3. Wait for "Active" (usually minutes).

## 3. First upload (Claude)
```
python3 -I scripts/sync_media.py --dry-run   # list what would upload
python3 -I scripts/sync_media.py             # upload all assets to R2
scripts/build_site.sh && python3 scripts/check_site.py
git commit -am "Sync" && git push            # Pages deploys main
```
Then compare the Pages URL with the artifact side by side.

## Local test
```
npx wrangler@4 r2 object put family-trip-media/<id> --file <photo> --local
npx wrangler@4 pages dev site     # http://localhost:8788
```
