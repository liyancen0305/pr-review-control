"""Observe an exact mechanical delta for an allowlisted public repository."""

import ast
import hashlib
import io
import json
import os
import re
import subprocess
import tempfile
import tokenize
import urllib.request
from pathlib import Path

REPO = "liyancen0305/pr-review-agent"
OID = re.compile(r"[0-9a-f]{40}")
PATH = re.compile(r"(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_-]+\.py")


def git(repo, *args, data=None, env=None):
    return subprocess.run(
        ["git", "-C", str(repo), *args], input=data, env=env, check=True,
        capture_output=True, timeout=30,
    ).stdout


def pr_metadata(number):
    with urllib.request.urlopen(
        f"https://api.github.com/repos/{REPO}/pulls/{number}", timeout=15,
    ) as response:
        pr = json.load(response)
    if (
        pr["state"] != "open"
        or any(pr[name]["repo"]["full_name"] != REPO for name in ("base", "head"))
        or (pr["body"] or "").strip().lower() not in {"", "format only", "apply ruff formatting"}
    ):
        raise ValueError("PR state, repository, or description is outside the profile")
    return pr


def sha256(value):
    return hashlib.sha256(value).hexdigest()


def format_blob(image, value):
    if len(value) > 128 * 1024:
        raise ValueError("blob exceeds profile limit")
    outcome = subprocess.run(
        [
            "docker", "run", "--rm", "--interactive", "--pull=never", "--network=none",
            "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
            "--memory=128m", "--pids-limit=32", "--cpus=1", image,
        ],
        input=value, capture_output=True, check=True, timeout=15,
    )
    return outcome.stdout


def signature(value):
    # This conservative profile excludes comments so directives need no interpretation.
    if any(token.type == tokenize.COMMENT for token in tokenize.tokenize(io.BytesIO(value).readline)):
        raise ValueError("comments are outside the runner's mechanical profile")
    return ast.dump(ast.parse(value.decode("utf-8"), type_comments=True))


FIXTURE_PATH = "examples/p05_receipt/subject.py"
FIXTURE_SOURCE = b"def square(value):\n    return value * value\n"
FIXTURE_CASES = (("negative", -4, 16), ("zero", 0, 0), ("positive", 5, 25))
FIXTURE_DRIVER = """
import json
import sys

namespace = {}
exec(compile(sys.stdin.buffer.read(), "subject.py", "exec"), namespace)
cases = json.loads(sys.argv[1])
print(json.dumps({name: namespace["square"](value) for name, value, _ in cases}))
"""


def fixture_tests(image, value):
    cases = json.dumps(FIXTURE_CASES, separators=(",", ":"))
    outcome = subprocess.run(
        [
            "docker", "run", "--rm", "--interactive", "--pull=never", "--network=none",
            "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
            "--memory=128m", "--pids-limit=32", "--cpus=1", "--entrypoint=python",
            image, "-I", "-B", "-c", FIXTURE_DRIVER, cases,
        ],
        input=value, capture_output=True, check=True, timeout=15,
    )
    observed = json.loads(outcome.stdout)
    expected = {name: result for name, _, result in FIXTURE_CASES}
    if json.dumps(observed, sort_keys=True) != json.dumps(expected, sort_keys=True):
        raise ValueError("fixture output does not match the trusted application assertions")
    return {
        "exit": outcome.returncode,
        "source_sha256": sha256(value),
        "observed": observed,
    }


def observe(number, expected_head, image):
    pr = pr_metadata(number)
    base, head = (pr[name]["sha"] for name in ("base", "head"))
    if head != expected_head or not all(OID.fullmatch(oid) for oid in (base, head)):
        raise ValueError("PR moved or has an invalid commit")
    with tempfile.TemporaryDirectory() as directory:
        repo = Path(directory)
        git(repo, "init", "--bare", "--quiet")
        git(repo, "fetch", "--no-tags", f"https://github.com/{REPO}.git", base, head)
        ancestor = git(repo, "merge-base", base, head).decode().strip()
        diff = git(
            repo, "diff", "--no-ext-diff", "--no-textconv", "--no-renames",
            "--raw", "--abbrev=40", "-z", ancestor, head,
        )
        if not diff:
            raise ValueError("empty PR diff")
        entries = iter(diff[:-1].split(b"\0"))
        candidate = {}
        index_env = os.environ | {"GIT_INDEX_FILE": str(repo / "candidate.index")}
        git(repo, "read-tree", head, env=index_env)
        for count, (header, raw_path) in enumerate(zip(entries, entries, strict=True), 1):
            match = re.fullmatch(rb":100644 100644 ([0-9a-f]{40}) ([0-9a-f]{40}) M", header)
            path = raw_path.decode("utf-8")
            basename = path.rsplit("/", 1)[-1]
            if (
                not match or not PATH.fullmatch(path)
                or {"test", "tests"}.intersection(path.split("/"))
                or basename == "conftest.py"
                or basename.startswith("test_") or basename.endswith("_test.py")
                or count > 10
            ):
                raise ValueError("diff is outside the runner's mechanical profile")
            oids = [oid.decode() for oid in match.groups()]
            if any(int(git(repo, "cat-file", "-s", oid)) > 128 * 1024 for oid in oids):
                raise ValueError("blob exceeds profile limit")
            before, after = (git(repo, "cat-file", "blob", oid) for oid in oids)
            normalized = format_blob(image, after)
            if (
                normalized != format_blob(image, before)
                or signature(before) != signature(after)
                or signature(normalized) != signature(after)
            ):
                raise ValueError("PR or candidate changes Python behavior")
            if normalized != after:
                candidate[path] = normalized.decode("utf-8")
                blob = git(repo, "hash-object", "-w", "--stdin", data=normalized).decode().strip()
                git(repo, "update-index", "--cacheinfo", f"100644,{blob},{path}", env=index_env)
        if not candidate:
            raise ValueError("no candidate delta")
        latest = pr_metadata(number)
        if (
            (latest["head"]["sha"], latest["base"]["sha"]) != (head, base)
            or (latest["title"], latest["body"]) != (pr["title"], pr["body"])
        ):
            raise ValueError("PR version changed during verification")
        tree = git(repo, "write-tree", env=index_env).decode().strip()
        app = None
        if candidate == {FIXTURE_PATH: FIXTURE_SOURCE.decode()}:
            subject = git(repo, "show", f"{head}:{FIXTURE_PATH}")
            if signature(subject) != signature(FIXTURE_SOURCE):
                raise ValueError("fixture head falls outside the trusted application-test profile")
            app = {
                "profile": "p05-square-fixture-v1",
                "test_sha256": sha256(FIXTURE_DRIVER.encode()),
                "cases": FIXTURE_CASES,
                "head_tree": git(repo, "rev-parse", f"{head}^{{tree}}").decode().strip(),
                "candidate_tree": tree,
                "head": fixture_tests(image, subject),
                "candidate": fixture_tests(image, candidate[FIXTURE_PATH].encode()),
            }
    payload = json.dumps(candidate, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return {
        "observation_source": "protected_runner_format_candidate",
        "repository": REPO,
        "pull_request": number,
        "base": base,
        "head": head,
        "requirements_digest": sha256(
            json.dumps([pr["title"], pr["body"] or ""], separators=(",", ":")).encode()
        ),
        "candidate_tree": tree,
        "payload_hash": sha256(payload.encode()),
        "image_id": image,
        "checks": ["isolated_ruff_0_9_10", "same_python_ast", "exact_candidate_tree"],
        "control_commit": os.environ["GITHUB_SHA"],
        "run_id": os.environ["GITHUB_RUN_ID"],
        **({"application_tests": app} if app else {}),
    }


if __name__ == "__main__":
    image = os.environ["IMAGE_ID"]
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image):
        raise ValueError("immutable local image ID required")
    number = int(os.environ["PR_NUMBER"])
    if number < 1:
        raise ValueError("positive PR number required")
    record = observe(number, os.environ["EXPECTED_HEAD"], image)
    Path("receipt-output").mkdir(exist_ok=True)
    Path("receipt-output/record.json").write_text(json.dumps(record, indent=2) + "\n")
