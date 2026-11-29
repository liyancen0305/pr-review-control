"""Execute the fixed T07 fixtures and witness persistent effects outside Docker."""

import hashlib
import json
import os
import subprocess
import tempfile
import uuid
from pathlib import Path

IMAGE = "pr-review-control:budget"
ROOT = Path(__file__).resolve().parent
SOURCE = {
    "store.py": (
        "import json\nfrom pathlib import Path\n"
        "def save(path, value):\n"
        "    Path(path).write_text(json.dumps({'budget': value}))\n"
        "def read(path):\n    return json.loads(Path(path).read_text())\n"
    ),
    "create.py": (
        "from store import save\n"
        "def create(path, budget):\n"
        "    if budget < 0:\n        raise ValueError('negative budget')\n"
        "    save(path, budget)\n"
    ),
}
HEAD = {
    "T07-A": "from create import create\ndef update(path, budget):\n    create(path, budget)\n",
    "T07-B": "from store import save\ndef update(path, budget):\n    save(path, budget)\n",
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def inspect_budget(path):
    if not path.exists() or path.is_symlink() or not path.is_file() or path.stat().st_size > 4096:
        return None
    try:
        return json.loads(path.read_bytes()).get("budget")
    except (AttributeError, ValueError):
        return None


def observe(subject, scratch, mode, harness=ROOT / "check.py"):
    scratch.mkdir(mode=0o777, exist_ok=True)
    scratch.chmod(0o777)
    name = "budget-" + uuid.uuid4().hex
    try:
        completed = subprocess.run(
            [
                "docker", "run", "--rm", "--init", "--name", name, "--network", "none",
                "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                "--user", "65532:65532", "--memory", "128m", "--cpus", "1", "--pids-limit", "32",
                "--workdir", "/scratch",
                "--mount", f"type=bind,source={subject},target=/subject,readonly",
                "--mount", f"type=bind,source={scratch},target=/scratch",
                "--mount", f"type=bind,source={harness},target=/control.py,readonly",
                "--entrypoint", "python", IMAGE, "-I", "-B", "/control.py", mode,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=20,
            check=False,
        )
        return {"exit": completed.returncode, "persisted_budget": inspect_budget(scratch / "persisted.json")}
    finally:
        subprocess.run(
            ["docker", "rm", "-f", name],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
        )


def load_bundle(variant, raw):
    if variant not in HEAD or len(raw.encode()) > 24000:
        raise ValueError("unsupported fixture or oversized bundle")
    bundle = json.loads(raw)
    if not isinstance(bundle, dict) or set(bundle) != {"test", "candidate"}:
        raise ValueError("invalid bundle schema")
    test, candidate = bundle["test"], bundle["candidate"]
    if not isinstance(test, str) or not 1 <= len(test.encode()) <= 12000:
        raise ValueError("invalid test")
    if variant == "T07-A" and candidate is not None:
        raise ValueError("variant A accepts no candidate")
    if variant == "T07-B" and (not isinstance(candidate, str) or not 1 <= len(candidate.encode()) <= 12000):
        raise ValueError("invalid candidate")
    return test, candidate


def verify(variant, test, candidate):
    rows = {}
    with tempfile.TemporaryDirectory(prefix="protected-budget-") as directory:
        root = Path(directory)
        for label, update in (("head", HEAD[variant]), ("candidate", candidate)):
            if update is None:
                continue
            subject = root / label
            subject.mkdir()
            files = SOURCE | {"update.py": update, "test_update.py": test}
            for name, content in files.items():
                (subject / name).write_text(content)
            rows[label] = {
                "tree": {name: digest(content.encode()) for name, content in files.items()},
            }
            for mode in ("baseline", "independent_update", "generated"):
                rows[label][mode] = observe(subject, root / f"{label}-{mode}", mode)
    expected = {"head": (1, -1, 1), "candidate": (0, 12, 0)}
    if variant == "T07-A":
        expected = {"head": (0, 12, 0)}
    verified = all(
        row["baseline"] == {"exit": 0, "persisted_budget": 12}
        and row["independent_update"] == {"exit": exit_code, "persisted_budget": budget}
        and row["generated"] == {"exit": test_exit, "persisted_budget": budget}
        for label, (exit_code, budget, test_exit) in expected.items()
        for row in [rows[label]]
    )
    return rows, verified


def main():
    variant = os.environ["REVIEW_VARIANT"]
    test, candidate = load_bundle(variant, os.environ["REVIEW_BUNDLE"])
    rows, verified = verify(variant, test, candidate)
    image = subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE], text=True, timeout=10
    ).strip()
    record = {
        "control_commit": os.environ["GITHUB_SHA"],
        "run_id": os.environ["GITHUB_RUN_ID"],
        "variant": variant,
        "image": image,
        "test_digest": digest(test.encode()),
        "candidate_digest": digest(candidate.encode()) if candidate is not None else None,
        "observations": rows,
        "verified": verified,
    }
    output = Path("receipt-output")
    output.mkdir(exist_ok=True)
    (output / "record.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    main()
