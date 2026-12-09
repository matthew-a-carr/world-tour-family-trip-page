locals {
  hostname   = "${var.subdomain}.${var.apex_domain}"
  r2_binding = { MEDIA = { name = cloudflare_r2_bucket.media.name } }
}

# Photos and videos (key = artifact asset id). Never public: served only through functions/_blob/[id].js.
resource "cloudflare_r2_bucket" "media" {
  account_id = var.cloudflare_account_id
  name       = var.media_bucket
  location   = "apac"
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

# matthewcarr.dev DNS stays on Vercel; an explicit record overrides Vercel's * wildcard.
resource "vercel_dns_record" "site" {
  domain  = var.apex_domain
  name    = var.subdomain
  type    = "CNAME"
  value   = cloudflare_pages_project.site.subdomain
  ttl     = 60
  comment = "Cloudflare Pages: family trip page (managed by Terraform in world-tour-family-trip-page)"
}
