"""Download both native image archives before allowing any registry writes."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import zipfile


def download(repo, run, arch, directory):
    name = f"swift-image-{arch}"
    artifact = None
    with tempfile.TemporaryFile() as archive:
        for attempt in range(1, 4):
            try:
                if artifact is None:
                    url = f"repos/{repo}/actions/runs/{run}/artifacts?name={name}"
                    result = json.loads(subprocess.check_output(["gh", "api", url]))
                    matches = [a for a in result["artifacts"] if a["name"] == name and not a["expired"]]
                    if not matches:
                        raise FileNotFoundError(name)
                    artifact, = matches
                archive.seek(0)
                archive.truncate()
                url = f"repos/{repo}/actions/artifacts/{artifact['id']}/zip"
                subprocess.run(["gh", "api", url], stdout=archive, check=True)
                break
            except (FileNotFoundError, subprocess.CalledProcessError) as error:
                if attempt == 3:
                    raise
                print(f"{name} attempt {attempt}: {error}. Retrying.", flush=True)
                time.sleep(2 * attempt)

        archive.seek(0)
        digest = hashlib.sha256()
        for block in iter(lambda: archive.read(1024 * 1024), b""):
            digest.update(block)
        if artifact["digest"] != f"sha256:{digest.hexdigest()}":
            raise ValueError(f"{name} digest mismatch")
        filename = f"swift-{arch}.tar"
        with zipfile.ZipFile(archive) as source:
            if source.namelist() != [filename]:
                raise ValueError(f"Expected only {filename} in {name}")
            with source.open(filename) as data, (directory / filename).open("wb") as target:
                shutil.copyfileobj(data, target)


if __name__ == "__main__":
    destination = Path(os.environ["RUNNER_TEMP"], "images")
    destination.mkdir(exist_ok=True)
    for architecture in ("amd64", "arm64"):
        download(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_RUN_ID"], architecture, destination)
