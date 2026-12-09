# Architecture diagrams

How the family page gets from a phone photo to a family member's screen. Narrative detail is in
[how-it-works.md](how-it-works.md); setup and secrets in [setup.md](setup.md).

## 1. End-to-end flow

```mermaid
flowchart LR
  subgraph Phones["📱 Matt and Tina"]
    P[Photos and videos]
  end
  subgraph Apple["iCloud"]
    A[(Shared album<br/>originals with GPS)]
  end
  subgraph Claude["Claude project (nightly job, 23:03 ICT)"]
    F[fetch_photos.py<br/>resize, strip EXIF/GPS,<br/>re-encode video]
    S[(Sheet Route tab<br/>→ route.json)]
    C[captions.py + i18n.py<br/>Claude writes captions<br/>and Vietnamese]
    B[build.py<br/>index.html + geo.json]
    U[uv run sync-media]
    G[uv run build-site<br/>+ check-site]
  end
  subgraph Art["Claude artifact (parallel)"]
    AR[Family page artifact<br/>1 GB asset cap]
  end
  subgraph GH["GitHub"]
    R[(world-tour-family-trip-page<br/>site/ + infra/)]
    W[Actions CI/CD]
  end
  subgraph CF["Cloudflare"]
    R2[(R2 family-trip-media<br/>key = asset id)]
    WK[Album watcher Worker<br/>cron every 30 min]
    PG[Pages project<br/>+ functions/_blob]
  end
  V[Vercel DNS<br/>world-tour CNAME]
  FAM[👪 Family<br/>world-tour.matthewcarr.dev]

  P -->|post| A
  A -->|token from secret| F
  S --> B
  F --> C --> B
  B -->|publish| AR
  F --> U -->|wrangler r2 put| R2
  B --> G -->|git push main| R
  R --> W -->|terraform apply| CF
  W -->|wrangler pages deploy| PG
  W -->|terraform apply| WK
  WK -->|count + newest item| A
  WK -->|album-changed| R
  FAM -->|DNS| V --> PG
  PG -->|/_blob/id| R2
```

## 2. Nightly run

```mermaid
sequenceDiagram
  autonumber
  participant T as Scheduled task 23:03
  participant J as Claude nightly session
  participant I as iCloud album
  participant A as Claude artifact
  participant R2 as Cloudflare R2
  participant GH as GitHub main
  participant GA as GitHub Actions
  participant P as Cloudflare Pages

  T->>J: start fresh session (family-page.md)
  J->>I: fetch new items (album token)
  I-->>J: photos and videos
  J->>J: strip GPS, resize, encode, curate
  J->>J: captions + translations for new days
  J->>J: build.py → index.html, geo.json
  J->>A: upload new assets, publish page
  J->>R2: uv run sync-media (new asset ids only)
  J->>J: uv run build-site + check-site
  J->>GH: commit site/ and push (only if changed)
  GH->>GA: push event
  GA->>GA: check → terraform plan/apply
  GA->>P: wrangler pages deploy (production)
  J-->>T: post one line (or "no new photos")
```

## 3. CI/CD pipeline

```mermaid
flowchart TD
  push([git push]) --> check
  check["check (uv, Python 3.14)<br/>ruff, pytest, privacy + size guard<br/>function + Worker tests"] -->|fail| stop([❌ stop, nothing deployed])
  check -->|pass| infra
  infra["infra<br/>terraform init (state in R2 world-tour-tfstate)<br/>fmt, validate, plan"] --> isMain{branch is main?}
  isMain -->|yes| apply[terraform apply] --> prod["deploy: wrangler pages deploy<br/>→ world-tour.matthewcarr.dev"]
  isMain -->|no| prev["deploy: wrangler pages deploy --branch<br/>→ preview URL in run summary"]
  prev --> review([Matt checks on phone → merge to main])
```

## 4. Page request (what a visitor's phone does)

```mermaid
sequenceDiagram
  participant B as Visitor's browser
  participant DNS as Vercel DNS
  participant P as Cloudflare Pages
  participant Fn as functions/_blob/[id].js
  participant R2 as R2 bucket
  participant CS as Browser Cache Storage

  B->>DNS: world-tour.matthewcarr.dev
  DNS-->>B: CNAME → <project>.pages.dev
  B->>P: GET / (no-cache, noindex)
  P-->>B: index.html + geo.json
  loop each photo/video scrolled into view
    B->>CS: cached by content hash?
    alt cached
      CS-->>B: show instantly
    else not cached
      B->>Fn: GET /_blob/<id> (Range for video)
      Fn->>R2: get(id, range)
      R2-->>Fn: bytes
      Fn-->>B: 200/206, immutable 1 year
      B->>CS: store
    end
  end
```

## 5. Infrastructure (Terraform `infra/`)

```mermaid
flowchart LR
  subgraph TF["Terraform (applied by Actions on main)"]
    b[cloudflare_r2_bucket.media<br/>prevent_destroy]
    p[cloudflare_pages_project.site<br/>MEDIA binding: prod + preview]
    d[cloudflare_pages_domain.site<br/>world-tour.matthewcarr.dev]
    w[cloudflare_workers_script.album_watcher<br/>MEDIA + secrets, no public URL]
    c[cloudflare_workers_cron_trigger<br/>*/30 * * * *]
  end
  st[(R2 world-tour-tfstate<br/>state, made by hand)]
  dns[Vercel DNS CNAME<br/>added once via Claude's Vercel connector]
  b --> p --> d
  b --> w --> c
  TF -. state .- st
  d -. needs .- dns
```

## 6. Album watcher (every 30 minutes)

```mermaid
sequenceDiagram
  autonumber
  participant CR as Cloudflare cron
  participant WK as Album watcher Worker
  participant I as iCloud album
  participant R2 as R2 _state/album-watch.json
  participant GH as GitHub Actions
  CR->>WK: */30 * * * *
  WK->>I: resolve (anonymous), item count, newest item
  WK->>R2: read last seen / last sent
  alt unchanged since last sent
    WK->>R2: save, nothing sent
  else changed, first time seen
    WK->>R2: save as "settling" (Tina may still be uploading)
  else same change held for 30 min
    WK->>GH: repository_dispatch album-changed
    GH->>GH: album-sync.yml (records it for now)
    WK->>R2: save as sent
  end
```

## Secrets

| Secret | Where | Used by |
|---|---|---|
| `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID` | GitHub Actions | terraform, wrangler pages deploy |
| `TF_STATE_ACCESS_KEY_ID`, `TF_STATE_SECRET_ACCESS_KEY` | GitHub Actions | terraform state in R2 |
| `ALBUM_TOKEN` | GitHub Actions → Terraform → Worker secret | CI privacy check; Worker reads the album count |
| `WORKER_GITHUB_TOKEN` → `GITHUB_DISPATCH_TOKEN` | GitHub Actions → Terraform → Worker secret | Worker sends `album-changed` |
| `CLOUDFLARE_API_TOKEN` (R2-only), `CLOUDFLARE_ACCOUNT_ID`, `ICLOUD_ALBUM_TOKEN` | Claude environment | nightly job: fetch + upload |
