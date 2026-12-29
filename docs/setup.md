# Setup

Everything long-lived on Cloudflare (R2 bucket, Pages project, R2 binding, custom domain) is **Terraform in `infra/`**, applied by GitHub Actions. The album watcher Worker (code, secrets, cron) is Terraform too (`infra/worker.tf`). Only the page files are deployed by wrangler. Only the bootstrap below is done by hand, once.

## 1. Bootstrap (Matt, once)
1. **Terraform state bucket:** Cloudflare → R2 → Create bucket `world-tour-tfstate`.
   Then R2 → Manage API tokens → Create token: *Object Read & Write*, scoped to `world-tour-tfstate` only.
   Keep the Access Key ID and Secret Access Key for step 3.
2. **Cloudflare API token** (My Profile → API Tokens → Create custom token), this account only:
   - Account › Cloudflare Pages › Edit
   - Account › Workers R2 Storage › Edit
   - Developer Platform › Workers › Editor **and** Workers Scripts (Legacy) › Edit: the Worker upload API still checks the legacy one (403 without it, 9 Dec 2026)
3. **GitHub secrets** (repo → Settings → Secrets and variables → Actions → New repository secret):

| Secret | Value |
|---|---|
| `CLOUDFLARE_API_TOKEN` | token from step 2 |
| `CLOUDFLARE_ACCOUNT_ID` | Cloudflare dashboard home → Account ID |
| `TF_STATE_ACCESS_KEY_ID` | R2 key from step 1 |
| `TF_STATE_SECRET_ACCESS_KEY` | R2 secret from step 1 |
| `ALBUM_TOKEN` | the iCloud shared-album token: CI checks it never appears on the page; Terraform gives it to the Worker as a secret |
| `WORKER_GITHUB_TOKEN` | **needed for 5-minute photo updates**: without it the Worker can't start album sync (it holds the change until the token exists). Fine-grained GitHub token, this repo only, Repository permissions › Contents: Read and write (lets the Worker send `album-changed`). Set an expiry and a calendar reminder to renew it. |
| `ACCESS_EMAILS` | optional: who may open preview links, email addresses separated by commas (section 5). Add it only after steps 1 and 2 there |

4. **Claude project environment** (Project settings → cloud environment → Network secrets), for media commands run by hand and `album-status`; the nightly job needs none of them:
   - `CLOUDFLARE_API_TOKEN`: a *separate* token with only Account › Workers R2 Storage › Edit (uploads photos)
   - `CLOUDFLARE_ACCOUNT_ID`
   - `ICLOUD_ALBUM_TOKEN`: the album token

Never paste any of these into a chat.

5. **Security settings** (repo → Settings → Advanced Security, free on a public repo): turn on *Secret Protection* and
   *Push protection* (GitHub refuses a push that holds a known token), *Dependabot alerts* and *Dependabot security
   updates*. Code scanning runs from `.github/workflows/codeql.yml`, so leave CodeQL's *default setup* off (it would
   clash with the workflow).

## 2. First run
Push to `main` (or re-run the "CI/CD" workflow). It will:
1. `terraform apply`: create the R2 media bucket, the Pages project with its `MEDIA` binding, and the custom domain
   `world-tour.matthewcarr.dev`. The run summary shows the `pages.dev` host.
   Then Claude adds `CNAME world-tour → <pages.dev host>` on Vercel DNS with its Vercel connector (DNS is not in Terraform).
2. Deploy `site/` with `wrangler pages deploy`.

Cloudflare then issues the certificate (minutes). The apex CAA records allow `pki.goog` and `letsencrypt.org`,
which Cloudflare uses; `.dev` is HTTPS-only, which is fine.

## 3. Photos
Post them to the shared iCloud album. The Worker sees them within 5 minutes and starts `album-sync.yml`, which uploads
them to R2 and redeploys the page ([how it works](how-it-works.md)). To start it by hand: Actions → *Album sync* → Run workflow.

To build the page in a checkout:
```
uv sync                                     # Python 3.14 + deps from uv.lock
uv run build-site && uv run check-site
```

## 4. Album watcher Worker
Terraform (`infra/worker.tf`) uploads `worker/src/index.js` (re-uploaded whenever its sha256 changes), binds the R2
bucket, sets the secrets `ALBUM_TOKEN` and `GITHUB_DISPATCH_TOKEN` from the GitHub secrets above, adds the 5-minute
cron and turns off workers.dev/preview URLs. The secrets are therefore also in the Terraform state, which is in the
private `world-tour-tfstate` bucket. It has no public URL. Logs: Cloudflare → Workers → `world-tour-album-watcher` → Logs.

To see what it sees: `ALBUM_TOKEN=... uv run album-status` (prints count, newest-added time and the change signature).

## 5. Sign-in for previews (Cloudflare Access)
Every deployment has its own public address, and it stays online after the branch is merged. `infra/access.tf` puts a
sign-in in front of all of them (`*.world-tour-family-trip-page.pages.dev`, old live versions included): you enter your
email address, Cloudflare sends a code, and it remembers you for a month. The family's address and the bare `pages.dev`
address are not covered and must stay that way (the reason is in `infra/access.tf`).

It is off until Matt does these, in this order:
1. **Turn on Zero Trust:** Cloudflare dashboard → Zero Trust → choose a team name → Free plan (up to 50 users; it asks
   for a card but charges nothing). Terraform can't do this step.
2. **Give the `CLOUDFLARE_API_TOKEN` used by GitHub two more permissions** (My Profile → API Tokens → Edit): Account ›
   Access: Apps and Policies › Edit, and Account › Access: Organizations, Identity Providers, and Groups › Edit.
3. **Add the GitHub secret `ACCESS_EMAILS`.** The repo is public, so addresses never go in a file.
4. Run **CI/CD** on `main` with *full* ticked. The plan should show three things to add and nothing to change or destroy.

Doing step 3 before 1 and 2 makes the Terraform job fail, and the deploy waits for it. **To turn it off,** delete the
secret and run CI/CD with *full* again.

Check afterwards, signed out: a preview link asks for an email address; `https://world-tour.matthewcarr.dev` opens
straight away with photos, on a laptop and from the iPhone home screen. Anything that opens previews without a person
(a Claude session, say) then needs a service token.

**Old branches and previews:** Actions → *Prune previews* runs every day at 04:23 ICT (Matt, 24 Dec 2026). It first
deletes stale branches: not `main`, a pull request that is closed (merged or not) and none open, and no commit for 7
days (it stops without deleting if more than 10 are stale). A branch that never had a pull request is kept and counted,
since it could not be brought back. Then it deletes the previews of branches that are gone. A deleted branch can be
brought back with *Restore branch* on its pull request page; give it a new commit or an open pull request that day, or
the next run deletes it again. Last, it deletes live deployments older than the one serving the site: each deploy leaves
its copy online, still showing what a later fix took off the page. The one serving the site always stays. To undo a bad
deploy, revert the commit; there is no older copy to roll back to.

Run by hand, it starts as a dry run; untick it to delete. *Older than live* also deletes previews of open branches made
before the live deployment; the daily run never does.

## Local test
```
npx wrangler@4 r2 object put family-trip-media/<id> --file <photo> --local
npx wrangler@4 pages dev site --r2 MEDIA=family-trip-media   # http://localhost:8788

# Worker logic tests (decision: baseline / none / dispatch)
node --test worker/watcher.test.mjs
```
