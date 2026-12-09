locals {
  hostname   = "${var.subdomain}.${var.apex_domain}"
  r2_binding = { MEDIA = { name = cloudflare_r2_bucket.media.name } }
}

# Photos and videos (key = artifact asset id). Never public: served only through functions/_blob/[id].js.
resource "cloudflare_r2_bucket" "media" {
  account_id = var.cloudflare_account_id
  name       = var.media_bucket
  location   = "weur"
  lifecycle { prevent_destroy = true } # holds a year of photos
}

# Direct-upload Pages project: GitHub Actions deploys with wrangler, so no Cloudflare GitHub app is needed.
resource "cloudflare_pages_project" "site" {
  account_id        = var.cloudflare_account_id
  name              = var.project_name
  production_branch = "main"
  deployment_configs = {
    production = {
      compatibility_date = "2026-12-01"
      r2_buckets         = local.r2_binding
    }
    preview = {
      compatibility_date = "2026-12-01"
      r2_buckets         = local.r2_binding
    }
  }
}

resource "cloudflare_pages_domain" "site" {
  account_id   = var.cloudflare_account_id
  project_name = cloudflare_pages_project.site.name
  name         = local.hostname
}

# DNS for matthewcarr.dev stays on Vercel and is NOT managed here (Matt, 9 Dec: no Vercel token).
# One record, added once with Claude's Vercel connector: CNAME world-tour -> output "pages_dev_host".
