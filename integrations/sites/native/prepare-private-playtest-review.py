"""Prepare a candidate owner-only wrapper from the verified v0.27 source.

No private wrapper, keys, saves, or Site credentials are distributed here.
The input is an authorized local baseline, never a live remote mutation.
"""
from pathlib import Path
from hashlib import sha256
import json
import sys
import tomllib

PIN = "b847495e56888ddb20011cc019cbab8af5371d8a547252c32d400dd51d538491"
BASE = Path(__file__).resolve().parent


def digest(data):
    return sha256(data).hexdigest()


def prepare(baseline, target):
    raw = baseline.read_bytes()
    if digest(raw) != PIN:
        raise ValueError("Expected exact v0.27 private wrapper.")
    text = raw.decode()

    def replace(old, new):
        nonlocal text
        if text.count(old) != 1:
            raise ValueError("Private wrapper anchor mismatch.")
        text = text.replace(old, new)

    replace('function validateAction(action,a,card){',
            '''class RevisionConflict extends Error {
 constructor(offered,current){super("REVISION_CONFLICT: Offered revision "+offered+", saved revision "+current+". Read fresh options and confirm again; never retry automatically.");this.details={code:"REVISION_CONFLICT",offered_revision:offered,current_revision:current};}
}
function validateAction(action,a,card){
 if(action!=="start_life"&&obj(a)&&int(a.revision,1,999)&&a.revision!==card.revision)throw new RevisionConflict(a.revision,card.revision);''')
    replace(' const u=new URL(request.url);',
            ' const u=new URL(request.url);\n if(u.pathname==="/build-info"&&request.method==="GET")return json(privateBuildInfo);')
    replace('result:{resultType:"complete",content:[{type:"text",text: e instanceof Error ? e.message : "Bridge refused request"}],isError:true}',
            'result:{resultType:"complete",...(e instanceof RevisionConflict?{structuredContent:e.details}:{}),content:[{type:"text",text: e instanceof Error ? e.message : "Bridge refused request"}],isError:true}')
    old = next(line for line in text.splitlines() if '{name:"play_planned_year",description:' in line)
    new = old.replace('Tell a v1 player', 'Summarize card.year_summary by recorded event evidence separately from plan effects. On REVISION_CONFLICT read fresh options and ask again. Tell a v1 player')
    if old == new:
        raise ValueError("Private year tool description anchor mismatch.")
    replace(old, new)
    # Exact generated runtime, with two browser-only modules excluded from
    # the deployed private package. No changes to signature or write gates.
    worker = BASE / 'build/worker'
    info = {'format': 'aetherweave-build-v1',
            'version': tomllib.loads((BASE.parents[2]/'pyproject.toml').read_text())['project']['version'],
            'wrapper_source_sha256': digest(text.encode()),
            'runtime_files': {p.relative_to(worker).as_posix(): digest(p.read_bytes())
                              for p in sorted(worker.rglob('*'))
                              if p.is_file() and p.name not in {'index.js','web.mjs','pilot-limits.mjs'}}}
    info['build_id'] = digest(json.dumps(info,sort_keys=True,separators=(',',':')).encode())
    with target.open('x') as output:
        output.write('const privateBuildInfo='+json.dumps(info,sort_keys=True,separators=(',',':'))+';\n'+text)


if __name__ == '__main__':
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
