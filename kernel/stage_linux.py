"""Construct a separate disposable native integration tree. No install or publishing."""
import hashlib
import platform
import shutil
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
src = here.parent
dest = Path(sys.argv[1]).resolve()
if platform.system() != "Linux" or platform.machine() != "x86_64":
    raise SystemExit("This experimental build is for x86_64 Linux only")
if dest.exists() or src in dest.parents:
    raise SystemExit("Choose a fresh output directory outside the source")
binary = here / "bin/authority_check"
digest = hashlib.sha256(binary.read_bytes()).hexdigest()
exclude = shutil.ignore_patterns(
    "node_modules", "build", "dist", "__pycache__", "*.egg-info", ".git",
    ".openai", ".venv", ".pytest_cache", ".hypothesis", "bin", "obj", "index.js.generated", ".env*", "*.pem", "*.key")


def ignore(directory, names):
    result = exclude(directory, names)
    if Path(directory) == src / "integrations/sites/worker":
        result.add("index.js")
    return result


shutil.copytree(src, dest, ignore=ignore)
package = dest / "src/aetherweave"
shutil.copy2(binary, package / "_authority_m0")
profile = (here / "profile.py.in").read_text().replace("@DIGEST@", digest)
(package / "_authority_profile.py").write_text(profile)
# A native test image must not be packaged accidentally as a portable Worker.
(dest / "integrations/sites/native/build.py").write_text(
    'raise SystemExit("Linux M0 profile cannot be packaged for Pyodide")\n')
print("linux-m0-v1", digest)
