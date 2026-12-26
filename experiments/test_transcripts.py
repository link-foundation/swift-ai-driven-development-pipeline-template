"""Exercise the pinned scanner with synthetic, subsequently removed values."""
from pathlib import Path
import shutil
import subprocess
import unittest

from test_pipeline import repository, metadata

PIPELINE = Path(__file__).resolve().parents[1] / "swift/ci"
SESSION = Path("dev/log/issues/1/pulls/2/sessions/01234567-abcd")


class TranscriptTests(unittest.TestCase):
    def test_history(self):
        with repository():
            base = metadata.git("rev-parse", "HEAD")
            SESSION.mkdir(parents=True)
            config = PIPELINE / "gitleaks.toml"
            command = ["gitleaks"]
            if not shutil.which("gitleaks"):
                image = (PIPELINE / "scan-secrets.sh").read_text().split("image=")[1].splitlines()[0]
                shutil.copy(config, "rules.toml")
                config = Path("rules.toml")
                command = ["docker", "run", "--rm", "-v", f"{Path.cwd()}:/repo:ro", "-w", "/repo",
                           "-e", "GIT_CONFIG_COUNT=1", "-e", "GIT_CONFIG_KEY_0=safe.directory",
                           "-e", "GIT_CONFIG_VALUE_0=/repo", image]

            def scan(expected, rules=True):
                args = ["git", f"--log-opts={base}..HEAD", ".", "--redact", "--no-banner"]
                if rules:
                    args.extend(["--config", str(config)])
                result = subprocess.run(command + args, capture_output=True, text=True)
                self.assertEqual(result.returncode, expected, result.stderr)
                if expected:
                    self.assertIn("leaks found", result.stderr)

            pin = "embeddedSgP_fragment\nactions/checkout@" + base + "\n"
            for name in ("solve.log", "codex-abc123.jsonl"):
                (SESSION / name).write_text(pin)
            metadata.git("add", "-f", SESSION)
            metadata.git("commit", "-m", "Git pins")
            scan(1, rules=False)
            scan(0)
            for path, value in [
                (SESSION / "other.log", pin),
                (Path("solve.log"), pin),
                (SESSION / "solve.log", "sourcegraph token " + base),
                (SESSION / "solve.log", "sgp_" + base),
                (SESSION / "solve.log", "ghp_" + base[:36]),
            ]:
                base = metadata.git("rev-parse", "HEAD")
                path.write_text(value + "\n")
                metadata.git("add", "-f", path)
                metadata.git("commit", "-m", "Synthetic control")
                metadata.git("rm", path)
                metadata.git("commit", "-m", "Remove control")
                scan(1)
