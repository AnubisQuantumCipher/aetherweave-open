"""Create disposable owner-only housing wrapper from the exact v0.28 artifact."""
from pathlib import Path
from hashlib import sha256
import json
import sys
import tomllib

PIN = 'cef31c0ef26a8197a13dff2339c399e58c8e2cc74623f18404fe743681a60551'
BASE = Path(__file__).resolve().parent


def digest(raw):
    return sha256(raw).hexdigest()


def prepare(baseline, target):
    raw = baseline.read_bytes()
    if digest(raw) != PIN:
        raise ValueError('Expected exact qualified private v0.28 wrapper')
    old = raw.splitlines(keepends=True)
    if not old[0].startswith(b'const privateBuildInfo='):
        raise ValueError('Missing private build identity')
    prefix = b'const agencyStepKinds='
    (i,) = [i for i, line in enumerate(old) if line.startswith(prefix)]
    (new,) = [line for line in (BASE/'source/index.js').read_bytes().splitlines(keepends=True)
              if line.startswith(prefix)]
    old[i] = new
    body = b''.join(old[1:])
    worker = BASE/'build/worker'
    info = {'format': 'aetherweave-build-v1',
            'version': tomllib.loads((BASE.parents[2]/'pyproject.toml').read_text())['project']['version'],
            'wrapper_source_sha256': digest(body),
            'runtime_files': {p.relative_to(worker).as_posix(): digest(p.read_bytes())
                              for p in sorted(worker.rglob('*')) if p.is_file()
                              and p.name not in {'index.js', 'web.mjs', 'pilot-limits.mjs'}}}
    info['build_id'] = digest(json.dumps(info, sort_keys=True, separators=(',', ':')).encode())
    with target.open('xb') as output:
        output.write(b'const privateBuildInfo=' + json.dumps(info, sort_keys=True, separators=(',', ':')).encode() + b';\n' + body)


if __name__ == '__main__':
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
