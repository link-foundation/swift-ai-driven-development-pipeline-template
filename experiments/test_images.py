import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "swift/ci"))
import images


class ImageTests(unittest.TestCase):
    def replay(self, failures, corrupt=False):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr("swift-arm64.tar", b"native")
        digest = hashlib.sha256(data.getvalue()).hexdigest()
        item = dict(name="swift-image-arm64", id=42, expired=False, digest="sha256:" + digest)
        calls = []

        def fetch(command, stdout, check):
            calls.append(command[-1])
            self.assertEqual(command[-1], "repos/a/b/actions/artifacts/42/zip")
            if len(calls) <= failures:
                stdout.write(b"partial" * 100)
                raise subprocess.CalledProcessError(1, command)
            stdout.write(data.getvalue() + (b"x" if corrupt else b""))

        with tempfile.TemporaryDirectory() as folder, patch.object(images.time, "sleep"), patch.object(
            subprocess, "check_output", return_value=json.dumps(dict(artifacts=[item]))
        ) as select, patch.object(subprocess, "run", side_effect=fetch):
            try:
                images.download("a/b", 1, "arm64", Path(folder))
                self.assertEqual(Path(folder, "swift-arm64.tar").read_bytes(), b"native")
            finally:
                select.assert_called_once()
                self.assertEqual(len(calls), min(3, failures + 1))

    def test_transient_missing_id(self):
        self.replay(1)

    def test_permanent_missing_id(self):
        with self.assertRaises(subprocess.CalledProcessError):
            self.replay(3)

    def test_digest_mismatch(self):
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.replay(0, corrupt=True)

    def test_partial_selection_never_downloads_another_architecture(self):
        with patch.object(images.time, "sleep"), patch.object(
            subprocess, "check_output", return_value='{"artifacts":[{"name":"swift-image-amd64"}]}'
        ) as select, patch.object(subprocess, "run") as fetch:
            with self.assertRaises(FileNotFoundError):
                images.download("a/b", 1, "arm64", Path("."))
            self.assertEqual(select.call_count, 3)
            fetch.assert_not_called()
