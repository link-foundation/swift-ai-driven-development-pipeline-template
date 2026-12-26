"""Prove a successful PR head differs from the validated tree only by new logs."""

import json
import os
import re
import subprocess


def git(*args):
    return subprocess.check_output(["git", *args])


def log_update(base, event):
    if event.get("action") != "synchronize":
        return False
    previous = event["before"]
    head = event["pull_request"]["head"]["sha"]
    if not re.fullmatch("[0-9a-f]{40}", previous):
        return False
    for old, new in ((base, previous), (previous, head), (head, "HEAD")):
        if subprocess.run(["git", "merge-base", "--is-ancestor", old, new]).returncode:
            return False
    # A refreshed preview may contain additional changes. Inspect the tree
    # actually being qualified, including both sides of any rename.
    if git("rev-parse", "HEAD^{tree}") != git("rev-parse", head + "^{tree}"):
        return False
    fields = git("diff", "--no-renames", "--name-status", "-z", previous, "HEAD").split(b"\0")[:-1]
    return bool(fields) and len(fields) % 2 == 0 and all(
        fields[i] == b"A" and fields[i + 1].startswith(b"dev/log/")
        for i in range(0, len(fields), 2)
    )


def api(path):
    return json.loads(subprocess.check_output(["gh", "api", path]))


def reusable(base):
    if os.getenv("GITHUB_EVENT_NAME") != "pull_request":
        return False
    try:
        with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as stream:
            event = json.load(stream)
        if not log_update(base, event):
            return False
        actions = f"repos/{os.environ['GITHUB_REPOSITORY']}/actions"
        current = api(f"{actions}/runs/{os.environ['GITHUB_RUN_ID']}")
        workflow = current["workflow_id"]
        previous = event["before"]
        runs = api(f"{actions}/workflows/{workflow}/runs?event=pull_request&head_sha={previous}&per_page=100")
        for run in runs["workflow_runs"]:
            if (run["workflow_id"] == workflow and run["event"] == "pull_request"
                    and run["head_sha"] == previous
                    and any(pr["number"] == event["number"] and pr["base"]["sha"] == base
                            for pr in run["pull_requests"])):
                return run["status"] == "completed" and run["conclusion"] == "success"
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError):
        print("::notice::Could not prove prior qualification. Using full PR scope.")
    return False
