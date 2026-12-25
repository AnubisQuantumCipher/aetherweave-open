"""Only synthetic source, no game saves or credentials; exact combined two-switch build."""
from pathlib import Path
import shutil,subprocess,sys
root,target=map(lambda s:Path(s).resolve(),sys.argv[1:3])
assert not target.exists() and root not in target.parents and target not in root.parents
for n in ['src','data','kernel','integrations/chatgpt','integrations/sites/native/source']:
 shutil.copytree(root/n,target/n,ignore=shutil.ignore_patterns('__pycache__','.pytest_cache','*.pyc'))
native=target/'integrations/sites/native'
shutil.copyfile(root/'integrations/sites/native/build.py',native/'build.py')
shutil.copyfile(root/'pyproject.toml',target/'pyproject.toml')
(native/'node_modules').symlink_to((root/'integrations/sites/native/node_modules').resolve(),target_is_directory=True)
p=target/'src/aetherweave/simulation/everyday_agency.py';s=p.read_text();k='def _activity_blocker(world, kind):\n';assert s.count(k)==1 and 'Inventory jobs are paused.' not in s
p.write_text(s.replace(k,k+'    if kind == contracts.COUNT:\n        return "Inventory jobs are paused. Previously earned cash remains recorded."\n'))
p=target/'src/aetherweave/simulation/reading_hour.py';s=p.read_text();k='ALLOW_ENTRY = True  # Compatible pause';assert s.count(k)==1
p.write_text(s.replace(k,'ALLOW_ENTRY = False  # Compatible pause'))
subprocess.run([sys.executable,'build.py'],cwd=native,check=True)
