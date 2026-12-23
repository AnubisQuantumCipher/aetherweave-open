import authorityModule from "./assets/authority-m0.wasm";
import {loadPyodide} from './pyodide.mjs';
import {asset} from './registry.mjs';
const LO=-(1n<<63n),HI=(1n<<63n)-1n;
const exportsWanted=["aw_advance_field","aw_collect_field","aw_transfer_check","aw_turn_check"];
const kinds=new Map([["start",0n],["new",1n],["resume",2n],["year",3n],["same",4n],["tick",5n],["hold",6n]]);
const denied=()=>({returncode:1,stdout:"DENY\n",stderr:""});
function parse(s){
 if(typeof s!=="string"||s.length>20||!(/^(?:0|[1-9][0-9]*|-[1-9][0-9]*)$/u.test(s)))throw new Error("noncanonical i64");
 const n=BigInt(s);if(n<LO||n>HI)throw new Error("i64 overflow");return n;
}
function verifyModule(module){
 if(!(module instanceof WebAssembly.Module))throw new Error("static compiled module required");
 if(WebAssembly.Module.imports(module).length!==0)throw new Error("unexpected import");
 const e=WebAssembly.Module.exports(module);
 if(e.some(x=>x.kind!=="function")||e.map(x=>x.name).sort().join(",")!==exportsWanted.join(","))throw new Error("unexpected exports");
}
function evaluate(module,args){
 if(!Array.isArray(args)||args.length<1||args.length>6||typeof args[0]!=="string")return denied();
 const op=args[0];let v;
 try{v=args.slice(1).map(parse)}catch{return denied()}
 if(!((kinds.has(op)&&v.length===3)||(op==="collect"&&v.length===4)||((op==="annual"||op==="nonannual")&&v.length===4)||(op==="transfer"&&v.length===5)))return denied();
 verifyModule(module);
 const e=new WebAssembly.Instance(module,{}).exports; // fresh memory per request
 let result;
 if(op==="annual"||op==="nonannual")result=e.aw_turn_check(op==="annual"?0n:1n,...v);
 else if(op==="transfer")result=e.aw_transfer_check(...v);
 else{
  const rows=op==="collect"?[0n,1n,2n,3n].map(f=>e.aw_collect_field(...v,f)):[0n,1n].map(f=>e.aw_advance_field(kinds.get(op),...v,f));
  if(rows.every(x=>x===-1n))return denied();
  if(rows.some(x=>typeof x!=="bigint"||x<0n))throw new Error("invalid scalar result");
  return {returncode:0,stdout:"M0 "+rows.map(String).join(" ")+"\n",stderr:""};
 }
 if(result===0n)return denied();
 if(result===1n)return {returncode:0,stdout:"ALLOW\n",stderr:""};
 throw new Error("invalid check result");
}

const expectedAuthorityMeta='profile=wasm-m0-v1;abi=scalar-i64-v1;ads=17530010f0ff0effb70668ff1b85d06fbd967bca2d59b42aa476115593ffd59b;adb=3f570735e3217ee377e3a8aa5976e32e959f1179fdab101c35708c682b897598;base=1bb908005f15d465970085e2a8fdb952897a6504b13690f9cc846f6d9ebdb4e9';
const authorityBinding='profile=wasm-m0-v1;abi=scalar-i64-v1;ads=17530010f0ff0effb70668ff1b85d06fbd967bca2d59b42aa476115593ffd59b;adb=3f570735e3217ee377e3a8aa5976e32e959f1179fdab101c35708c682b897598;base=1bb908005f15d465970085e2a8fdb952897a6504b13690f9cc846f6d9ebdb4e9;module-sha256=b53ba6c720115e2bbf6080360b1dcf7a8a10f2f7cd4af52bdbce0a0063d81d80';
function validateAuthorityModule(){
 verifyModule(authorityModule);
 const sections=WebAssembly.Module.customSections(authorityModule,"aetherweave.authority.profile");
 if(sections.length!==1||new TextDecoder("utf-8",{fatal:true}).decode(sections[0])!==expectedAuthorityMeta)throw new Error("Hosted authority profile mismatch");
 const probe=evaluate(authorityModule,["start","0","0","0"]);
 if(probe.returncode!==0||probe.stdout!=="M0 2000 1\n")throw new Error("Hosted authority probe mismatch");
 const blocked=evaluate(authorityModule,["year","2000","1000","0"]);
 if(blocked.returncode!==1||blocked.stdout!=="DENY\n")throw new Error("Hosted authority denial probe mismatch");
}
function invokeHostedAuthority(mode,argsJSON){
 if(typeof mode!=="string"||typeof argsJSON!=="string"||argsJSON.length>128)throw new Error("Invalid authority bridge request");
 const args=JSON.parse(argsJSON);
 if(!Array.isArray(args)||(!kinds.has(mode)&&mode!=="collect"))throw new Error("Unknown hosted authority operation");
 const outcome=evaluate(authorityModule,[mode,...args]);
 if(outcome.returncode!==0||outcome.stderr||!/^M0(?: (?:0|[1-9][0-9]{0,18})){2,4}\n$/u.test(outcome.stdout))throw new Error("M0 denied");
 return JSON.stringify(outcome.stdout.trimEnd().split(" ").slice(1));
}

let boot;
async function init(){
 validateAuthorityModule();
 const py=await loadPyodide({indexURL:'https://runtime.invalid/'});
 await py.loadPackage(['pydantic','pyyaml','sqlite3']);
 py.FS.mkdirTree('/engine');py.unpackArchive(new Uint8Array(asset('engine.zip')),'zip',{extractDir:'/engine'});
 py.globals.set("_m0_callback",invokeHostedAuthority);
 py.globals.set("_m0_binding",authorityBinding);
 try {
  py.runPython("import sys,json; sys.path[:0]=['/engine','/engine/src']; import aetherweave._authority_profile as _m0_profile;\nif _m0_profile.PROFILE != 'wasm-m0-v1': raise RuntimeError('Hosted authority profile mismatch')\n_m0_profile.bind_authority(_m0_callback, _m0_binding)\nimport engine_case");
 } finally {py.globals.delete("_m0_callback");py.globals.delete("_m0_binding");}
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
