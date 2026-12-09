# Album watcher: checks the iCloud album every 15 minutes and sends GitHub "album-changed" (worker/src/index.js).
# Code, bindings, secrets, cron and "no public URL" are all here; CI applies it on main. No wrangler deploy.
locals {
  worker_src = "${path.module}/../worker/src/index.js"
}

resource "cloudflare_workers_script" "album_watcher" {
  account_id         = var.cloudflare_account_id
  script_name        = var.worker_name
  content_file       = local.worker_src
  content_sha256     = filesha256(local.worker_src)
  main_module        = "index.js"
  compatibility_date = "2026-12-01"

  bindings = concat([
    { name = "MEDIA", type = "r2_bucket", bucket_name = cloudflare_r2_bucket.media.name },
    { name = "GITHUB_REPO", type = "plain_text", text = var.github_repo },
    { name = "ALBUM_TOKEN", type = "secret_text", text = var.album_token },
    ], var.worker_github_token == "" ? [] : [
    { name = "GITHUB_DISPATCH_TOKEN", type = "secret_text", text = var.worker_github_token },
  ])

  observability = { enabled = true }
}

resource "cloudflare_workers_cron_trigger" "album_watcher" {
  account_id  = var.cloudflare_account_id
  script_name = cloudflare_workers_script.album_watcher.script_name
  schedules   = [{ cron = "*/15 * * * *" }]
}

# No workers.dev URL or preview URLs: the Worker only runs on its cron.
resource "cloudflare_workers_script_subdomain" "album_watcher" {
  account_id       = var.cloudflare_account_id
  script_name      = cloudflare_workers_script.album_watcher.script_name
  enabled          = false
  previews_enabled = false
}
