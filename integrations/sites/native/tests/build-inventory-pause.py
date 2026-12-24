"""Build a separate pause-only candidate from the exact source, never live data."""
from pathlib import Path
import shutil
import subprocess
import sys

base = Path(__file__).resolve().parents[1]
root = base.parents[2]
target = Path(sys.argv[1]).resolve()
if target.exists() or root in target.parents or target in root.parents:
    raise ValueError('Use a fresh separate destination outside the source tree')
# Only the public runtime source required for the native build. No saves,
# configuration tokens, .git, user files, or local runtime output.
for name in ('src', 'data', 'kernel', 'integrations/chatgpt', 'integrations/sites/native/source'):
    shutil.copytree(root / name, target / name,
                    ignore=shutil.ignore_patterns('__pycache__', '.pytest_cache', '*.pyc'))
native = target / 'integrations/sites/native'
shutil.copyfile(base / 'build.py', native / 'build.py')
shutil.copyfile(root / 'pyproject.toml', target / 'pyproject.toml')
(native / 'node_modules').symlink_to((base / 'node_modules').resolve(), target_is_directory=True)
path = target / 'src/aetherweave/simulation/everyday_agency.py'
text = path.read_text()
needle = 'def _activity_blocker(world, kind):\n'
assert text.count(needle) == 1 and 'Inventory jobs are paused.' not in text
replacement = needle + '    if kind == contracts.COUNT:\n        return "Inventory jobs are paused. Previously earned cash remains recorded."\n'
path.write_text(text.replace(needle, replacement))
subprocess.run([sys.executable, 'build.py'], cwd=native, check=True)
