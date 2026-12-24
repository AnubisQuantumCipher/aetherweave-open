"""Prepare a disposable private topic and paid work wrapper from exact sealed v0.29 source."""
from pathlib import Path
from hashlib import sha256
import json
import sys
import tomllib

PIN = '600303c80d35d3400d47cbb5afdd37a4693aace5dc15f1564f81030c43d26617'
BASE = Path(__file__).resolve().parent
OLD = b'  const state=await getState(db,owner);return inspectNative(state?.checkpoint??null,a.target_id,a.topic??"");'
NEW = b'''  const state=await getState(db,owner);
  const job=await pending(db,owner);
  if(job)return {stage:"pending",revision:state?.revision??0,choices:[],pending:publicJob(job)};
  return inspectNative(state?.checkpoint??null,a.target_id,a.topic??"");'''


def digest(raw):
    return sha256(raw).hexdigest()


def prepare(baseline, target):
    raw = baseline.read_bytes()
    if digest(raw) != PIN:
        raise ValueError('Expected exact sealed private v0.29 wrapper')
    first, body = raw.split(b'\n', 1)
    if not first.startswith(b'const privateBuildInfo=') or body.count(OLD) != 1:
        raise ValueError('Expected exact private relationship branch')
    body = body.replace(OLD, NEW)
    prefix = b'const agencyStepKinds='
    (old_line,) = [line for line in body.splitlines(keepends=True) if line.startswith(prefix)]
    (new_line,) = [line for line in (BASE/'source/index.js').read_bytes().splitlines(keepends=True)
                   if line.startswith(prefix)]
    if old_line.replace(b'"work",', b'"work","inventory_count_v1",') != new_line:
        raise ValueError('Unexpected private inventory schema change')
    body = body.replace(old_line, new_line)
    worker = BASE / 'build/worker'
    info = {'format': 'aetherweave-build-v1',
            'version': tomllib.loads((BASE.parents[2] / 'pyproject.toml').read_text())['project']['version'],
            'wrapper_source_sha256': digest(body),
            'runtime_files': {p.relative_to(worker).as_posix(): digest(p.read_bytes())
                              for p in sorted(worker.rglob('*')) if p.is_file()
                              and p.name not in {'index.js', 'web.mjs', 'pilot-limits.mjs'}}}
    info['build_id'] = digest(json.dumps(info, sort_keys=True, separators=(',', ':')).encode())
    with target.open('xb') as output:
        output.write(b'const privateBuildInfo=' + json.dumps(info, sort_keys=True, separators=(',', ':')).encode() + b';\n' + body)


if __name__ == '__main__':
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
