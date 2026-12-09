terraform {
  required_version = ">= 1.9"
  required_providers {
    cloudflare = { source = "cloudflare/cloudflare", version = "~> 5.30" }
    vercel     = { source = "vercel/vercel", version = "~> 5.30" }
  }
  # State lives in a small R2 bucket created once by hand (see docs/setup.md).
  # Endpoint and keys are passed by the workflow with -backend-config.
  backend "s3" {
    bucket                      = "world-tour-tfstate"
    key                         = "family-trip-page/terraform.tfstate"
    region                      = "auto"
    use_path_style              = true
    skip_credentials_validation = true
    skip_region_validation      = true
    skip_requesting_account_id  = true
    skip_metadata_api_check     = true
    skip_s3_checksum            = true
  }
}

provider "cloudflare" {} # CLOUDFLARE_API_TOKEN from the environment
provider "vercel" {      # VERCEL_API_TOKEN from the environment
  team = var.vercel_team_id
}
