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
    "authority-scalar.wasm": "1bb908005f15d465970085e2a8fdb952897a6504b13690f9cc846f6d9ebdb4e9",
    "mutant-trap.wasm": "31ba3cbf5eeaa42733e23bc2a080da6627e3b92167a404aa98c9db59a28b55f0",
    "mutant-wrong.wasm": "1857f5c70a454f208dd41533318fab29dfb04efd5a9708c2c4880ab0ce339270",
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
                old = b'PROFILE = "wasm-m0-v1"'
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
