"""Run the exact hosted profile fault controls; never use a deployed worker."""
from pathlib import Path
import hashlib
import re
import subprocess
import tempfile
import zipfile

here = Path(__file__).resolve().parent
fixtures = here.parents[2] / "kernel" / "wasm" / "fixtures"
pins = {
    "authority-scalar.wasm": "663fce543083ede432d25c4c4c4206975a63a9f15396c19b2d01917ff9a66526",
    "mutant-trap.wasm": "d80e5c49291b925b9837689f39d34a4e2193ca2b09e29c0f0b8a1bfdeef7e930",
    "mutant-wrong.wasm": "070e1ec555ef87245716b29162a23af22e63c76be9c3c626310a1cb561f2a0eb",
}
for name, digest in pins.items():
    if hashlib.sha256((fixtures / name).read_bytes()).hexdigest() != digest:
        raise SystemExit("incorrect test fixture: " + name)
matches = re.findall(r'"engine.zip":d(\d+)', (here / "source/registry.mjs").read_text())
if len(matches) != 1:
    raise SystemExit("engine asset ambiguous")
engine = here / "build/worker/assets" / ("data" + matches[0] + ".bin")
with tempfile.TemporaryDirectory(prefix="m0-hosted-faults-") as tmp:
    mutant = Path(tmp) / "python-profile.bin"
    seen = 0
    with zipfile.ZipFile(engine) as z, zipfile.ZipFile(mutant, "w") as out:
        for info in z.infolist():
            data = z.read(info)
            if info.filename == "src/aetherweave/_authority_profile.py":
                old = b'PROFILE = "wasm-m1-v1"'
                if data.count(old) != 1:
                    raise SystemExit("hosted profile not mandatory")
                data = data.replace(old, b'PROFILE = "python-v1"')
                seen += 1
            out.writestr(info, data)
    if seen != 1:
        raise SystemExit("profile absent or duplicate")
    subprocess.run(["node", "test-wasm-authority-negative.mjs",
                    *(str(fixtures / name) for name in pins), str(mutant)],
                   cwd=here, check=True, timeout=180)
