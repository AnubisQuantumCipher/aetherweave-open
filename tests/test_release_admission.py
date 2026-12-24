"""Offline adversarial evidence for the strict release workflow (no network)."""

from copy import deepcopy
import io
import json
import tomllib
from pathlib import Path
import zipfile

import pytest

from scripts import release_admission as gate


SHA = "1" * 40
OTHER = "2" * 40
VERSION = tomllib.loads((Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
TAG = "v" + VERSION


class Fake:
    repo = "owner/repo"

    def __init__(self):
        self.master = SHA
        self.tag = None
        self.writes = []
        self.calls = []
        self.run = dict(id=10, run_number=1, workflow_id=7, head_sha=SHA,
                        head_branch="master", event="push", run_attempt=1,
                        check_suite_id=25, status="completed", conclusion="success")
        self.runs = [self.run]
        self.live = self.run
        self.jobs = []
        self.checks = {}
        for n, (name, steps) in enumerate(gate.REQUIRED.items(), 100):
            self.jobs.append(dict(id=n, run_id=10, head_sha=SHA, name=name,
                                  status="completed", conclusion="success",
                                  check_run_url=f"https://api.github.com/repos/owner/repo/check-runs/{n}",
                                  steps=[dict(name=s, status="completed", conclusion="success")
                                         for s in sorted(steps)]))
            self.checks[n] = dict(id=n, head_sha=SHA, name=name, status="completed",
                                  conclusion="success", check_suite={"id": 25},
                                  app={"slug": "github-actions"})
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr(f"aetherweave-{VERSION}-py3-none-any.whl", b"wheel fixture")
        self.blob = b.getvalue()
        self.artifacts = [dict(id=30, name="qualified-wheel-10-1", expired=False,
                               digest=gate.digest(self.blob),
                               workflow_run=dict(id=10, head_sha=SHA))]
        self.total_jobs = None
        self.total_runs = None
        self.releases = []
        self.assets = []
        self.draft = None

    def get(self, path):
        self.calls.append(path)
        if path == "git/ref/heads/master":
            return {"object": {"type": "commit", "sha": self.master}}
        if path.startswith("git/matching-refs/tags/"):
            return ([] if self.tag is None else
                    [{"ref": f"refs/tags/{TAG}", "object": {"type": "commit", "sha": self.tag}}])
        if path == "actions/workflows/ci.yml":
            return {"id": 7, "path": gate.CI_PATH, "state": "active"}
        if path.startswith("actions/workflows/7/runs?"):
            return {"total_count": len(self.runs) if self.total_runs is None else self.total_runs,
                    "workflow_runs": deepcopy(self.runs)}
        if path == "actions/runs/10":
            return deepcopy(self.live)
        if path == "actions/runs/11":
            return deepcopy(next(r for r in self.runs if r["id"] == 11))
        if path.startswith("actions/runs/10/attempts/") and path.endswith("/jobs?per_page=100"):
            return {"total_count": len(self.jobs) if self.total_jobs is None else self.total_jobs,
                    "jobs": deepcopy(self.jobs)}
        if path.startswith("check-runs/"):
            return deepcopy(self.checks[int(path.split("/")[1])])
        if path == "actions/runs/10/artifacts?per_page=100":
            return {"total_count": len(self.artifacts), "artifacts": deepcopy(self.artifacts)}
        if path == "releases?per_page=100":
            return deepcopy(self.releases)
        if path == "releases/50/assets?per_page=100":
            return deepcopy(self.assets)
        if path == "releases/50":
            return deepcopy(self.draft)
        raise AssertionError(path)

    def raw(self, path):
        assert path == "actions/artifacts/30/zip"
        return self.blob

    def write(self, path, method, payload):
        self.writes.append((path, method, deepcopy(payload)))
        if path == "git/refs":
            assert payload["sha"] == SHA
            self.tag = payload["sha"]
            return {}
        if path == "releases":
            assert payload["draft"] is True
            self.draft = {"id": 50, **payload}
            return deepcopy(self.draft)
        if path == "releases/50":
            assert self.draft["draft"] is True and payload["draft"] is False
            self.draft.update(payload)
            return deepcopy(self.draft)
        raise AssertionError(path)


def test_receipt_exact():
    fake = Fake()
    result = gate.qualify(fake, SHA, TAG, VERSION)
    assert result["commit"] == SHA
    assert result["tag"] == TAG
    assert result["ci"]["run_attempt"] == 1
    assert len(result["ci"]["jobs"]) == 5
    assert result["qualified_wheel_archive"]["digest"] == gate.digest(fake.blob)
    assert not fake.writes


@pytest.mark.parametrize("mutation", [
    lambda f: setattr(f, "master", OTHER),
    lambda f: setattr(f, "tag", OTHER),
    lambda f: f.runs.clear(),
    lambda f: f.run.update(head_sha=OTHER),
    lambda f: f.run.update(head_branch="other"),
    lambda f: f.run.update(event="pull_request"),
    lambda f: f.run.update(status="queued", conclusion=None),
    lambda f: f.run.update(conclusion="failure"),
    lambda f: f.runs.append(dict(f.run, id=11, run_number=2, conclusion="failure")),
    lambda f: f.runs.append(dict(f.run, id=11, run_number=2, status="in_progress", conclusion=None)),
    lambda f: setattr(f, "live", dict(f.run, run_attempt=2, status="in_progress", conclusion=None)),
    lambda f: setattr(f, "total_runs", 101),
    lambda f: setattr(f, "total_jobs", 101),
    lambda f: f.jobs.pop(),
    lambda f: f.jobs.append(deepcopy(f.jobs[0])),
    lambda f: f.jobs[0].update(conclusion="skipped"),
    lambda f: f.jobs[0].update(head_sha=OTHER),
    lambda f: f.jobs[0].update(run_id=99),
    lambda f: f.jobs[0].update(check_run_url="https://example.org/check-runs/100"),
    lambda f: f.checks[100].update(conclusion="failure"),
    lambda f: f.checks[100].update(head_sha=OTHER),
    lambda f: f.checks[100].update(check_suite={"id": 999}),
    lambda f: f.checks[100].update(app={"slug": "not-github-actions"}),
    lambda f: f.jobs[0]["steps"].pop(),
    lambda f: f.jobs[0]["steps"][0].update(conclusion="skipped"),
    lambda f: f.artifacts.clear(),
    lambda f: f.artifacts[0].update(name="qualified-wheel-10-0"),
    lambda f: f.artifacts[0].update(expired=True),
    lambda f: f.artifacts[0].update(digest="sha256:wrong"),
    lambda f: f.artifacts[0]["workflow_run"].update(head_sha=OTHER),
])
def test_fail_closed(mutation):
    fake = Fake()
    mutation(fake)
    with pytest.raises(gate.Refusal):
        gate.qualify(fake, SHA, TAG, VERSION)
    assert not fake.writes


@pytest.mark.parametrize("tag", ["--help", "v0.16.0; touch /tmp/evil", "v0.16.0\nfoo=bar",
                                  "$(exit 0)", "v0.17.0", "v00.16.0", "v0.16.0-rc1"])
def test_invalid_tag_refused_before_api(tag):
    fake = Fake()
    with pytest.raises(gate.Refusal):
        gate.qualify(fake, SHA, tag, VERSION)
    assert fake.calls == [] and fake.writes == []


def test_full_rerun_requires_new_artifact():
    fake = Fake()
    fake.run["run_attempt"] = 2
    with pytest.raises(gate.Refusal, match="current-attempt"):
        gate.qualify(fake, SHA, TAG, VERSION)
    fake.artifacts[0]["name"] = "qualified-wheel-10-2"
    assert gate.qualify(fake, SHA, TAG, VERSION)["ci"]["run_attempt"] == 2
    assert "actions/runs/10/attempts/2/jobs?per_page=100" in fake.calls


def test_digest_mismatch_rejected(tmp_path):
    fake = Fake()
    receipt = gate.qualify(fake, SHA, TAG, VERSION)["qualified_wheel_archive"]
    with pytest.raises(gate.Refusal, match="digest mismatch"):
        gate.extract_wheel(fake.blob + b"x", receipt, VERSION, tmp_path)


def test_unsafe_archive_path_rejected(tmp_path):
    blob = io.BytesIO()
    with zipfile.ZipFile(blob, "w") as z:
        z.writestr("../aetherweave-0.16.0-py3-none-any.whl", b"x")
    with pytest.raises(gate.Refusal, match="filename"):
        gate.extract_wheel(blob.getvalue(), {"digest": gate.digest(blob.getvalue())}, VERSION, tmp_path)


@pytest.mark.parametrize("failure", [None, "wrong-digest", "stale-before-publish", "existing-draft"])
def test_release_entrypoint(monkeypatch, tmp_path, failure):
    fake = Fake()
    if failure == "existing-draft":
        fake.releases = [{"tag_name": TAG, "draft": True}]

    def command(*args, input=None):
        if args[:2] == ("git", "archive"):
            assert args[-1] == SHA
            return b"exact source fixture"
        assert args[:4] == ("gh", "release", "upload", TAG)
        assert args[-2:] == ("--repo", "owner/repo")
        fake.assets = [{"name": Path(p).name, "state": "uploaded",
                        "digest": gate.digest(Path(p).read_bytes())} for p in args[4:-2]]
        manifest = json.loads((tmp_path / "qualification-manifest.json").read_text())
        assert manifest["commit"] == SHA and manifest["version"] == VERSION
        for filename, info in manifest["artifacts"].items():
            assert gate.digest((tmp_path / filename).read_bytes()) == info["digest"]
        assert len(manifest["ci"]["jobs"]) == 5
        if failure == "wrong-digest":
            fake.assets[0]["digest"] = "sha256:" + "f" * 64
        if failure == "stale-before-publish":
            fake.run.update(status="in_progress", conclusion=None)
        return b""

    monkeypatch.setattr(gate, "command", command)
    if failure is None:
        gate.release(fake, SHA, TAG, VERSION, tmp_path)
        assert fake.draft["draft"] is False
        create = next(data for path, method, data in fake.writes if path == "releases" and method == "POST")
        assert SHA in create["body"] and "Machine-verified release admission" in create["body"]
        assert "passed all 5 required jobs" in create["body"]
        assert "not proof of a Site deployment" in create["body"]
        assert fake.writes[-1][0:2] == ("releases/50", "PATCH")
    else:
        with pytest.raises(gate.Refusal):
            gate.release(fake, SHA, TAG, VERSION, tmp_path)
        assert not any(method == "PATCH" for _, method, _ in fake.writes)


def test_main_rejects_unsafe_dispatch_without_commands(monkeypatch):
    monkeypatch.setenv("GITHUB_SHA", SHA)
    monkeypatch.setenv("RELEASE_TAG", TAG + "\nrogue=true")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/master")
    monkeypatch.setattr(gate, "command", lambda *a, **k: pytest.fail("command called"))
    with pytest.raises(gate.Refusal):
        gate.main()


def test_workflow_does_not_interpolate_dispatch_in_shell():
    import yaml
    workflow = yaml.safe_load(Path(".github/workflows/release.yml").read_text())
    step = workflow["jobs"]["github-release"]["steps"][-1]
    assert step["env"]["RELEASE_TAG"] == "${{ inputs.tag }}"
    assert "${{" not in step["run"]


def test_main_dispatch_matches_checkout_and_version(monkeypatch, tmp_path):
    fake = Fake()
    (tmp_path / "pyproject.toml").write_text(f'[project]\nversion = "{VERSION}"\n')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_SHA", SHA)
    monkeypatch.setenv("RELEASE_TAG", TAG)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/master")
    monkeypatch.setenv("GITHUB_REPOSITORY", fake.repo)
    monkeypatch.setattr(gate, "GitHub", lambda repo: fake if repo == fake.repo else None)

    def command(*args, input=None):
        if args == ("git", "rev-parse", "HEAD"):
            return SHA.encode() + b"\n"
        if args == ("git", "status", "--porcelain", "--untracked-files=all"):
            return b""
        raise AssertionError(args)

    invoked = []
    monkeypatch.setattr(gate, "command", command)
    monkeypatch.setattr(gate, "release", lambda *args: invoked.append(args))
    gate.main()
    assert len(invoked) == 1 and invoked[0][:4] == (fake, SHA, TAG, VERSION)
    monkeypatch.setenv("GITHUB_REF", "refs/heads/review")
    with pytest.raises(gate.Refusal, match="dispatch must target master"):
        gate.main()
    monkeypatch.setenv("GITHUB_REF", "refs/heads/master")
    monkeypatch.setenv("RELEASE_TAG", "v0.99.0")
    with pytest.raises(gate.Refusal, match="tag/version"):
        gate.main()
    assert len(invoked) == 1

def test_wrong_release_notes_version_refuses_before_publication():
    import pytest
    receipt = {"repository":"owner/repo", "commit":"a"*40, "tag":"v0.23.0", "ci":{"run_id":1}}
    with pytest.raises(gate.Refusal, match="release notes version mismatch"):
        gate.release_body(receipt, "# AetherWeave v0.20.0 — stale")
    assert "v0.23.0" in gate.release_body(receipt, "# AetherWeave v0.23.0 — Living Moments")
