"""Regression fixtures from link-foundation/ui job 158182548696."""
import json
import os
from pathlib import Path
import subprocess
import textwrap
import unittest
from unittest.mock import patch

import test_pipeline  # Adds the template's script directory.
import recover

JOB = dict(name="swift / tests (macos-15)", conclusion="cancelled", runner_name="", runner_id=0,
           steps=[], check_run_url="https://api.github.com/repos/example/repo/check-runs/1")
STEP = dict(name="Require every applicable job to pass", conclusion="failure")
GATE = dict(name="swift / Swift pipeline status", conclusion="failure", steps=[STEP],
            runner_name="linux", check_run_url="https://api.github.com/repos/example/repo/check-runs/2")
RUN = dict(id=10, run_attempt=1, workflow_id=11, conclusion="failure", status="completed",
           head_branch="topic", event="pull_request", pull_requests=[dict(number=17)], head_sha="abc")
PR = dict(state="open", head=dict(sha="abc", ref="topic"))


class RecoveryTests(unittest.TestCase):
    def verdict(self, result):
        workflow = Path(".github/workflows/swift-ci.yml").read_text()
        code = textwrap.dedent(workflow.split("python3 - <<'PY'")[1].split("\n          PY")[0])
        jobs = {key: dict(result="success") for key in ("detect", "quality", "dependencies", "tests")}
        jobs["detect"]["outputs"] = dict(swift="true")
        for key in ("container", "docs", "workflows"):
            jobs[key] = dict(result="skipped")
        jobs["tests"]["result"] = result
        return subprocess.run(["python3", "-c", code], text=True, capture_output=True,
                              env=dict(os.environ, NEEDS=json.dumps(jobs), ENABLE_IMAGES="false",
                                       GITHUB_EVENT_NAME="pull_request"))

    def test_gate_and_paginated_retry(self):
        self.assertEqual(self.verdict("success").returncode, 0)
        for result in ("abandoned", "cancelled", "failure"):
            verdict = self.verdict(result)
            self.assertEqual(verdict.returncode, 1)
            self.assertEqual(verdict.stdout.strip(), f"::error::tests: {result}")
            pages = [dict(total_count=2, jobs=[JOB]), dict(total_count=2, jobs=[GATE])]
            messages = [[], [dict(message=recover.SHORTAGE)]]
            gate = [[dict(message=f"tests: {result}")]]
            for recent, pr, latest, expected in [
                ([RUN], PR, RUN, True), ([dict(id=12), RUN], PR, RUN, False),
                ([RUN], PR | dict(state="closed"), RUN, False),
                ([RUN], PR | dict(head=dict(sha="new")), RUN, False),
                ([RUN], PR, RUN | dict(run_attempt=2), False),
                ([RUN], PR, RUN | dict(status="queued"), False),
            ]:
                responses = [pages, messages, gate, dict(workflow_runs=recent), pr, latest]
                with patch.object(recover, "api", side_effect=responses) as api:
                    self.assertEqual(recover.eligible(RUN), expected)
                    self.assertTrue(all(call.kwargs["pages"] for call in api.call_args_list[:3]))

    def test_rejections(self):
        self.assertFalse(recover.eligible(RUN | dict(run_attempt=3)))
        self.assertFalse(recover.eligible(RUN | dict(conclusion="cancelled")))
        with patch.object(recover, "annotations", return_value={recover.SHORTAGE, "tests: abandoned"}):
            for changes in [dict(runner_id=1), dict(runner_name="linux"), dict(steps=[STEP]),
                            dict(steps=None), dict(conclusion="timed_out")]:
                self.assertFalse(recover.only_shortage([JOB | changes]))
            self.assertFalse(recover.only_shortage([JOB, GATE | dict(steps=[STEP, STEP])]))
            self.assertFalse(recover.only_shortage([JOB, GATE | dict(name="other")]))
            self.assertFalse(recover.only_shortage([GATE]))
        with patch.object(recover, "annotations", return_value={recover.SHORTAGE + " extra"}):
            self.assertFalse(recover.only_shortage([JOB]))
