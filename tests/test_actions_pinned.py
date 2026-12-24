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


def test_npx_tools_run_an_exact_version():
    """`npx --yes <tool>@4` would fetch whatever 4.x is newest, with the Cloudflare token in reach (review, 24 Dec).
    Dependabot can't see these, so bump them by hand: the workflows, and r2.WRANGLER for the Python tools."""
    from family_site import r2

    assert re.fullmatch(r"wrangler@\d+\.\d+\.\d+", r2.WRANGLER)
    assert r2.WRANGLER in (ROOT / ".github/actions/deploy/action.yml").read_text()
    src = [p for p in (ROOT / "src").rglob("*.py")]
    assert not [p for p in src if re.search(r"[\"']wrangler@", p.read_text()) and p.name != "r2.py"]
    loose = []
    for f in FILES:
        for n, line in enumerate(f.read_text().splitlines(), 1):
            for m in re.finditer(r"\b(?:npx(?: --yes)?|npm i[^@]*?)\s+(@?[\w./-]+)@([\w.^~*-]+)", line):
                if not re.fullmatch(r"\d+\.\d+\.\d+", m.group(2)):
                    loose.append(f"{f.relative_to(ROOT)}:{n}: {m.group(0)}")
    assert not loose, "\n".join(loose)


def test_tests_and_installs_never_see_the_cloudflare_token():
    """In the jobs that run tests or install packages, the token is set only on the steps that upload or deploy."""
    for name, jobs in {"ci-cd.yml": ("check", "deploy"), "album-sync.yml": ("ingest",)}.items():
        text = (ROOT / ".github/workflows" / name).read_text()
        for job in jobs:
            head = re.search(rf"^  {job}:\n(.*?)^    steps:\n", text, re.M | re.S).group(1)
            assert "secrets." not in head, f"{name}: {job} gives a secret to every step"
