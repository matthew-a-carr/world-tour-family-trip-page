"""Every third-party GitHub Action is pinned to a full commit SHA with its version in a comment, so a moved tag can't
change what runs with our secrets; Dependabot updates the SHA and the comment together (.github/dependabot.yml)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = sorted([*ROOT.glob(".github/workflows/*.y*ml"), *ROOT.glob(".github/actions/*/action.y*ml")])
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


def _token_places(text):
    """Where a workflow names the Cloudflare token: (job, the step's first line), "" for outside any job or step."""
    job = step = ""
    for line in text.splitlines():
        if re.match(r"\S", line):
            job = step = ""
        elif m := re.match(r"  (\w[\w-]*):", line):
            job, step = m.group(1), ""
        elif m := re.match(r"      - (.*)", line):
            step = m.group(1)
        elif re.match(r"    \w", line):  # a key of the job itself, which may also come after its steps
            step = ""
        if "secrets.CLOUDFLARE_API_TOKEN" in line:
            yield job, step


def test_only_the_steps_that_upload_or_deploy_get_the_cloudflare_token():
    """Tests and package installs run other people's code, so the token is never set for a whole workflow or job."""
    places = {f.name: set(_token_places(f.read_text())) for f in FILES if f.parent.name == "workflows"}
    assert {name: found for name, found in places.items() if found} == {
        "album-sync.yml": {("ingest", "name: Ingest new album items")},
        # infra runs only Terraform, which needs the token in every step
        "ci-cd.yml": {("check", "name: Deploy"), ("deploy", "uses: ./.github/actions/deploy"), ("infra", "")},
        "prune-media.yml": {("prune", "name: Prune unused media")},
        "prune-previews.yml": {("prune", "name: Delete previews of branches that are gone")},
    }


def test_a_command_copied_to_the_summary_can_still_fail_its_run():
    """`command | tee file` ends well even when the command fails, unless the step sets pipefail. Without it the nightly
    photo check showed green whatever it found. `shell: bash` in the local actions sets it already."""
    bad = []
    for f in FILES:
        if f.parent.name != "workflows":
            continue
        for step in re.split(r"^      - ", f.read_text(), flags=re.M)[1:]:
            code = [line for line in step.splitlines() if not line.strip().startswith("#")]
            tee = next((i for i, line in enumerate(code) if re.search(r"\|&? *tee\b", line)), None)
            if tee is not None and not any("set -o pipefail" in line for line in code[:tee]):
                bad.append(f"{f.name}: {step.splitlines()[0]}")
    assert not bad, "\n".join(bad)
