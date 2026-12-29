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
  subgraph CF["Cloudflare"]
    WK[Album watcher Worker<br/>cron every 5 min]
    R2[(R2 family-trip-media)]
    PG[Pages project<br/>+ functions/_blob]
  end
  subgraph GH["GitHub"]
    AS[album-sync.yml<br/>uv run ingest]
    R[(repo main<br/>familymap/ + infra/)]
    W[ci-cd.yml<br/>build-site, check, deploy]
  end
  subgraph Claude["Claude project (nightly 23:03 ICT)"]
    C[captions + Vietnamese<br/>route, places]
    SI[uv run sync-inputs]
  end
  V[Vercel DNS<br/>world-tour CNAME]
  FAM[👪 Family<br/>world-tour.matthewcarr.dev]

  P -->|post| A
  WK -->|count + newest item| A
  WK -->|album-changed| AS
  AS -->|new items| A
  AS -->|2048 px WebP, 1080p video| R2
  AS -->|photos.json, no exact GPS| R
  AS -->|workflow_dispatch| W
  C --> SI -->|git push| R
  R -->|push| W
  W -->|wrangler pages deploy| PG
  W -->|terraform apply| WK
  FAM -->|DNS| V --> PG
  PG -->|/_blob/id| R2
```

## 2. New photos (album sync) and the nightly run

```mermaid
sequenceDiagram
  autonumber
  participant WK as Album watcher Worker
  participant GA as GitHub Actions
  participant I as iCloud album
  participant R2 as Cloudflare R2
  participant GH as GitHub main
  participant P as Cloudflare Pages
  participant J as Claude nightly 23:03
  WK->>GA: album-changed (within 5 min of an upload)
  GA->>I: list items (anonymous, album token)
  GA->>GA: new master ids → resize/encode, strip EXIF/GPS, place name, area
  GA->>R2: put sha256 ids
  GA->>GH: commit familymap/photos.json + trail.json
  GA->>GA: CI/CD: build-site → check-site
  GA->>P: wrangler pages deploy (production)
  J->>J: captions, photo of the day, Vietnamese (uv run i18n-todo)
  J->>GH: uv run sync-inputs, push familymap/
  GH->>GA: push → build and deploy again
```

## 3. CI/CD pipeline

```mermaid
flowchart TD
  push([git push / album sync / 00:05 ICT daily]) --> check
  check["check (uv, Python 3.14)<br/>ruff, pytest, build site/ from familymap/,<br/>privacy + size guard, Worker tests"] -->|fail| stop([❌ stop, nothing deployed])
  check -->|pass| changed{"infra/, worker/ or .github/ changed,<br/>a new branch, or a full run?"}
  changed -->|no| direct["check job deploys<br/>live on main, preview on any other branch"]
  changed -->|yes| infra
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

A photo whose download fails or won't decode is dropped from memory and Cache Storage and tried again (1.5 s, 4 s, 10 s,
25 s, then straight from `/_blob/<id>`), when the phone comes back online, and whenever it is scrolled into view again. A
download that gets no bytes for 20 s is given up and counts as failed (the clock restarts with each piece that arrives),
so a bad connection never leaves a photo as the blurred placeholder (16 Dec 2026, `tests/layout/photo-retry.test.cjs`).

## 5. Infrastructure (Terraform `infra/`)

```mermaid
flowchart LR
  subgraph TF["Terraform (applied by Actions on main)"]
    b[cloudflare_r2_bucket.media<br/>prevent_destroy]
    p[cloudflare_pages_project.site<br/>MEDIA binding: prod + preview]
    d[cloudflare_pages_domain.site<br/>world-tour.matthewcarr.dev]
    w[cloudflare_workers_script.album_watcher<br/>MEDIA + secrets, no public URL]
    c[cloudflare_workers_cron_trigger<br/>*/5 * * * *]
  end
  st[(R2 world-tour-tfstate<br/>state, made by hand)]
  dns[Vercel DNS CNAME<br/>added once via Claude's Vercel connector]
  b --> p --> d
  b --> w --> c
  TF -. state .- st
  d -. needs .- dns
```

## 6. Album watcher (every 5 minutes)

```mermaid
sequenceDiagram
  autonumber
  participant CR as Cloudflare cron
  participant WK as Album watcher Worker
  participant I as iCloud album
  participant R2 as R2 _state/album-watch.json
  participant GH as GitHub Actions
  CR->>WK: */5 * * * *
  WK->>I: resolve (anonymous), item count, newest item
  WK->>R2: read last seen / last sent
  alt unchanged since last sent
    WK->>R2: save, nothing sent
  else changed and WORKER_GITHUB_TOKEN set
    WK->>GH: repository_dispatch album-changed
    GH->>GH: album-sync.yml: ingest, commit, build, deploy
    WK->>R2: save as sent
  else changed, no token yet
    WK->>R2: save, held until the token exists
  end
```

## Secrets

| Secret | Where | Used by |
|---|---|---|
| `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID` | GitHub Actions | terraform, wrangler pages deploy, album sync R2 uploads |
| `TF_STATE_ACCESS_KEY_ID`, `TF_STATE_SECRET_ACCESS_KEY` | GitHub Actions | terraform state in R2 |
| `ALBUM_TOKEN` | GitHub Actions (+ Terraform → Worker secret) | CI privacy check; album sync reads the album; Worker reads the album count |
| `WORKER_GITHUB_TOKEN` → `GITHUB_DISPATCH_TOKEN` | GitHub Actions → Terraform → Worker secret | Worker sends `album-changed` |
| `CLOUDFLARE_API_TOKEN` (R2-only), `CLOUDFLARE_ACCOUNT_ID`, `ICLOUD_ALBUM_TOKEN` | Claude environment | hand runs of ingest / photo-hq / video-1080 |
