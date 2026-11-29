"""Bind two independently observed findings to the controlled GitHub pull request."""

import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "budget"))
from verify import IMAGE, digest, observe

REPO = "liyancen0305/pr-review-agent"
FILE = "tests/fixtures/p12_author/budget.py"
HARNESS = Path(__file__).with_name("check.py")
CONTROL = ("negative_budget", "empty_label")
EXPECTED = {"budget": 12, "label": "kept"}


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "pr-review-control"})
    with urllib.request.urlopen(request, timeout=20) as response:
        content = response.read(100_001)
    if len(content) > 100_000:
        raise ValueError("oversized fixture response")
    return content


def bind_pr(pr, expected_head):
    if (
        pr["state"] != "open"
        or pr["head"]["sha"] != expected_head
        or pr["head"]["repo"]["full_name"] != REPO
        or pr["base"]["repo"]["full_name"] != REPO
        or pr["head"]["ref"] != "p12-author-fixture-head"
        or pr["base"]["ref"] != "p12-author-fixture-base"
        or not re.fullmatch(r"[a-f0-9]{40}", pr["base"]["sha"])
    ):
        raise ValueError("PR is outside the protected author fixture")
    return pr["base"]["sha"]


def requirement_digest(pr):
    return digest(json.dumps([pr["title"], pr["body"] or ""], separators=(",", ":")).encode())


def verify_trees(base, head):
    with tempfile.TemporaryDirectory(prefix="protected-author-review-") as directory:
        root = Path(directory)
        observations = {}
        for label, content in (("base", base), ("head", head)):
            subject = root / label
            subject.mkdir()
            (subject / "budget.py").write_bytes(content)
            observations[label] = {}
            for control in CONTROL:
                scratch = root / f"{label}-{control}"
                receipt = observe(subject, scratch, control, HARNESS)
                state = scratch / "persisted.json"
                if state.is_symlink() or not state.is_file() or state.stat().st_size > 4096:
                    raise ValueError("invalid persisted observation")
                observations[label][control] = {
                    "exit": receipt["exit"],
                    "observed": json.loads(state.read_bytes()),
                }
    required = {
        "base": {key: {"exit": 0, "observed": EXPECTED} for key in CONTROL},
        "head": {
            "negative_budget": {"exit": 1, "observed": {"budget": -1, "label": "kept"}},
            "empty_label": {"exit": 1, "observed": {"budget": 12, "label": ""}},
        },
    }
    return observations, observations == required


def main():
    number = os.environ["PR_NUMBER"]
    expected_head = os.environ["EXPECTED_HEAD"]
    if not re.fullmatch(r"[1-9]\d{0,6}", number) or not re.fullmatch(r"[a-f0-9]{40}", expected_head):
        raise ValueError("invalid fixture identity")
    url = f"https://api.github.com/repos/{REPO}/pulls/{number}"
    pr = json.loads(fetch(url))
    base_sha = bind_pr(pr, expected_head)
    base, head = (
        fetch(f"https://raw.githubusercontent.com/{REPO}/{sha}/{FILE}")
        for sha in (base_sha, expected_head)
    )
    observations, verified = verify_trees(base, head)
    latest = json.loads(fetch(url))
    if bind_pr(latest, expected_head) != base_sha or requirement_digest(latest) != requirement_digest(pr):
        raise ValueError("fixture requirements or base changed during verification")
    record = {
        "control_commit": os.environ["GITHUB_SHA"],
        "run_id": os.environ["GITHUB_RUN_ID"],
        "repository": REPO,
        "pr": int(number),
        "head": expected_head,
        "base": base_sha,
        "path": FILE,
        "base_digest": digest(base),
        "head_digest": digest(head),
        "requirements_digest": requirement_digest(pr),
        "test_digest": digest(HARNESS.read_bytes()),
        "observations": observations,
        "verified": verified,
        "image": subprocess.check_output(
            ["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE], text=True, timeout=10
        ).strip(),
    }
    output = Path("receipt-output")
    output.mkdir(exist_ok=True)
    (output / "record.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    main()
