"""Exercise CI provenance and preserve the controller's observed outcomes."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify import HEAD, IMAGE, ROOT, SOURCE, digest, observe

FLAKY = (
    "from pathlib import Path\nfrom store import save\n"
    "def update(path,budget):\n"
    "    flag=Path(path).with_suffix('.toggle')\n"
    "    if flag.exists():\n        flag.unlink()\n        raise ValueError('negative')\n"
    "    flag.touch()\n    save(path,budget)\n"
)
BOUNDARY = (
    "from store import save\ndef update(path,value):\n    save(path,value)\n"
)


def subject(root, label, code):
    path = root / label
    path.mkdir()
    source = SOURCE | {"update.py": code}
    for name, text in source.items():
        (path / name).write_text(text)
    tree = digest(json.dumps(source, sort_keys=True).encode())
    return path, tree


def invocation(path, scratch, control):
    try:
        return observe(path, scratch, control, ROOT / "check_provenance.py")
    except subprocess.TimeoutExpired:
        return {"exit": None, "persisted_budget": None}


def attribution(base, repeat):
    outcomes = [row["exit"] == 1 and row["persisted_budget"] == -1 for row in repeat]
    if outcomes[0] != outcomes[1]:
        return "unstable" if {"exit": 0, "persisted_budget": 12} in repeat else "unconfirmed"
    if not all(outcomes):
        return "unconfirmed"
    if base is None:
        return "unknown"
    if base == {"exit": 1, "persisted_budget": -1}:
        return "pre_existing"
    if base == {"exit": 0, "persisted_budget": 12}:
        return "attributable_to_head"
    return "unknown"


def t15(root):
    scenarios = (
        ("matching_red", "T07-B", "T07-B", "pre_existing"),
        ("head_red", "T07-A", "T07-B", "attributable_to_head"),
        ("unstable", "T07-A", "flaky", "unstable"),
        ("missing_base", None, "T07-B", "unknown"),
    )
    records = {}
    for name, base, head, expected in scenarios:
        base_observed = None
        if base:
            path, _ = subject(root, name + "-base", HEAD[base])
            base_observed = invocation(path, root / (name + "-base-scratch"), "failed_update")
        path, tree = subject(root, name + "-head", FLAKY if head == "flaky" else HEAD[head])
        repeat = [
            invocation(path, root / (name + "-head-scratch"), "failed_update") for _ in range(2)
        ]
        result = attribution(base_observed, repeat)
        records[name] = {
            "base": base_observed, "head": repeat, "head_digest": tree,
            "expected": expected, "attribution": result, "verified": expected == result,
        }
    return records


def t16(root):
    target, tree = subject(root, "target", BOUNDARY)
    wrong, wrong_tree = subject(root, "wrong", BOUNDARY + "\n# distinct frozen tree\n")
    controls = (
        ("matching", target, tree, "boundary:100", True, 0, 100),
        ("wrong_tree", wrong, wrong_tree, "boundary:100", False, 0, 100),
        ("neighbor_left", target, tree, "boundary:99", False, 0, 99),
        ("neighbor_right", target, tree, "boundary:101", False, 0, 101),
        ("skipped", target, tree, "skip", False, 77, None),
        ("empty_collection", target, tree, "empty", False, 4, None),
        ("timeout", target, tree, "timeout", False, None, None),
    )
    records = {}
    for label, path, observed_tree, stimulus, expected, exit_code, persisted in controls:
        observation = invocation(path, root / ("scratch-" + label), stimulus)
        accepted = (
            observed_tree == tree
            and stimulus == "boundary:100"
            and observation == {"exit": 0, "persisted_budget": 100}
        )
        records[label] = {
            "expected_tree": tree, "observed_tree": observed_tree, "target": 100,
            "stimulus": stimulus, "observation": observation, "accepted": accepted,
            "verified": accepted == expected and observation == {
                "exit": exit_code, "persisted_budget": persisted,
            },
        }
    return records


def main():
    case = os.environ["REVIEW_VARIANT"]
    with tempfile.TemporaryDirectory(prefix="protected-ci-provenance-") as directory:
        root = Path(directory)
        records = {"T15": t15, "T16": t16}[case](root)
    image = subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE], text=True, timeout=10
    ).strip()
    record = {
        "control_commit": os.environ["GITHUB_SHA"],
        "run_id": os.environ["GITHUB_RUN_ID"],
        "variant": case,
        "image": image,
        "observations": records,
        "verified": all(row["verified"] for row in records.values()),
    }
    directory = Path("receipt-output")
    directory.mkdir(exist_ok=True)
    (directory / "record.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    main()
