"""Build local Sites Worker from pinned Pyodide originals and clean game sources."""
from pathlib import Path
import hashlib, json, re, shutil, sys, urllib.request, zipfile
base=Path(__file__).resolve().parent
repo=base.parents[2]
up=base/'node_modules/pyodide'
src=base/'source'
output=base/'build'
if output.exists():
    raise SystemExit('Remove the previous generated build directory or move it aside first.')
def sha(b): return hashlib.sha256(b).hexdigest()
pins=json.loads((src/'upstream-sha256.json').read_text())
raw={}
for n,d in pins.items():
    f=up/n
    if not f.is_file():
        if not n.endswith('.whl'): raise SystemExit('Run npm ci first: missing '+n)
        with urllib.request.urlopen('https://cdn.jsdelivr.net/pyodide/v0.27.7/full/'+n,timeout=30) as r:
            data=r.read(20_000_001)
        if len(data)>20_000_000 or sha(data)!=d: raise SystemExit('Unverified wheel: '+n)
        f.write_bytes(data)
    data=f.read_bytes()
    if sha(data)!=d: raise SystemExit('Upstream hash mismatch: '+n)
    raw[n]=data
worker=output/'worker'
assets=worker/'assets';assets.mkdir(parents=True)
# Static hosted authority profile must be exact; never derive bytes at runtime.
# Bind the unchanged proved Ada sources to the qualified module metadata.
for f,h in {
 'authority.ads':'31bcff37dc36b37ec6bc6e25a0c1d73a31d6fd4ba7449e0a09d429f037b8690f',
 'authority.adb':'dfe6b8bce6ef61237881f60a1b3c5b91facefec32480ddc34715f017a6b978e8'}.items():
    if sha((repo/'kernel'/'src'/f).read_bytes()) != h:raise SystemExit('Authority source digest mismatch')
# Bind the exact mandatory host glue and Python profile to this worker build.
for f,h in {'src/aetherweave/authority.py': '47bd201152a199fd5f6d365967a0399a3d326ad874799dd699a84236d79869f5', 'integrations/sites/native/source/authority-profile.py.in': '272e30bab1fc1958b15265d9c9317b4fb9fd3aff7683a4e06b102f7626689669', 'src/aetherweave/_authority_profile.py': '771c4f25ea43bebe1cedc5591a29f5a4fb4f5db49be96f094da1358d5a042085', 'integrations/sites/native/source/native-engine.mjs': '288b8ab821305d264abb2eeb9f93fa4bf73cdfc1f916c0e8b8bc348374dfdf5e'}.items():
    if sha((repo/f).read_bytes()) != h:raise SystemExit('Hosted authority profile digest mismatch')
authority_wasm=(src/'authority-m1.wasm').read_bytes()
if sha(authority_wasm) != '094e136fa41328fcafe06d1c1f64a140ca6a5928afba12bc2d8faee53814ce85':raise SystemExit('Authority Wasm digest mismatch')
(assets/'authority-m1.wasm').write_bytes(authority_wasm)
registry=(src/'registry.mjs').read_text()
for f in ('index.js','web.mjs','native-engine.mjs','registry.mjs','pilot-limits.mjs'):shutil.copyfile(src/f,worker/f)
(worker/'dashboard.mjs').write_text('export const dashboard='+json.dumps((repo/'integrations/chatgpt/turn.html').read_text(),ensure_ascii=False)+';\n'+'export const chronicle='+json.dumps((repo/'integrations/chatgpt/chronicle.html').read_text(),ensure_ascii=False)+';\n')
modules={sha(raw['pyodide.asm.wasm']):raw['pyodide.asm.wasm']}
for n in raw:
    if n.endswith('.whl'):
        with zipfile.ZipFile(up/n) as z:
            for name in z.namelist():
                if name.endswith('.so'):
                    b=z.read(name);modules[sha(b)]=b
for h,i in re.findall(r'"([0-9a-f]+)":m(\d+)',registry):
    if len(h)==64 and h in modules:b=modules[h]
    else:b=bytes.fromhex(h)
    (assets/f'w{i}.wasm').write_bytes(b)
for n,i in re.findall(r'"([^"]+)":d(\d+)',registry):
    if n=='engine.zip':
        with zipfile.ZipFile(assets/f'data{i}.bin','w',zipfile.ZIP_DEFLATED) as z:
            for f in json.loads((src/'engine-files.json').read_text()):
                p=(repo/f) if f.startswith(('src/','data/')) else (src/f if f in ('engine_case.py','headless_api.py') else repo/'integrations/chatgpt'/f)
                # The portable source remains python-v1. Only this engine ZIP embeds the mandatory hosted profile.
                data=(src/'authority-profile.py.in').read_bytes() if f=='src/aetherweave/_authority_profile.py' else p.read_bytes()
                info=zipfile.ZipInfo(f,date_time=(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,data)
    else:(assets/f'data{i}.bin').write_bytes(raw[n])
asm=raw['pyodide.asm.js'].decode()
asm=asm.replace('globalThis._createPyodideModule = _createPyodideModule;','export default _createPyodideModule;')
asm=asm.replace('else throw new Error("Cannot determine runtime environment");','else Ft=async()=>{throw new Error("Dynamic script load refused")};')
asm='import {StaticWebAssembly as WebAssembly,assetFetch as fetch} from "./registry.mjs";\nconst process=undefined;\nconst location=new URL("https://runtime.invalid/");\nconst setImmediate=(fn,...args)=>setTimeout(fn,0,...args),clearImmediate=clearTimeout;\n'+asm
(worker/'pyodide.asm.mjs').write_text(asm)
loader=raw['pyodide.mjs'].decode()
needle='else throw new Error("Cannot determine runtime environment");'
assert loader.count(needle)==1
loader=loader.replace(needle,'else I=async()=>{throw new Error("Dynamic script load refused")};')
start=loader.index('function ye(e)');end=loader.index('s(ye,"getInstantiateWasmFunc")',start)
loader=loader[:start]+'function ye(e){return function(imports,receive){const instance=new globalThis.WebAssembly.Instance(main,imports);receive(instance,main);return instance.exports}}'+loader[end:]
loader='import {StaticWebAssembly as WebAssembly,assetFetch as fetch,main} from "./registry.mjs";\nimport _createPyodideModule from "./pyodide.asm.mjs";\nconst process=undefined;\nconst location=new URL("https://runtime.invalid/");\n'+loader
(worker/'pyodide.mjs').write_text(loader)
(output/'drizzle').mkdir()
for path in sorted(src.glob('[0-9][0-9][0-9][0-9]_*.sql')):shutil.copyfile(path,output/'drizzle'/path.name)
# Build identity covers the exact source wrapper and the generated runtime
# files. Do not hash the final wrapper into itself or include any player data.
import tomllib
version=tomllib.loads((repo/'pyproject.toml').read_text())['project']['version']
wrapper=worker/'index.js'
info={'format':'aetherweave-build-v1','version':version,
      'wrapper_source_sha256':sha(wrapper.read_bytes()),
      'runtime_files':{p.relative_to(worker).as_posix():sha(p.read_bytes())
                       for p in sorted(worker.rglob('*')) if p.is_file() and p!=wrapper}}
info['build_id']=sha(json.dumps(info,sort_keys=True,separators=(',',':')).encode())
marker='const publicBuildInfo=null; // Replaced only by the pinned Worker build.'
wrapper_text=wrapper.read_text()
if wrapper_text.count(marker)!=1:raise SystemExit('Expected one build identity marker')
wrapper.write_text(wrapper_text.replace(marker,'const publicBuildInfo='+json.dumps(info,sort_keys=True,separators=(',',':'))+';'))
print('Built standalone native Worker:',worker)
