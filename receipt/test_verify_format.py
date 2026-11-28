import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from receipt import verify_format as verifier


class ReceiptTests(unittest.TestCase):
    def test_binds_head_base_tree_payload_and_rejects_stale_head(self):
        git = verifier.git
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            git(repo, "init", "--quiet")
            git(repo, "config", "user.name", "fixture")
            git(repo, "config", "user.email", "fixture@example.invalid")

            def commit(source):
                (repo / "subject.py").write_bytes(source)
                git(repo, "add", "subject.py")
                git(repo, "commit", "--quiet", "-m", "fixture")
                return git(repo, "rev-parse", "HEAD").decode().strip()

            expected = b"def square(value):\n    return value * value\n"
            base = commit(expected)
            candidate_tree = git(repo, "rev-parse", "HEAD^{tree}").decode().strip()
            head = commit(b"def square( value ):\n  return value*value\n")
            metadata = {"base": {"sha": base}, "head": {"sha": head}, "title": "Format", "body": ""}

            def local_git(path, *args, **kwargs):
                if args[0] == "fetch":
                    args = (*args[:2], str(repo), *args[3:])
                return git(path, *args, **kwargs)

            def run_ruff(_image, value):
                return subprocess.run(
                    ["ruff", "format", "--isolated", "--stdin-filename", "subject.py", "-"],
                    input=value, check=True, capture_output=True,
                ).stdout

            with (
                patch.object(verifier, "git", side_effect=local_git),
                patch.object(verifier, "pr_metadata", return_value=metadata),
                patch.object(verifier, "format_blob", side_effect=run_ruff),
                patch.dict(os.environ, GITHUB_SHA="control-fixture", GITHUB_RUN_ID="1"),
            ):
                record = verifier.observe(123, head, "image-fixture")
                self.assertEqual(record["head"], head)
                self.assertEqual(record["base"], base)
                self.assertEqual(record["candidate_tree"], candidate_tree)
                self.assertEqual(record["pull_request"], 123)
                self.assertEqual(
                    record["payload_hash"],
                    verifier.sha256(b'{"subject.py":"def square(value):\\n    return value * value\\n"}'),
                )
                with self.assertRaisesRegex(ValueError, "PR moved"):
                    verifier.observe(123, base, "image-fixture")


if __name__ == "__main__":
    unittest.main()
