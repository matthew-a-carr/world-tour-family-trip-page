# Setup

Everything on Cloudflare (R2 bucket, Pages project, R2 binding, custom domain) and the DNS record on Vercel
is **Terraform in `infra/`**, applied by GitHub Actions. Only the bootstrap below is done by hand, once.

## 1. Bootstrap (Matt, once)
1. **Terraform state bucket:** Cloudflare → R2 → Create bucket `world-tour-tfstate`.
   Then R2 → Manage API tokens → Create token: *Object Read & Write*, scoped to `world-tour-tfstate` only.
   Keep the Access Key ID and Secret Access Key for step 3.
2. **Cloudflare API token** (My Profile → API Tokens → Create custom token), this account only:
   - Account › Cloudflare Pages › Edit
   - Account › Workers R2 Storage › Edit
3. **Vercel token** (Vercel → Account Settings → Tokens), scope: team "matthewacarr's projects".
4. **GitHub secrets** (repo → Settings → Secrets and variables → Actions → New repository secret):

| Secret | Value |
|---|---|
| `CLOUDFLARE_API_TOKEN` | token from step 2 |
| `CLOUDFLARE_ACCOUNT_ID` | Cloudflare dashboard home → Account ID |
| `VERCEL_API_TOKEN` | token from step 3 |
| `TF_STATE_ACCESS_KEY_ID` | R2 key from step 1 |
| `TF_STATE_SECRET_ACCESS_KEY` | R2 secret from step 1 |
| `ALBUM_TOKEN` | the iCloud shared-album token (CI uses it only to make sure it never appears on the page) |

5. **Claude project environment** (Project settings → cloud environment → Network secrets), for the nightly job:
   - `CLOUDFLARE_API_TOKEN`: a *separate* token with only Account › Workers R2 Storage › Edit (uploads photos)
   - `CLOUDFLARE_ACCOUNT_ID`
   - `ICLOUD_ALBUM_TOKEN`: the album token, so it no longer has to live in project files

Never paste any of these into a chat.

## 2. First run
Push to `main` (or re-run the "CI/CD" workflow). It will:
1. `terraform apply`: create the R2 media bucket, the Pages project with its `MEDIA` binding, the custom domain
   `world-tour.matthewcarr.dev`, and `CNAME world-tour → <project>.pages.dev` on Vercel.
2. Deploy `site/` with `wrangler pages deploy`.

Cloudflare then issues the certificate (minutes). The apex CAA records allow `pki.goog` and `letsencrypt.org`,
which Cloudflare uses; `.dev` is HTTPS-only, which is fine.

## 3. Photos (Claude)
```
python3 -I scripts/sync_media.py --dry-run   # list what would upload
python3 -I scripts/sync_media.py             # upload all assets to R2
scripts/build_site.sh && python3 scripts/check_site.py
git commit -am "Sync" && git push            # Actions deploys main
```

## Local test
```
npx wrangler@4 r2 object put family-trip-media/<id> --file <photo> --local
npx wrangler@4 pages dev site --r2 MEDIA=family-trip-media   # http://localhost:8788
```
