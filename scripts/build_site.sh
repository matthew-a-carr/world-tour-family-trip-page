#!/usr/bin/env bash
# Rebuild site/ from the same sources as the artifact (family-map/build.py), unchanged.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FM="${FAMILY_MAP:-/mnt/project-files/travel-plan/family-map}"
OUT="$(mktemp -d)"
python3 -I "$FM/build.py" --out "$OUT" >/dev/null
cp "$OUT/index.html" "$OUT/geo.json" "$ROOT/site/"
rm -rf "$OUT"
echo "site/ rebuilt"
