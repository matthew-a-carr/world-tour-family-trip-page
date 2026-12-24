"""Every third-party GitHub Action is pinned to a full commit SHA with its version in a comment, so a moved tag can't
change what runs with our secrets; Dependabot updates the SHA and the comment together (.github/dependabot.yml)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = sorted([*ROOT.glob(".github/workflows/*.yml"), *ROOT.glob(".github/actions/*/action.yml")])
USES = re.compile(r"^\s*(?:- )?uses:\s*(\S+)(.*)$")
PINNED = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")
VERSION = re.compile(r"^\s*# v\d+\.\d+\.\d+$")


def test_every_action_is_pinned_to_a_sha_with_its_version():
    seen, bad = 0, []
    for f in FILES:
        for n, line in enumerate(f.read_text().splitlines(), 1):
            m = USES.match(line)
            if not m or m.group(1).startswith("./"):
                continue
            seen += 1
            if not (PINNED.match(m.group(1)) and VERSION.match(m.group(2))):
                bad.append(f"{f.relative_to(ROOT)}:{n}: {line.strip()}")
    assert seen > 10
    assert not bad, "\n".join(bad)


def test_dependabot_covers_the_local_composite_actions():
    cfg = (ROOT / ".github/dependabot.yml").read_text()
    assert "/.github/actions/*" in cfg
