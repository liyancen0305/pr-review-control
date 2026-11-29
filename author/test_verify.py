import unittest

from author import verify


class AuthorBindingTests(unittest.TestCase):
    def test_exact_head_in_dedicated_scope(self):
        pr = {
            "state": "open",
            "head": {"sha": "a" * 40, "repo": {"full_name": verify.REPO},
                     "ref": "p12-author-fixture-head"},
            "base": {"sha": "b" * 40, "repo": {"full_name": verify.REPO},
                     "ref": "p12-author-fixture-base"},
        }
        self.assertEqual(verify.bind_pr(pr, "a" * 40), "b" * 40)
        with self.assertRaises(ValueError):
            verify.bind_pr(pr, "c" * 40)
        pr["head"]["ref"] = "unrelated-branch"
        with self.assertRaises(ValueError):
            verify.bind_pr(pr, "a" * 40)
