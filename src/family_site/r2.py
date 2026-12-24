"""Upload one object to the media bucket with wrangler (CLOUDFLARE_API_TOKEN + CLOUDFLARE_ACCOUNT_ID from the env)."""

import subprocess
from pathlib import Path

BUCKET = "family-trip-media"
# An exact version: a range like wrangler@4 would fetch whatever is newest, with the Cloudflare token in reach.
# Dependabot can't see it, so keep it the same as .github/actions/deploy/action.yml and bump both by hand.
WRANGLER = "wrangler@4.177.0"


def put(path: Path, key: str, content_type: str) -> None:
    cmd = ["npx", "--yes", WRANGLER, "r2", "object", "put", f"{BUCKET}/{key}", "--file", str(path)]
    subprocess.run([*cmd, "--content-type", content_type, "--remote"], check=True, stdout=subprocess.DEVNULL)


def get(key: str) -> bytes | None:
    """One object's bytes, or None when it isn't there (or can't be read)."""
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "o"
        cmd = ["npx", "--yes", WRANGLER, "r2", "object", "get", f"{BUCKET}/{key}", "--file", str(out), "--remote"]
        r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return out.read_bytes() if r.returncode == 0 and out.is_file() else None


def put_bytes(data: bytes, key: str, content_type: str = "application/json") -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "o"
        f.write_bytes(data)
        put(f, key, content_type)
