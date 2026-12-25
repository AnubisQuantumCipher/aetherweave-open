"""Release admission policy; only GitHub's exact latest master CI can qualify.

The workflow publishes a draft only after admission, verifies attached bytes via
GitHub's digest, then re-qualifies immediately before making the draft public.
This is a release workflow control, not a protection against account owners
publishing via other interfaces or changing repository policy.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import tomllib
from typing import Any
import zipfile


class Refusal(RuntimeError):
    """Admission cannot establish qualification; never publish."""


SHA = re.compile(r"[0-9a-f]{40}\Z")
TAG = re.compile(r"v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\Z")
REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}\Z")
CI_PATH = ".github/workflows/ci.yml"
PY_STEPS = {
    "Sync dependencies", "Build and test standalone wheel outside checkout",
    "Fresh unlocked wheel MCP handshake", "Full test suite", "SSOT property invariants", "Headless sim smoke (deterministic)",
    "Strategy harness smoke", "MCP server self-check",
}
REQUIRED = {
    "tests (py3.11)": PY_STEPS,
    "tests (py3.12)": PY_STEPS | {"Upload tested release wheel"},
    "Sites bridge (isolated synthetic world)": {
        "Verify local MCP transport and Sites engine bridge",
    },
    "Native Sites runtime (fresh isolated worlds)": {
        "Run python3 build.py", "Run node test.mjs", "Run node test-ambient.mjs",
        "Run node test-pilot-limits.mjs", "Run node test-onboarding.mjs",
        "Run node test-guided-restart.mjs", "Run node test-recovery.mjs",
        "Run node tests/shared-native.mjs", "Run node tests/shared-ui.mjs",
        "Studio purchase authority and portable restore",
        "Payroll, grounded topics and compatible inventory recovery",
        "Caregiver memory and family callback authority",
        "Respectful connection and annual participation authority",
        "Care travel refusal and independent study authority",
        "Community reading, compatible recovery and exact retry receipts",
        "Lifetime inheritance and annual movement reconciliation",
        "First-use guidance and explicit action recovery",
        "Promise guidance and staged audience boundaries",
        "Childhood outing context and legacy continuity",
        "Known contact lookup and refusal continuity",
        "Career progression and employer refusal continuity",
        "Aspiration attribution and historical continuity",
        "Compound action and independent response continuity",
        "Fresh-session history and archived posting continuity",
        "Shared Site and MCP with disposable SQLite and reference engine",
        "Run node test-epoch.mjs", "Run python3 test-wasm-profile.py",
        "Run node test-financial-hosted.mjs", "Run node test-capacity.mjs",
        "Run node test-shared-ambition-hosted.mjs",
        "Run node test-relationship-journey-hosted.mjs",
        "Run node test-review-remediation.mjs", "Run node test-chronicle.mjs", "Run node test-living-choices.mjs", "Enduring Generations hosted campaign",
        "Run FAULT_MODE=wrong-successor node test-financial-hosted.mjs",
        "Run FAULT_MODE=trap node test-financial-hosted.mjs",
        "Run python3 tests/ui-correction/run.py", "Real Chromium mobile and dashboard readiness",
    },
    "Linux M1 full proof and integration": {
        "Verify pinned native kernel on a runner with normal local IPC",
    },
}


def require(ok: bool, message: str) -> None:
    if not ok:
        raise Refusal(message)


def ident(value: Any) -> int:
    require(type(value) is int and value > 0, "invalid GitHub identity")
    return value


def success(item: dict) -> bool:
    return item.get("status") == "completed" and item.get("conclusion") == "success"


def digest(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def command(*args: str, input: bytes | None = None) -> bytes:
    return subprocess.run(args, input=input, stdout=subprocess.PIPE, check=True).stdout


class GitHub:
    """Use fixed executable plus argv; no dispatch string becomes shell source."""

    def __init__(self, repo: str):
        require(bool(REPO.fullmatch(repo)), "invalid repository")
        self.repo = repo

    def raw(self, path: str, method: str = "GET", payload: dict | None = None) -> bytes:
        args = ["gh", "api", "--method", method, "-H", "X-GitHub-Api-Version: 2022-11-28",
                f"repos/{self.repo}/{path}"]
        if payload is not None:
            args.extend(("--input", "-"))
        return command(*args, input=None if payload is None else json.dumps(payload).encode())

    def get(self, path: str) -> Any:
        return json.loads(self.raw(path))

    def write(self, path: str, method: str, payload: dict) -> Any:
        return json.loads(self.raw(path, method, payload))


def complete_list(response: dict, field: str) -> list:
    items = response[field]
    require(type(items) is list and response["total_count"] == len(items),
            f"incomplete/paginated {field} result")
    return items


def tag_target(api: GitHub, tag: str) -> str | None:
    """Only allow absent tag or one that resolves to the exact admitted commit."""
    refs = api.get(f"git/matching-refs/tags/{tag}")
    require(type(refs) is list, "unexpected tag response")
    matches = [r for r in refs if r["ref"] == f"refs/tags/{tag}"]
    require(len(matches) <= 1, "ambiguous tag")
    if not matches:
        return None
    target = matches[0]["object"]
    for _ in range(8):
        sha = target["sha"]
        require(bool(SHA.fullmatch(sha)), "invalid tag object SHA")
        if target["type"] == "commit":
            return sha
        require(target["type"] == "tag", "tag does not refer to commit")
        target = api.get(f"git/tags/{sha}")["object"]
    raise Refusal("tag chain too deep")


def qualify(api: GitHub, sha: str, tag: str, version: str) -> dict:
    require(bool(SHA.fullmatch(sha)), "invalid commit SHA")
    require(bool(TAG.fullmatch(tag)) and tag == "v" + version, "tag/version mismatch")
    require(_master_is(api, sha), "master has advanced or is not exact release commit")
    require(tag_target(api, tag) in (None, sha), "existing tag points to another commit")
    workflow = api.get("actions/workflows/ci.yml")
    require(workflow["path"] == CI_PATH and workflow["state"] == "active", "CI not active")
    workflow_id = ident(workflow["id"])
    runs = complete_list(api.get(f"actions/workflows/{workflow_id}/runs?"
                                 f"branch=master&event=push&head_sha={sha}&per_page=100"),
                         "workflow_runs")
    require(bool(runs), "no qualifying master push run")
    require(len({ident(run["id"]) for run in runs}) == len(runs), "duplicate CI run")
    # Do not filter by success: a newer failed, queued or rerunning run blocks admission.
    for candidate in runs:
        require(candidate["head_sha"] == sha and candidate["head_branch"] == "master"
                and candidate["event"] == "push" and candidate["workflow_id"] == workflow_id,
                "mismatched run")
    require(len({ident(run["run_number"]) for run in runs}) == len(runs), "ambiguous CI run order")
    run = max(runs, key=lambda item: ident(item["run_number"]))
    run_id = ident(run["id"])
    live = api.get(f"actions/runs/{run_id}")
    attempt = ident(run["run_attempt"])
    for field in ("id", "workflow_id", "head_sha", "head_branch", "event", "run_attempt",
                  "check_suite_id", "status", "conclusion"):
        require(live[field] == run[field], "CI run changed during admission")
    require(success(live), "latest master CI run not successful")
    suite = ident(live["check_suite_id"])
    jobs = complete_list(api.get(f"actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100"),
                         "jobs")
    require(len(jobs) == len(REQUIRED) and {j["name"] for j in jobs} == set(REQUIRED),
            "required job set mismatch (partial reruns must rerun every job)")
    receipts = []
    for job in sorted(jobs, key=lambda j: j["name"]):
        job_id = ident(job["id"])
        require(job["run_id"] == run_id and job["head_sha"] == sha and success(job),
                f"job not successful for admitted commit: {job['name']}")
        check_url = job["check_run_url"]
        match = re.fullmatch(r"https://api\.github\.com/repos/" + re.escape(api.repo)
                             + r"/check-runs/([0-9]+)", check_url, re.IGNORECASE)
        require(match is not None, "untrusted check run path")
        check_id = int(match[1])
        check = api.get(f"check-runs/{check_id}")
        require(check["id"] == check_id and check["head_sha"] == sha
                and check["name"] == job["name"] and success(check)
                and check["check_suite"]["id"] == suite
                and check["app"]["slug"] == "github-actions",
                f"required GitHub check not successful: {job['name']}")
        steps = job["steps"]
        names = [step["name"] for step in steps]
        for name in sorted(REQUIRED[job["name"]]):
            require(names.count(name) == 1 and success(steps[names.index(name)]),
                    f"required step missing/failed: {name}")
        receipts.append({
            "name": job["name"], "job_id": job_id, "check_run_id": check_id,
            "conclusion": "success",
            "required_steps": sorted(REQUIRED[job["name"]]),
        })
    artifacts = complete_list(api.get(f"actions/runs/{run_id}/artifacts?per_page=100"),
                              "artifacts")
    expected = f"qualified-wheel-{run_id}-{attempt}"
    matches = [a for a in artifacts if a["name"] == expected]
    require(len(matches) == 1, "missing current-attempt tested wheel artifact")
    artifact = matches[0]
    require(artifact["expired"] is False and bool(DIGEST.fullmatch(artifact["digest"])),
            "wheel artifact expired or missing authenticated digest")
    require(artifact["workflow_run"]["id"] == run_id and
            artifact["workflow_run"]["head_sha"] == sha, "wheel artifact identity mismatch")
    require(_master_is(api, sha) and tag_target(api, tag) in (None, sha),
            "master or tag changed during qualification")
    return {
        "schema": "aetherweave.release-admission.v1", "repository": api.repo,
        "commit": sha, "tag": tag, "version": version,
        "ci": {"workflow_id": workflow_id, "workflow_path": CI_PATH, "run_id": run_id,
               "run_attempt": attempt, "check_suite_id": suite, "conclusion": "success",
               "jobs": receipts},
        "qualified_wheel_archive": {"artifact_id": ident(artifact["id"]),
                                    "digest": artifact["digest"], "name": expected},
        "proof_scope": "Linux M1 CI proof/integration step succeeded; not whole-system proof.",
    }


def _master_is(api: GitHub, sha: str) -> bool:
    obj = api.get("git/ref/heads/master")["object"]
    return obj["type"] == "commit" and obj["sha"] == sha


def extract_wheel(blob: bytes, receipt: dict, version: str, directory: Path) -> Path:
    require(digest(blob) == receipt["digest"], "CI artifact archive digest mismatch")
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        files = archive.infolist()
        require(len(files) == 1 and not files[0].is_dir(), "unexpected wheel archive layout")
        filename = files[0].filename
        require(re.fullmatch(r"aetherweave-" + re.escape(version) + r"-[A-Za-z0-9_.-]+\.whl",
                             filename) is not None, "wheel filename/version mismatch")
        require(files[0].file_size <= 50 * 1024 * 1024, "wheel exceeds release bound")
        path = directory / filename
        path.write_bytes(archive.read(files[0]))
        return path


def verify_assets(api: GitHub, release_id: int, expected: dict) -> None:
    assets = api.get(f"releases/{release_id}/assets?per_page=100")
    require(type(assets) is list and len(assets) == len(expected), "draft asset set mismatch")
    require({a["name"] for a in assets} == set(expected), "draft asset name mismatch")
    for asset in assets:
        require(asset["state"] == "uploaded" and asset["digest"] == expected[asset["name"]],
                "draft asset digest mismatch")


def release_body(receipt: dict, notes: str) -> str:
    """Render verified hosted CI evidence, not prewritten deployment claims."""
    repo = receipt["repository"]
    sha = receipt["commit"]
    tag = receipt["tag"]
    heading = notes.splitlines()[0] if notes else ""
    require(bool(TAG.fullmatch(tag)) and bool(re.match(r"^# AetherWeave " + re.escape(tag) + r"(?:\s|$)", heading)), "release notes version mismatch")
    run = ident(receipt["ci"]["run_id"])
    require(bool(REPO.fullmatch(repo)) and bool(SHA.fullmatch(sha)), "invalid release notes evidence")
    names = sorted(REQUIRED)
    lines = ["", "## Machine-verified release admission", "",
             f"- Exact source commit: `{sha}`.",
             f"- [Qualified master CI](https://github.com/{repo}/actions/runs/{run}) passed all {len(names)} required jobs:",
             *(f"  - {name}" for name in names),
             "- Source, tested wheel and qualification manifest were verified by the release workflow.",
             "- A published release is not proof of a Site deployment, independent player sign-in, human retention or whole-system formal correctness. Those are separate checks."]
    return notes.rstrip() + "\n" + "\n".join(lines) + "\n"


def release(api: GitHub, sha: str, tag: str, version: str, directory: Path) -> None:
    receipt = qualify(api, sha, tag, version)
    notes_body = release_body(receipt, Path(".github/RELEASE_NOTES.md").read_text(encoding="utf-8"))
    wheel_receipt = receipt["qualified_wheel_archive"]
    wheel = extract_wheel(api.raw(f"actions/artifacts/{wheel_receipt['artifact_id']}/zip"),
                          wheel_receipt, version, directory)
    source = directory / f"aetherweave-{version}-source.zip"
    source.write_bytes(command("git", "archive", "--format=zip", f"--prefix=aetherweave-{version}/", sha))
    paths = [source, wheel]
    receipt["artifacts"] = {p.name: {"digest": digest(p.read_bytes()), "bytes": p.stat().st_size}
                            for p in paths}
    manifest = directory / "qualification-manifest.json"
    manifest.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    paths.append(manifest)
    expected = {p.name: digest(p.read_bytes()) for p in paths}
    baseline = {k: v for k, v in receipt.items() if k != "artifacts"}
    require(qualify(api, sha, tag, version) == baseline, "qualification changed before draft")
    releases = api.get("releases?per_page=100")
    require(type(releases) is list and len(releases) < 100,
            "release inventory incomplete; operator review required")
    require(not any(r["tag_name"] == tag for r in releases),
            "release or draft already exists for tag; operator review required")
    if tag_target(api, tag) is None:
        api.write("git/refs", "POST", {"ref": f"refs/tags/{tag}", "sha": sha})
    require(tag_target(api, tag) == sha, "tag verification failed")
    require(qualify(api, sha, tag, version) == baseline, "qualification changed before creation")
    draft = api.write("releases", "POST", {
        "tag_name": tag, "target_commitish": sha, "name": f"AetherWeave {tag}",
        "body": notes_body,
        "draft": True, "prerelease": True,
    })
    release_id = ident(draft["id"])
    require(draft["draft"] is True and draft["tag_name"] == tag
            and draft["target_commitish"] == sha, "unexpected draft identity")
    command("gh", "release", "upload", tag, *(str(p) for p in paths), "--repo", api.repo)
    verify_assets(api, release_id, expected)
    existing = api.get(f"releases/{release_id}")
    require(existing["draft"] is True and existing["tag_name"] == tag
            and existing["target_commitish"] == sha, "draft changed during qualification")
    require(tag_target(api, tag) == sha and qualify(api, sha, tag, version) == baseline,
            "qualification changed before publication")
    published = api.write(f"releases/{release_id}", "PATCH", {"draft": False, "prerelease": True})
    require(published["id"] == release_id and published["draft"] is False
            and published["prerelease"] is True and published["tag_name"] == tag
            and published["target_commitish"] == sha and tag_target(api, tag) == sha,
            "published release identity mismatch; operator inspection required")
    verify_assets(api, release_id, expected)
    print(f"Published admitted prerelease {tag} at {sha}, CI {receipt['ci']['run_id']}.")


def main() -> None:
    sha = os.environ["GITHUB_SHA"]
    tag = os.environ["RELEASE_TAG"]
    require(os.environ["GITHUB_EVENT_NAME"] == "workflow_dispatch"
            and os.environ["GITHUB_REF"] == "refs/heads/master", "dispatch must target master")
    require(bool(SHA.fullmatch(sha)) and bool(TAG.fullmatch(tag)), "invalid SHA or tag")
    require(command("git", "rev-parse", "HEAD").decode().strip() == sha, "checkout SHA mismatch")
    require(not command("git", "status", "--porcelain", "--untracked-files=all").strip(),
            "checkout not clean")
    version = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    require(tag == "v" + version, "tag/version mismatch")
    with tempfile.TemporaryDirectory(prefix="aetherweave-release-") as directory:
        release(GitHub(os.environ["GITHUB_REPOSITORY"]), sha, tag, version, Path(directory))


if __name__ == "__main__":
    main()
