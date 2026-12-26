"""Every checkout should inherit Git's initial branch before git init."""
from pathlib import Path
import unittest


class CheckoutTests(unittest.TestCase):
    def test_initial_branch(self):
        for workflow in Path(".github/workflows").glob("*.yml"):
            text = workflow.read_text()
            if "actions/checkout@" in text:
                with self.subTest(workflow=workflow):
                    before = text.split("jobs:", 1)[0]
                    self.assertIn("\nenv:\n  GIT_CONFIG_COUNT: '1'\n"
                                  "  GIT_CONFIG_KEY_0: init.defaultBranch\n"
                                  "  GIT_CONFIG_VALUE_0: main\n", before)
