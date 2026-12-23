"""Exercise public Worker MCP metadata routes without executing game engine."""
import json
from pathlib import Path
import subprocess
import tempfile

here = Path(__file__).resolve().parent
native = here.parents[1]
repo = native.parents[2]
source = native / "source"
with tempfile.TemporaryDirectory(prefix="mcp-ui-route-") as tmp:
    lab = Path(tmp)
    candidate = lab / "candidate.mjs"
    baseline = lab / "baseline.mjs"
    candidate.write_bytes((source / "index.js").read_bytes())
    baseline.write_bytes(candidate.read_bytes())
    subprocess.run(["patch", "--batch", "--fuzz=0", "-R", str(baseline),
                    str(here / "public-worker-mcp2-ui.patch")], check=True)
    for name in ("web.mjs", "pilot-limits.mjs"):
        (lab / name).write_bytes((source / name).read_bytes())
    html = (repo / "integrations/chatgpt/turn.html").read_text()
    (lab / "dashboard.mjs").write_text("export const dashboard=" + json.dumps(html, ensure_ascii=False) + ";\n" + "export const chronicle=" + json.dumps((repo / "integrations/chatgpt/chronicle.html").read_text(),ensure_ascii=False) + ";\n")
    (lab / "native-engine.mjs").write_text('export function executeNative(){throw Error("game access prohibited in metadata fixture");} export const inspectNative=executeNative,validatePortable=executeNative,archiveBytes=executeNative;\n')
    (lab / "test.mjs").write_bytes((here / "test-public-route.mjs").read_bytes())
    subprocess.run(["node", str(lab / "test.mjs")], check=True, timeout=20)
