# Storage and limits

Checked 9 Dec 2026 (R2 figures 21 Dec 2026). Re-check the official pages before relying on a number.

## Why this repo exists
The Claude artifact allows **1 GB and 5,000 uploaded files per artifact**, the same on every Claude plan
([Claude help](https://support.claude.com/en/articles/17153992-what-are-artifacts-and-how-do-i-use-them)).
Week one of the trip (2–8 Dec) used 79 MB / 210 files, about 11 MB and 30 files a day
(videos ≈ 57% of bytes), so the artifact fills around early March 2027. A full trip is ~4–5 GB.

## Cloudflare (free plan)

| Limit | Value | Our use |
|---|---|---|
| R2 storage | 10 GB-month free, then $0.015/GB-month ($0.0185 from 15 Mar 2027) | ~100 MB a day: about 40 GB by Jan 2028, ~$0.60 a month by then |
| R2 writes (Class A) | 1M/month free | ~1,000/month (one per new photo) |
| R2 reads (Class B) | 10M/month free | one per photo view not already cached |
| R2 egress | Free | |
| Pages deployments | 500 builds/month (direct uploads via Actions) | ~5–10 a day (album syncs + nightly + 00:05 rebuild), ~150–300/month |
| GitHub Actions minutes | free and unmetered on standard runners while the repo is public (since 18 Dec 2026); 2,000/month if it is ever made private again | album sync ~3–6 min + CI/CD ~3 min per change; photo check ~1 min a night; CodeQL ~3 min per code change and weekly; Dependabot PRs a few a week. A private repo with no card on file stops running Actions at the cap |
| Pages files | 20,000 per site, 25 MiB each | 4–5 files (media isn't in Pages) |
| Pages previews | last 100 deployments kept; older previews deleted after 30 days | the *Prune previews* workflow deletes those of merged branches sooner |
| Functions | count toward Workers free requests (100,000/day) | every `/_blob/` fetch the browser hasn't cached |
| Album watcher Worker | 288 cron runs/day (of 100,000 free requests; the nightly photo check adds ~1,300 `/_blob/` requests to the same allowance), ~4 subrequests each (limit 50), a few ms CPU (limit 10 ms), one R2 state write each (~8,600 a month of the 1M free) | every 5 minutes |

Sources: [Pages limits](https://developers.cloudflare.com/pages/platform/limits/), [R2 pricing](https://developers.cloudflare.com/r2/pricing/).

## Watch points
- **Functions quota:** the page caches photos by content in the browser and `/_blob/` responses are `immutable`, so repeat visits don't count. A very busy day (many first-time visitors scrolling all photos) is the only risk; if it ever bites, serve R2 through a public custom domain instead of the Function.
- **R2 over 10 GB:** expected around Mar 2027 at ~100 MB a day; cost stays cents a month. `prune-media` deletes
  media no branch uses (older renders, items taken out of the album) after 14 days unused, so only what the page
  shows is paid for.
- **Quality differs from the artifact (Matt, 9 Dec 2026), same URLs:** the artifact keeps 720p videos (CRF 28) and 1080 px
  WebP q80 photos. For Cloudflare, `uv run video-1080` re-encodes each video from the album ORIGINAL to 1080p H.264
  (short side 1080, CRF 22 capped at 5 Mbit/s, HDR tone-mapped, ≤90 s, all metadata incl. location stripped and
  checked) and `uv run photo-hq` replaces each photo with a 2048 px WebP q88 from Apple's full-quality JPEG (no EXIF,
  colour profile kept). Both overwrite the R2 object under the same asset id, tracked in `media-1080.json` /
  `media-hq.json`. Roughly 3–16 MB per video and 150–300 KB per photo, so a year stays around 5–10 GB.
  Visitors who already opened a photo keep the cached old copy. Matt's rule: full quality, every photo, no archiving.
