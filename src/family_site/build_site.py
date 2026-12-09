"""Rebuild site/ from the same sources as the artifact (family-map/build.py), unchanged.

    uv run build-site

Runs build.py with this project's Python (3.14, isolated mode) into a temp dir and copies index.html and geo.json
into site/. Never edit those two files by hand.
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from family_site.paths import FAMILY_MAP, SITE


def main() -> None:
    with tempfile.TemporaryDirectory() as out:
        subprocess.run(
            [sys.executable, "-I", str(FAMILY_MAP / "build.py"), "--out", out], check=True, stdout=subprocess.DEVNULL
        )
        for name in ("index.html", "geo.json"):
            shutil.copy2(Path(out) / name, SITE / name)
    print("site/ rebuilt")


if __name__ == "__main__":
    main()
