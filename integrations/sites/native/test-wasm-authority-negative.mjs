import {epochFor,epochArgs,omitEpoch} from './test-epoch-helper.mjs';
import {Miniflare} from 'miniflare';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const dir='build/worker';
const files=['index.js','dashboard.mjs','web.mjs','pilot-limits.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>p.endsWith('.wasm')||p.endsWith('.bin')).map(p=>'assets/'+p)];
const authority='assets/authority-m0.wasm';
const baseline=fs.readFileSync(dir+'/'+authority);
const meta='aetherweave.authority.profile';
const raw=fs.readFileSync(process.argv[2]);
function worker(overrides){
 return new Miniflare({modules:files.filter(p=>!(p in overrides&&overrides[p]===null)).map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:p in overrides?overrides[p]:fs.readFileSync(dir+'/'+p)})),compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
}
async function call(mf,name,args){
 args=await epochArgs(mf,'synthetic-wasm-gate',name,args);
 const r=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers:{'Content-Type':'application/json','oai-authenticated-user-id':'synthetic-wasm-gate'},body:JSON.stringify({jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}})});
 return {http:r.status,json:await r.json()};
}
async function init(mf){
 const db=await mf.getD1Database('DB');
 for(const f of ['0000_players.sql','0001_pilot_limits.sql','0002_owner_incarnations.sql'])for(const q of fs.readFileSync('source/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 return db;
}
function ok(r){assert.equal(r.http,200);assert.equal(r.json.result.isError,false,JSON.stringify(r.json));return r.json.result.structuredContent;}
const bridge=fs.readFileSync(dir+'/native-engine.mjs','utf8');
async function refused(label,overrides){
 const mf=worker(overrides);let missingExpected=false;
 try{
  const db=await init(mf);
  const r=await call(mf,'start_life',{seed:42});
  if(r.http===200&&r.json.result?.isError===false)assert.notEqual(r.json.result.structuredContent.status,'completed',label);
  else assert.ok(r.http>=400||r.json.result?.isError===true,label);
  assert.equal((await db.prepare('SELECT COUNT(*) AS n FROM players').first()).n,0,label);
  console.log('PASS no save committed:',label);
 }catch(e){
  if(label!=='missing compiled module'||e?.code!=="ERR_RUNTIME_FAILURE"||!String(e).includes('No such module'))throw e;
  missingExpected=true;
  console.log('PASS missing module prevented runtime startup:',label);
 }finally{
  try {await mf.dispose()}
  catch(e){if(!missingExpected||e?.code!=="ERR_RUNTIME_FAILURE"||!String(e).includes('No such module'))throw e}
 }
}
const mf=worker({});
try {
 const db=await init(mf);const start=ok(await call(mf,'start_life',{seed:42}));assert.equal(start.revision,1);
 const next=ok(await call(mf,'play_one_year',{revision:1,choice_id:'drift'}));assert.equal(next.revision,2);
 assert.equal((await db.prepare('SELECT revision FROM players').first()).revision,2);
 console.log('PASS mandatory real-profile start, year commit');
}finally{await mf.dispose()}
await refused('wrong untagged module',{[authority]:raw});
await refused('wrong profile marker',{[authority]:Buffer.from(baseline).map((b,i)=>i===baseline.indexOf('wasm-m0-v1')?b^1:b)});
await refused('mismatched Python binding',{'native-engine.mjs':bridge.replace('const authorityBinding=','const authorityBinding="wrong";const unusedAuthorityBinding=')});
await refused('injected trap during successor',{'native-engine.mjs':bridge.replace('const outcome=evaluate(authorityModule,[mode,...args]);','if(mode==="start")throw new WebAssembly.RuntimeError("synthetic trap");const outcome=evaluate(authorityModule,[mode,...args]);')});
await refused('missing compiled module',{[authority]:null});

// Explicit test-only forged metadata passes the boot probe, but the actual
// Ada call trap or wrong transition must leave the existing game unchanged.
for(const [label,pathname] of [["actual Wasm instruction trap",process.argv[3]],["wrong scalar successor",process.argv[4]]]){
 const m=worker({[authority]:fs.readFileSync(pathname)});
 try{
  const db=await init(m);
  const start=ok(await call(m,'start_life',{seed:42}));assert.equal(start.revision,1,label);
  const before=await db.prepare('SELECT revision,checkpoint,checkpoint_sha256 FROM players').first();
  const change=await call(m,'play_one_year',{revision:1,choice_id:'drift'});
  if(change.http===200&&change.json.result?.isError===false)assert.notEqual(change.json.result.structuredContent.status,'completed',label);
  else assert.ok(change.http>=400||change.json.result?.isError===true,label);
  assert.deepEqual(await db.prepare('SELECT revision,checkpoint,checkpoint_sha256 FROM players').first(),before,label);
  console.log("PASS exact committed save unchanged:",label);
 }finally{await m.dispose()}
}

await refused('portable Python profile substituted in engine archive',{'assets/data1.bin':fs.readFileSync(process.argv[5])});
