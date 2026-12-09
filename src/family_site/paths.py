"""Where things live. familymap/ holds the page inputs; site/ is build output; FAMILY_MAP is the Claude project copy
(read only by sync-inputs and seed-photos, which run in the Claude nightly job)."""

import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SITE = REPO / "site"
DATA = Path(os.environ.get("FAMILY_DATA", REPO / "familymap"))  # page inputs + photo list (no exact GPS)
FAMILY_MAP = Path(os.environ.get("FAMILY_MAP", "/mnt/project-files/travel-plan/family-map"))
