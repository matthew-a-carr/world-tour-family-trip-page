# Storage and limits

Checked 9 Dec 2026. Re-check the official pages before relying on a number.

## Why this repo exists
The Claude artifact allows **1 GB and 5,000 uploaded files per artifact**, the same on every Claude plan
([Claude help](https://support.claude.com/en/articles/17153992-what-are-artifacts-and-how-do-i-use-them)).
Week one of the trip (2–8 Dec) used 79 MB / 210 files, about 11 MB and 30 files a day
(videos ≈ 57% of bytes), so the artifact fills around early March 2027. A full trip is ~4–5 GB.

## Cloudflare (free plan)

| Limit | Value | Our use |
|---|---|---|
| R2 storage | 10 GB-month free, then $0.015/GB-month | ~4–5 GB for the whole trip |
| R2 writes (Class A) | 1M/month free | ~1,000/month (one per new photo) |
| R2 reads (Class B) | 10M/month free | one per photo view not already cached |
| R2 egress | Free | |
| Pages deployments | 500 builds/month (direct uploads via Actions) | ~31 nightly + design changes |
| Pages files | 20,000 per site, 25 MiB each | 4–5 files (media isn't in Pages) |
| Pages previews | last 100 deployments kept; older previews deleted after 30 days | |
| Functions | count toward Workers free requests (100,000/day) | every `/_blob/` fetch the browser hasn't cached |
| Album watcher Worker | 96 cron runs/day (of 100,000 free requests), ~4 subrequests each (limit 50), a few ms CPU (limit 10 ms) | every 15 minutes |

Sources: [Pages limits](https://developers.cloudflare.com/pages/platform/limits/), [R2 pricing](https://developers.cloudflare.com/r2/pricing/).

## Watch points
- **Functions quota:** the page caches photos by content in the browser and `/_blob/` responses are `immutable`, so repeat visits don't count. A very busy day (many first-time visitors scrolling all photos) is the only risk; if it ever bites, serve R2 through a public custom domain instead of the Function.
- **R2 over 10 GB:** only if the pace doubles; cost would still be cents a month.
- **Videos:** encoded at 720p, CRF 28, ≤90 s by `fetch_photos.py` (~6 MB/minute). Matt's rule: full quality, every photo, no archiving.
