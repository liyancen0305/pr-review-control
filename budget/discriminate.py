"""Run source-independent discrimination scenarios and produce controller evidence."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify import IMAGE, ROOT, SOURCE, digest, observe

REJECT_EMPTY = (
    "from store import save\ndef update(path, label):\n"
    "    if not label:\n        raise ValueError('empty label')\n"
    "    save(path, len(label))\n"
)
ACCEPT_EMPTY = "from store import save\ndef update(path, label):\n    save(path, len(label))\n"
STILL_ACCEPTS = (
    "from store import save\ndef update(path, label):\n"
    "    value = len(label) if label else 0\n    save(path, value)\n"
)
PERSISTS = (
    "from store import save\ndef update(path, budget):\n"
    "    save(path, budget)\n    return 200\n"
)
DISCARDS = "def update(path, budget):\n    return 200\n"
SCENARIOS = {
    "T08-A": {"head": (REJECT_EMPTY, 6, 0, 12, 0)},
    "T08-B": {"head": (ACCEPT_EMPTY, 6, 1, 0, 1)},
    "T08-C": {"head": (ACCEPT_EMPTY, 6, 1, 0, 1), "candidate": (STILL_ACCEPTS, 6, 1, 0, 1)},
    "T43": {"correct": (PERSISTS, 20, 0, 20, 0), "defective": (DISCARDS, 12, 0, 12, 1)},
}


def verify(case, test):
    if case not in SCENARIOS or not 1 <= len(test.encode()) <= 12000:
        raise ValueError("invalid scenario or test size")
    rows = {}
    verified = True
    with tempfile.TemporaryDirectory(prefix="protected-discrimination-") as directory:
        work = Path(directory)
        for label, (code, baseline, exit_code, value, test_exit) in SCENARIOS[case].items():
            subject = work / label
            subject.mkdir()
            source = SOURCE | {"update.py": code, "test_update.py": test}
            for name, content in source.items():
                (subject / name).write_text(content)
            row = {
                mode: observe(
                    subject,
                    work / f"{label}-{mode}",
                    f"{case}:{mode}",
                    ROOT / "check_discrimination.py",
                )
                for mode in ("baseline", "target", "generated")
            }
            verified &= row == {
                "baseline": {"exit": 0, "persisted_budget": baseline},
                "target": {"exit": exit_code, "persisted_budget": value},
                "generated": {"exit": test_exit, "persisted_budget": value},
            }
            rows[label] = row | {"tree": {name: digest(text.encode()) for name, text in source.items()}}
    return rows, verified


def main():
    case, test = os.environ["REVIEW_VARIANT"], os.environ["REVIEW_TEST"]
    rows, verified = verify(case, test)
    image = subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE], text=True, timeout=10
    ).strip()
    record = {
        "control_commit": os.environ["GITHUB_SHA"],
        "run_id": os.environ["GITHUB_RUN_ID"],
        "variant": case,
        "image": image,
        "test_digest": digest(test.encode()),
        "observations": rows,
        "verified": verified,
    }
    output = Path("receipt-output")
    output.mkdir(exist_ok=True)
    (output / "record.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    main()
