"""Preserve the exact v0.30 private routing, with pending catalog parity and rebuilt identity."""
import hashlib
import json
from pathlib import Path
import sys
import tomllib

PIN = '10bc47a997d7f376171a6baf2b6fd35cdb8bf9852584055430a03cc4b9beed1e'
BASE=Path(__file__).resolve().parent

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def prepare(baseline,target):
    raw=baseline.read_bytes()
    if digest(raw)!=PIN:
        raise ValueError('Expected exact v0.30 private wrapper')
    first,body=raw.split(b'\n',1)
    assert first.startswith(b'const privateBuildInfo=')
    public=(BASE/'source/index.js').read_bytes()
    anchor=b'  const projection=await inspectNative(state.checkpoint,null,"",name,-1,a);'
    guard=b'  if(j&&name==="life_action_catalog")return {stage:"pending",revision:state.revision,kinds:[],pending:publicJob(j)};'
    assert body.count(anchor)==1 and public.count(guard)==1 and guard not in body
    body=body.replace(anchor,guard+b'\n'+anchor)
    worker=BASE/'build/worker'
    info={'format':'aetherweave-build-v1','version':tomllib.loads((BASE.parents[2]/'pyproject.toml').read_text())['project']['version'],
          'wrapper_source_sha256':digest(body),'runtime_files':{p.relative_to(worker).as_posix():digest(p.read_bytes()) for p in sorted(worker.rglob('*')) if p.is_file() and p.name not in {'index.js','web.mjs','pilot-limits.mjs'}}}
    info['build_id']=digest(json.dumps(info,sort_keys=True,separators=(',',':')).encode())
    with target.open('xb') as f:
        f.write(b'const privateBuildInfo='+json.dumps(info,sort_keys=True,separators=(',',':')).encode()+b';\n'+body)

if __name__=='__main__':
    prepare(Path(sys.argv[1]),Path(sys.argv[2]))
