import unittest
from unittest.mock import patch

from budget import discriminate


class DiscriminationTests(unittest.TestCase):
    def test_t43_detects_discarded_write_with_same_test(self):
        def observe(subject, scratch, mode, harness):
            if subject.name == "defective":
                return {"exit": int(mode.endswith("generated")), "persisted_budget": 12}
            return {"exit": 0, "persisted_budget": 20}

        with patch.object(discriminate, "observe", side_effect=observe):
            rows, verified = discriminate.verify("T43", "same test")
        self.assertTrue(verified)
        self.assertEqual(
            rows["correct"]["tree"]["test_update.py"],
            rows["defective"]["tree"]["test_update.py"],
        )

    def test_two_green_results_cannot_satisfy_discrimination(self):
        with patch.object(
            discriminate, "observe", return_value={"exit": 0, "persisted_budget": 20}
        ):
            self.assertFalse(discriminate.verify("T43", "same test")[1])
