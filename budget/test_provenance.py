import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from budget import provenance


class ProvenanceTests(unittest.TestCase):
    def test_attribution_distinguishes_failure_histories(self):
        red = {"exit": 1, "persisted_budget": -1}
        green = {"exit": 0, "persisted_budget": 12}
        self.assertEqual(provenance.attribution(red, [red, red]), "pre_existing")
        self.assertEqual(provenance.attribution(green, [red, red]), "attributable_to_head")
        self.assertEqual(provenance.attribution(green, [red, green]), "unstable")
        self.assertEqual(provenance.attribution(None, [red, red]), "unknown")

    def test_boundary_only_accepts_matching_observed_target(self):
        def invoke(path, scratch, control):
            if control.startswith("boundary:"):
                return {"exit": 0, "persisted_budget": int(control.split(":")[1])}
            return {"exit": {"skip": 77, "empty": 4, "timeout": None}[control],
                    "persisted_budget": None}

        with tempfile.TemporaryDirectory() as directory, patch.object(
            provenance, "invocation", side_effect=invoke
        ):
            rows = provenance.t16(Path(directory))
        self.assertTrue(all(row["verified"] for row in rows.values()))
        self.assertEqual([name for name, row in rows.items() if row["accepted"]], ["matching"])
