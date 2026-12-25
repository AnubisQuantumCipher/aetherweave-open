"""Check the published instructions against the local CI wheel before release."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import tomllib

ROOT = Path(__file__).resolve().parents[2]
REPO = "AnubisQuantumCipher/aetherweave-open"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def snippets(version):
    guide = (ROOT / "docs/player-quickstart.md").read_text()
    readme = (ROOT / "README.md").read_text()
    require("unrelated project occupies that name on PyPI" in guide, "Missing PyPI warning")
    require(re.findall(r"^version=(.*)$", guide, re.M) == [version], "Stale version selector")
    require(not re.search(r"aetherweave-[0-9].*\.whl", guide + readme), "Pinned wheel bypass")
    block = guide.split("```sh\n(\nset -eu\n")[1].split("\n)\n```")[0]
    steps = [
        f'base="https://github.com/{REPO}/releases/download/v$version"',
        'wheel="aetherweave-$version-py3-none-any.whl"',
        '"$base/qualification-manifest.json"', '"$base/$wheel"',
        "python3 -I - \"$version\" <<'PY'", 'python3 -I -m venv .venv',
        '.venv/bin/python -I -m pip install "./${wheel}[mcp,web]"',
        ".venv/bin/python -I - \"$version\" <<'PY'", '.venv/bin/aetherweave --help',
    ]
    locations = [block.index(step) for step in steps]
    require(locations == sorted(locations) and block.count("pip install") == 1,
            "Wheel verification must precede installation and metadata readback")
    verify, installed = re.findall(r"<<'PY'\n(.*?)\nPY\n", block, re.S)
    return verify, installed


def execute(code, version, folder, expected):
    result = subprocess.run([sys.executable, "-I", "-", version], cwd=folder, input=code,
                            text=True, capture_output=True, timeout=3600)
    require((result.returncode == 0) == expected, "Unexpected guide result: " + result.stderr[:300])


def exercise(path, version, verify):
    require(path.name == f"aetherweave-{version}-py3-none-any.whl", "Unexpected wheel name")
    require(0 < path.stat().st_size <= 16777216, "Unexpected wheel size")
    data = path.read_bytes()
    entry = {"bytes": len(data), "digest": "sha256:" + sha256(data).hexdigest()}
    manifest = {"repository": REPO, "schema": "aetherweave.release-admission.v1",
                "tag": "v"+version, "version": version, "ci": {"conclusion": "success"},
                "artifacts": {path.name: entry}}
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        wheel = folder / path.name
        wheel.write_bytes(data)
        receipt = folder / "qualification-manifest.json"
        receipt.write_text(json.dumps(manifest))
        execute(verify, version, tmp, True)
        for field, wrong in (("repository", "wrong"), ("tag", "wrong"), ("version", "wrong"),
                             ("schema", "wrong"), ("ci", {"conclusion": "failure"}),
                             ("artifacts", {}), ("bytes", len(data)+1), ("digest", "wrong")):
            bad = deepcopy(manifest)
            target = bad if field in bad else bad["artifacts"][path.name]
            target[field] = wrong
            receipt.write_text(json.dumps(bad))
            execute(verify, version, tmp, False)
        receipt.write_text('{"tag":"wrong",' + json.dumps(manifest)[1:])
        execute(verify, version, tmp, False)
        receipt.write_text(json.dumps(manifest))
        wheel.write_bytes(bytes([data[0] ^ 1])+data[1:])
        execute(verify, version, tmp, False)


if __name__ == "__main__":
    selected = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    check, readback = snippets(selected)
    exercise(Path(sys.argv[1]), selected, check)
    execute(readback, selected, Path.cwd(), True)
    execute(readback, "invalid", Path.cwd(), False)
    print("PASS release guide, local manifest controls and installed version", selected)
