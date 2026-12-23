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
 'authority.ads':'17530010f0ff0effb70668ff1b85d06fbd967bca2d59b42aa476115593ffd59b',
 'authority.adb':'3f570735e3217ee377e3a8aa5976e32e959f1179fdab101c35708c682b897598'}.items():
    if sha((repo/'kernel'/'src'/f).read_bytes()) != h:raise SystemExit('Authority source digest mismatch')
# Bind the exact mandatory host glue and Python profile to this worker build.
for f,h in {'src/aetherweave/authority.py': '9c9a77d334c1dbf610d8eac46ffe73048b0499c1ff43a4b51619f924d976e1b2', 'integrations/sites/native/source/authority-profile.py.in': 'f13ea4c6744f501cb5efa07c2b0639eaddb20e7e491681b881ef6bfe0948e100', 'src/aetherweave/_authority_profile.py': '771c4f25ea43bebe1cedc5591a29f5a4fb4f5db49be96f094da1358d5a042085', 'integrations/sites/native/source/native-engine.mjs': '183e18207c1a152c3675ce2c3431761a8129ab71f7d8dcf92c16aad481c13439'}.items():
    if sha((repo/f).read_bytes()) != h:raise SystemExit('Hosted authority profile digest mismatch')
authority_wasm=(src/'authority-m0.wasm').read_bytes()
if sha(authority_wasm) != 'b53ba6c720115e2bbf6080360b1dcf7a8a10f2f7cd4af52bdbce0a0063d81d80':raise SystemExit('Authority Wasm digest mismatch')
(assets/'authority-m0.wasm').write_bytes(authority_wasm)
registry=(src/'registry.mjs').read_text()
for f in ('index.js','web.mjs','native-engine.mjs','registry.mjs','pilot-limits.mjs'):shutil.copyfile(src/f,worker/f)
(worker/'dashboard.mjs').write_text('export const dashboard='+json.dumps((repo/'integrations/chatgpt/turn.html').read_text(),ensure_ascii=False)+';\n')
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
print('Built standalone native Worker:',worker)
