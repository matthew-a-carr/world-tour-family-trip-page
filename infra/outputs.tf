output "pages_dev_url" { value = "https://${cloudflare_pages_project.site.subdomain}" }
output "site_url" { value = "https://${local.hostname}" }
output "domain_status" { value = cloudflare_pages_domain.site.status }
output "pages_dev_host" { value = cloudflare_pages_project.site.subdomain }
output "album_watcher" { value = cloudflare_workers_script.album_watcher.script_name }
