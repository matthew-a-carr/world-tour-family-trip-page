"""Upload one object to the media bucket with wrangler (CLOUDFLARE_API_TOKEN + CLOUDFLARE_ACCOUNT_ID from the env)."""

import subprocess
from pathlib import Path

BUCKET = "family-trip-media"


def put(path: Path, key: str, content_type: str) -> None:
    cmd = ["npx", "--yes", "wrangler@4", "r2", "object", "put", f"{BUCKET}/{key}", "--file", str(path)]
    subprocess.run([*cmd, "--content-type", content_type, "--remote"], check=True, stdout=subprocess.DEVNULL)
