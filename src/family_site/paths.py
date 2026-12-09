"""Where things live. The repo root holds site/; the page sources live in the Claude project folder."""

import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SITE = REPO / "site"
FAMILY_MAP = Path(os.environ.get("FAMILY_MAP", "/mnt/project-files/travel-plan/family-map"))
