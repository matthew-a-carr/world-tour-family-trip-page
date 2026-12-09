"""The family page build, ported from the Claude project's family-map/ so GitHub Actions can run it from repo data.

Data lives in familymap/ at the repo root (see docs/how-it-works.md). The photo list there has NO exact GPS: each photo
carries a rounded area (0.1°, about 11 km) to pick the stop on travel days, a place name worked out once at ingest from
the exact location, and the day's trail km goes in trail.json. Exact GPS is used only in memory while ingesting.
"""
