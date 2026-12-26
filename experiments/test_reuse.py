"""Run the reuse policy against real Git histories and mocked Actions responses."""
import json
import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from test_pipeline import repository, metadata
import reuse
import scope

git = metadata.git


class ReuseTests(unittest.TestCase):
    def test_scope(self):
        with repository():
            base = git("rev-parse", "HEAD")
            log = Path("dev/log/first")
            log.parent.mkdir(parents=True)
            log.write_text("existing")
            Path("Package.swift").write_text("new source")
            git("add", ".")
            git("commit", "-m", "source")
            previous = git("rev-parse", "HEAD")
            new = log.with_name("second\nfile")
            new.write_text("new")
            git("add", ".")
            git("commit", "-m", "logs")
            head = git("rev-parse", "HEAD")
            event = dict(action="synchronize", before=previous, number=17,
                         pull_request=dict(head=dict(sha=head)))
            Path("event").write_text(json.dumps(event))
            run = dict(workflow_id=5, event="pull_request", head_sha=previous,
                       pull_requests=[dict(number=17, base=dict(sha=base))],
                       status="completed", conclusion="success")
            with patch.dict(os.environ, GITHUB_EVENT_NAME="pull_request", GITHUB_EVENT_PATH="event",
                            GITHUB_RUN_ID="7", GITHUB_REPOSITORY="owner/repo"):
                with patch.dict(os.environ, GITHUB_OUTPUT="outputs"), patch(
                    "sys.argv", ["scope.py", base, ".", "swift/ci", "", "standalone"]
                ), patch.object(reuse, "api", side_effect=[dict(workflow_id=5), dict(workflow_runs=[run])]):
                    scope.main()
                    outputs = Path("outputs").read_text().splitlines()
                    self.assertIn("code=true", outputs)
                    self.assertIn("swift=false", outputs)
                    self.assertIn("container=false", outputs)
                for change in [dict(), dict(conclusion="failure"), dict(workflow_id=6),
                               dict(pull_requests=[]), dict(pull_requests=[dict(number=18, base=dict(sha=base))]),
                               dict(head_sha=head), dict(status="queued"), dict(event="push")]:
                    with self.subTest(change=change), patch.object(reuse, "api", side_effect=[
                        dict(workflow_id=5), dict(workflow_runs=[run | change])
                    ]):
                        self.assertEqual(reuse.reusable(base), not change)
                with patch.object(reuse, "api", side_effect=subprocess.CalledProcessError(1, "gh")):
                    self.assertFalse(reuse.reusable(base))
            self.assertFalse(reuse.log_update(head, event))
            self.assertFalse(reuse.log_update(base, event | dict(action="opened")))
            self.assertFalse(reuse.log_update(base, event | dict(before=base)))
            self.assertFalse(reuse.log_update(base, event | dict(before=head)))
            self.assertFalse(reuse.log_update(base, event | dict(pull_request=dict(head=dict(sha=base)))))
            for target in [log, Path("Package.swift"), Path("outside")]:
                target.write_text("modified")
                git("add", target)
                git("commit", "-m", "edit")
                self.assertFalse(reuse.log_update(base, event))
                changed = event | dict(pull_request=dict(head=dict(sha=git("rev-parse", "HEAD"))))
                self.assertFalse(reuse.log_update(base, changed))
                git("reset", "--hard", head)
            git("mv", log, "dev/log/moved")
            git("commit", "-m", "rename")
            event["pull_request"]["head"]["sha"] = git("rev-parse", "HEAD")
            self.assertFalse(reuse.log_update(base, event))
