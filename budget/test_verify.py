import json
import unittest
from unittest.mock import patch

from budget import verify


class BundleTests(unittest.TestCase):
    def test_variant_a_excludes_candidate_and_oversized_input(self):
        with self.assertRaises(ValueError):
            verify.load_bundle("T07-A", json.dumps({"test": "test", "candidate": "candidate"}))
        with self.assertRaises(ValueError):
            verify.load_bundle("T07-B", json.dumps({"test": "x" * 12001, "candidate": "candidate"}))

    def test_independent_persistence_and_unchanged_generated_test(self):
        def observe(subject, scratch, mode):
            if mode == "baseline":
                return {"exit": 0, "persisted_budget": 12}
            if subject.name == "head":
                return {"exit": 1, "persisted_budget": -1}
            return {"exit": 0, "persisted_budget": 12}

        with patch.object(verify, "observe", side_effect=observe):
            rows, passed = verify.verify("T07-B", "the same test", "candidate")
        self.assertTrue(passed)
        self.assertEqual(
            rows["head"]["tree"]["test_update.py"], rows["candidate"]["tree"]["test_update.py"]
        )
        with patch.object(
            verify, "observe", return_value={"exit": 0, "persisted_budget": 12}
        ):
            self.assertFalse(verify.verify("T07-B", "the same test", "candidate")[1])
