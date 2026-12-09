variable "cloudflare_account_id" {
  type        = string
  description = "Cloudflare account ID (GitHub secret CLOUDFLARE_ACCOUNT_ID)."
}
variable "vercel_team_id" {
  type        = string
  description = "Vercel team that hosts matthewcarr.dev DNS."
  default     = "team_TgwrgL6XTjs24eXG9HClw1Mb"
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
