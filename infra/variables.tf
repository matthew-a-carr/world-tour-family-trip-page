variable "cloudflare_account_id" {
  type        = string
  description = "Cloudflare account ID (GitHub secret CLOUDFLARE_ACCOUNT_ID)."
}
variable "project_name" {
  type    = string
  default = "world-tour-family-trip-page"
}
variable "media_bucket" {
  type    = string
  default = "family-trip-media"
}
variable "apex_domain" {
  type    = string
  default = "matthewcarr.dev"
}
variable "subdomain" {
  type    = string
  default = "world-tour"
}

# Album watcher Worker. Secrets come from GitHub secrets as TF_VAR_*; they end up in the Terraform state, which is
# in the private R2 bucket world-tour-tfstate (only the bucket-scoped state token and the account can read it).
variable "worker_name" {
  type    = string
  default = "world-tour-album-watcher"
}
variable "github_repo" {
  type    = string
  default = "matthew-a-carr/world-tour-family-trip-page"
}
variable "album_token" {
  type      = string
  sensitive = true
}
# Optional: without it the Worker still watches the album but doesn't tell GitHub (album-sync only records for now).
variable "worker_github_token" {
  type      = string
  sensitive = true
  default   = ""
}

# Who may open preview links (infra/access.tf): email addresses separated by commas, from the GitHub secret
# ACCESS_EMAILS, never from a file (public repo). Empty = Access is off and previews stay open.
variable "access_emails" {
  type      = string
  sensitive = true
  default   = ""
}
