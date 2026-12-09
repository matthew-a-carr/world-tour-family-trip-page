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
