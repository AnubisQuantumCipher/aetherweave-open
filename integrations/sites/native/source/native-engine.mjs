import {loadPyodide} from './pyodide.mjs';
import {asset} from './registry.mjs';
let boot;
async function init(){
 const py=await loadPyodide({indexURL:'https://runtime.invalid/'});
 await py.loadPackage(['pydantic','pyyaml','sqlite3']);
 py.FS.mkdirTree('/engine');py.unpackArchive(new Uint8Array(asset('engine.zip')),'zip',{extractDir:'/engine'});
 py.runPython("import sys,json; sys.path[:0]=['/engine','/engine/src']; import engine_case");
 return py;
}
export async function executeNative(job){
 const encoded=JSON.stringify(job);
 if(new TextEncoder().encode(encoded).length>1500000)throw new Error('Native engine input exceeds the boundary');
 boot??=init();const py=await boot;
 // No awaits while the per-request binding exists. Python's context variable is reset in a finally block.
 py.globals.set('_aether_job_json',encoded);
 try{
  const out=py.runPython("json.dumps(engine_case.apply(json.loads(_aether_job_json),report_refusal=True),ensure_ascii=False,separators=(',',':'))");
  if(new TextEncoder().encode(out).length>1500000)throw new Error('Native engine output exceeds the boundary');
  const p=JSON.parse(out);
  if(p.refused===true)return {job_id:job.job_id,base_revision:job.base_revision,refused:true};
  return {job_id:job.job_id,base_revision:job.base_revision,card:p.card,checkpoint:p.checkpoint};
 }finally{py.globals.delete('_aether_job_json');}
}

export async function inspectNative(checkpoint,target=null,topic="",operation="contacts",after=-1,args=null) {
 const encoded=JSON.stringify([checkpoint,target,topic,operation,after,args]);
 if(new TextEncoder().encode(encoded).length>1500000)throw new Error("Native read input exceeds the boundary");
 boot??=init();const py=await boot;
 py.globals.set("_aether_social_json",encoded);
 try {
  const out=py.runPython("json.dumps(engine_case.inspect(*json.loads(_aether_social_json)),ensure_ascii=False,separators=(',',':'))");
  if(new TextEncoder().encode(out).length>200000)throw new Error("Native read output limit");
  const value=JSON.parse(out);if(value.error)throw new Error(value.error);return value;
 } finally {py.globals.delete("_aether_social_json");}
}

// The same authoritative engine derives the restored card, never a client.
export async function validatePortable(checkpoint,revision){
 const encoded=JSON.stringify([checkpoint,revision]);
 if(new TextEncoder().encode(encoded).length>1500000)throw new Error("Portable save input exceeds the boundary");
 boot??=init();const py=await boot;
 py.globals.set("_aether_portable_json",encoded);
 try{
  const out=py.runPython("json.dumps(engine_case.validate_portable(*json.loads(_aether_portable_json)),ensure_ascii=False,separators=(',',':'))");
  if(new TextEncoder().encode(out).length>200000)throw new Error("Portable card output limit");
  return JSON.parse(out);
 }finally{py.globals.delete("_aether_portable_json");}
}
