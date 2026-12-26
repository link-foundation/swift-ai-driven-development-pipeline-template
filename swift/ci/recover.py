"""Retry a failed Swift run at most twice when GitHub never assigned a runner."""
import json
import os
import re
import subprocess
from urllib.parse import quote, urlencode

SHORTAGE = "The job was not acquired by Runner of type hosted even after multiple attempts"
VERDICT = "Require every applicable job to pass"
PASSED = ("success", "skipped")


def api(path, *, pages=False):
    flags = ["--paginate", "--slurp"] if pages else []
    return json.loads(subprocess.check_output(["gh", "api", *flags, "repos/{owner}/{repo}/" + path]))


def annotations(job):
    check = re.search(r"/check-runs/([0-9]+)$", job["check_run_url"])
    if not check:
        return set()
    pages = api(f"check-runs/{check[1]}/annotations?per_page=100", pages=True)
    return {item["message"] for page in pages for item in page}


def only_shortage(jobs):
    missing = set()
    reports = []
    for job in jobs:
        result = job["conclusion"]
        if result in PASSED:
            continue
        name = job["name"].split(" / ")[-1]
        if (result in ("cancelled", "failure") and job["runner_name"] in (None, "")
                and not job.get("runner_id") and job["steps"] == []
                and SHORTAGE in annotations(job)):
            missing.add(name.split(" (")[0])
            continue
        if name != "Swift pipeline status" or result != "failure":
            return False
        failed = [(s["name"], s["conclusion"]) for s in job["steps"] if s["conclusion"] not in PASSED]
        if failed != [(VERDICT, "failure")]:
            return False
        reports.append({match[1] for message in annotations(job)
                        if (match := re.fullmatch(
                            r"(detect|quality|workflows|docs|dependencies|tests|container): (failure|cancelled|abandoned)",
                            message))})
    return bool(missing) and all(report and report <= missing for report in reports)


def current_head(run):
    branch = run["head_branch"]
    if run["event"] == "pull_request":
        if len(run["pull_requests"]) != 1:
            return False
        pr = api(f"pulls/{int(run['pull_requests'][0]['number'])}")
        return pr["state"] == "open" and pr["head"]["sha"] == run["head_sha"] and pr["head"]["ref"] == branch
    kind = "tags" if run["name"] == "Swift Tag Qualification" else "heads"
    ref = api(f"git/ref/{kind}/{quote(branch, safe='')}")["object"]
    if ref["type"] == "tag":
        ref = api(f"git/tags/{ref['sha']}")["object"]
    return ref["type"] == "commit" and ref["sha"] == run["head_sha"]


def eligible(run):
    attempt = run["run_attempt"]
    if run["conclusion"] != "failure" or not 1 <= attempt < 3:
        return False
    path = f"actions/runs/{int(run['id'])}"
    pages = api(f"{path}/attempts/{attempt}/jobs?per_page=100", pages=True)
    jobs = [job for page in pages for job in page["jobs"]]
    if len(jobs) != pages[0]["total_count"] or not only_shortage(jobs):
        return False
    query = urlencode(dict(branch=run["head_branch"], event=run["event"], per_page=100))
    recent = api(f"actions/workflows/{run['workflow_id']}/runs?{query}")["workflow_runs"]
    if not recent or recent[0]["id"] != run["id"] or not current_head(run):
        return False
    fresh = api(path)
    return (fresh["status"] == "completed" and fresh["conclusion"] == "failure"
            and fresh["run_attempt"] == attempt and fresh["head_sha"] == run["head_sha"])


if __name__ == "__main__":
    with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as stream:
        candidate = json.load(stream)["workflow_run"]
    if eligible(candidate):
        print(f"Retrying failed jobs of run {candidate['id']} after a hosted runner shortage.")
        subprocess.run(["gh", "api", "--method", "POST",
                        f"repos/{{owner}}/{{repo}}/actions/runs/{int(candidate['id'])}/rerun-failed-jobs"], check=True)
    else:
        print("No eligible hosted runner shortage.")
