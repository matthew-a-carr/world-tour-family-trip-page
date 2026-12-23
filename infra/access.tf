# Cloudflare Access (Zero Trust, free plan): sign-in for preview and old deployment links, by a code sent by email.
#
# Off until the GitHub secret ACCESS_EMAILS exists: Zero Trust has to be switched on by hand first and the API token
# needs two more permissions (docs/setup.md, "Sign-in for previews"). Without the secret this file creates nothing.
#
# It covers *.<project>.pages.dev only: every deployment's hash link (old live ones too) and every branch link.
# NEVER add <project>.pages.dev itself: the family's address is served through it, and Cloudflare then shows a sign-in
# that doesn't work on the custom domain unless that has its own Access app, which needs matthewcarr.dev on Cloudflare
# (https://developers.cloudflare.com/pages/platform/known-issues/#enable-access-on-your-pagesdev-domain).
locals {
  access_emails = [for e in split(",", var.access_emails) : lower(trimspace(e)) if trimspace(e) != ""]
  access_on     = nonsensitive(length(local.access_emails) > 0) # only whether there are any, never who
}

resource "cloudflare_zero_trust_access_identity_provider" "email_code" {
  count      = local.access_on ? 1 : 0
  account_id = var.cloudflare_account_id
  name       = "Code by email"
  type       = "onetimepin"
  config     = {}
}

resource "cloudflare_zero_trust_access_policy" "previews" {
  count      = local.access_on ? 1 : 0
  account_id = var.cloudflare_account_id
  name       = "Family page previews"
  decision   = "allow"
  include    = [for e in local.access_emails : { email = { email = e } }]
}

resource "cloudflare_zero_trust_access_application" "previews" {
  count                = local.access_on ? 1 : 0
  account_id           = var.cloudflare_account_id
  name                 = "Family page previews"
  type                 = "self_hosted"
  domain               = "*.${cloudflare_pages_project.site.subdomain}"
  session_duration     = "730h" # a month, the longest Cloudflare allows
  app_launcher_visible = false
  allowed_idps         = [cloudflare_zero_trust_access_identity_provider.email_code[0].id]
  policies             = [{ id = cloudflare_zero_trust_access_policy.previews[0].id, precedence = 1 }]
}
