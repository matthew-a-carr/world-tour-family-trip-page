# Setup

Everything long-lived on Cloudflare (R2 bucket, Pages project, R2 binding, custom domain) is **Terraform in `infra/`**, applied by GitHub Actions. Code (the page and the album watcher Worker) is deployed by wrangler from the same workflow. Only the bootstrap below is done by hand, once.

## 1. Bootstrap (Matt, once)
1. **Terraform state bucket:** Cloudflare → R2 → Create bucket `world-tour-tfstate`.
   Then R2 → Manage API tokens → Create token: *Object Read & Write*, scoped to `world-tour-tfstate` only.
   Keep the Access Key ID and Secret Access Key for step 3.
2. **Cloudflare API token** (My Profile → API Tokens → Create custom token), this account only:
   - Account › Cloudflare Pages › Edit
   - Account › Workers R2 Storage › Edit
   - Account › Workers Scripts › Edit (album watcher Worker)
3. **GitHub secrets** (repo → Settings → Secrets and variables → Actions → New repository secret):

| Secret | Value |
|---|---|
| `CLOUDFLARE_API_TOKEN` | token from step 2 |
| `CLOUDFLARE_ACCOUNT_ID` | Cloudflare dashboard home → Account ID |
| `TF_STATE_ACCESS_KEY_ID` | R2 key from step 1 |
| `TF_STATE_SECRET_ACCESS_KEY` | R2 secret from step 1 |
| `ALBUM_TOKEN` | the iCloud shared-album token: CI checks it never appears on the page, and it's copied into the Worker's secrets |
| `WORKER_GITHUB_TOKEN` | fine-grained GitHub token, this repo only, Repository permissions › Contents: Read and write (lets the Worker send `album-changed`). Set an expiry and a calendar reminder to renew it. |

4. **Claude project environment** (Project settings → cloud environment → Network secrets), for the nightly job:
   - `CLOUDFLARE_API_TOKEN`: a *separate* token with only Account › Workers R2 Storage › Edit (uploads photos)
   - `CLOUDFLARE_ACCOUNT_ID`
   - `ICLOUD_ALBUM_TOKEN`: the album token, so it no longer has to live in project files

Never paste any of these into a chat.

## 2. First run
Push to `main` (or re-run the "CI/CD" workflow). It will:
1. `terraform apply`: create the R2 media bucket, the Pages project with its `MEDIA` binding, and the custom domain
   `world-tour.matthewcarr.dev`. The run summary shows the `pages.dev` host.
   Then Claude adds `CNAME world-tour → <pages.dev host>` on Vercel DNS with its Vercel connector (DNS is not in Terraform).
2. Deploy `site/` with `wrangler pages deploy`.

Cloudflare then issues the certificate (minutes). The apex CAA records allow `pki.goog` and `letsencrypt.org`,
which Cloudflare uses; `.dev` is HTTPS-only, which is fine.

## 3. Photos (Claude)
```
uv sync                                     # Python 3.14 + deps from uv.lock
uv run sync-media --dry-run                 # list what would upload
uv run sync-media                           # upload all assets to R2
uv run build-site && uv run check-site
git commit -am "Sync" && git push           # Actions deploys main
```

## 4. Album watcher Worker
Deployed by CI on every push to `main` (`wrangler deploy` in `worker/`), then its secrets `ALBUM_TOKEN` and
`GITHUB_DISPATCH_TOKEN` are set from the GitHub secrets above. If either secret is missing the run shows a warning and
the Worker runs but does nothing useful. It has no public URL. Logs: Cloudflare → Workers → `world-tour-album-watcher` → Logs.

To see what it sees: `ALBUM_TOKEN=... uv run album-status` (prints count, newest-added time and the change signature).

## Local test
```
npx wrangler@4 r2 object put family-trip-media/<id> --file <photo> --local
npx wrangler@4 pages dev site --r2 MEDIA=family-trip-media   # http://localhost:8788

# Worker: put ALBUM_TOKEN, GITHUB_DISPATCH_TOKEN (and GITHUB_API pointing at a mock) in worker/.dev.vars (git-ignored)
cd worker && npx wrangler@4 dev --test-scheduled
curl "http://localhost:8787/cdn-cgi/handler/scheduled?cron=*/15+*+*+*+*"
node --test worker/watcher.test.mjs
```
