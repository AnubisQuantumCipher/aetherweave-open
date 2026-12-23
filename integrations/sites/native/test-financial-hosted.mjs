/* Independent actual Worker test; disposable Miniflare, no live account. */
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
const {Miniflare}=await import(process.env.MINIFLARE_MODULE??'miniflare');
const source=process.env.AETHER_SOURCE??path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
const dir=process.env.WORKER_DIR??path.join(source,'integrations/sites/native/build/worker');
const {epochFor,epochArgs,omitEpoch}=await import(path.join(source,'integrations/sites/native/test-epoch-helper.mjs'));
const files=['index.js','dashboard.mjs','web.mjs','pilot-limits.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>p.endsWith('.wasm')||p.endsWith('.bin')).map(p=>'assets/'+p)];
const fault=process.env.FAULT_MODE??"";
function bytes(p){
 const b=fs.readFileSync(dir+'/'+p);
 if(p==='native-engine.mjs'&&fault){
  const js=b.toString('utf8'),anchor='const outcome=evaluate(authorityModule,[mode,...args]);';
  assert.ok(js.includes(anchor));
  const gate='if(mode==="year")globalThis.__financialAuditArmed=true;';
  const injection=gate+(fault==='wrong-successor'?'if(globalThis.__financialAuditArmed&&mode==="money_post")return JSON.stringify(["999","0"]);':'if(globalThis.__financialAuditArmed&&mode==="money_post")throw new WebAssembly.RuntimeError("synthetic money trap");');
  return js.replace(anchor,injection+anchor);
 }
 return b;
}
const mf=new Miniflare({modules:files.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:bytes(p)})),compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
let rpcId=0;
const sha=s=>crypto.createHash('sha256').update(s,'utf8').digest('hex');
async function call(owner,name,args={}){
 const r=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers:{'Content-Type':'application/json','oai-authenticated-user-id':owner},body:JSON.stringify({jsonrpc:'2.0',id:++rpcId,method:'tools/call',params:{name,arguments:await epochArgs(mf,owner,name,args)}})});
 return {http:r.status,json:await r.json()};
}
function ok(r){assert.equal(r.http,200);assert.equal(r.json.result.isError,false,JSON.stringify(r.json));return r.json.result.structuredContent;}
function denied(r){assert.ok(r.http>=400||r.json.result?.isError===true,JSON.stringify(r));}
async function backup(owner,action,body,token=null) {
 return mf.dispatchFetch('http://localhost/save/'+action,{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':owner,'X-AetherWeave-Epoch':token??await epochFor(mf,owner)},body:JSON.stringify(body)});
}
async function backupOK(r){const p=await r.json();assert.equal(r.status,200,JSON.stringify(p));assert.equal(p.ok,true);return omitEpoch(p.result);}
function tamper(portable,where,edit){
 const envelope=JSON.parse(portable.checkpoint),a=JSON.parse(envelope.active);
 let world=a.world,archive;
 if(where==='paused'){archive=JSON.parse(envelope.paused);world=Object.values(archive.lives)[0].world;}
 const f=world.characters[world.protagonist_id].finances;
 assert.ok(f.money_cents,'M1 canonical cent companion expected');
 edit(f);
 if(archive)envelope.paused=JSON.stringify(archive);else envelope.active=JSON.stringify(a);
 const checkpoint=JSON.stringify(envelope);
 return {...portable,checkpoint,checkpoint_sha256:sha(checkpoint)};
}
const centsOK=f=>{
 assert.equal(Object.keys(f.money_cents).sort().join(','),['liquid_savings','real_estate_value','depreciating_assets','debt_principal','annual_income'].sort().join(','));
 for(const [k,v] of Object.entries(f.money_cents)){assert.ok(Number.isSafeInteger(v)&&v>=0&&v<=1e12);assert.equal(f[k],v/100);}
};
try{
 const db=await mf.getD1Database('DB');
 for(const f of fs.readdirSync(path.join(source,'integrations/sites/native/build/drizzle')).filter(x=>x.endsWith('.sql')).sort())
  for(const q of fs.readFileSync(path.join(source,'integrations/sites/native/build/drizzle',f),'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 const owner='synthetic-financial-host-A';
 const snapshot=o=>db.prepare('SELECT revision,checkpoint,checkpoint_sha256 FROM players WHERE owner=?').bind(o).first();
 if(fault){
  const legacy=JSON.parse(fs.readFileSync(path.join(source,'integrations/sites/native/tests/legacy-v0.7.0-checkpoint.json'),'utf8'));
  await backupOK(await backup(owner,'import',{format:'aetherweave-save',version:1,revision:legacy.revision,checkpoint:legacy.checkpoint,checkpoint_sha256:legacy.checkpoint_sha256}));
  const prior=await snapshot(owner);
  const result=await call(owner,'play_one_year',{revision:legacy.revision,choice_id:'drift'});
  if(result.http===200&&result.json.result?.isError===false)assert.notEqual(result.json.result.structuredContent.status,'completed');
  else denied(result);
  assert.deepEqual(await snapshot(owner),prior);
  const pending=ok(await call(owner,'show_life_card')).pending;
  if(pending){const cancelled=ok(await call(owner,'cancel_pending',{job_id:pending.job_id,base_revision:legacy.revision,confirmed:true}));assert.equal(cancelled.status,'cancelled');}
  assert.deepEqual(await snapshot(owner),prior);
  console.log("PASS boot-valid hosted money authority fault leaves actual annual source snapshot and archive exact:",fault);
 }else{
 const fresh=ok(await call(owner,'start_life',{seed:42}));assert.equal(fresh.revision,1);
 const two=ok(await call(owner,'new_life',{seed:43,revision:1}));assert.equal(two.revision,2);
 const portable=await backupOK(await backup(owner,'export',{revision:2}));
 const original=await snapshot(owner);
 const p=JSON.parse(JSON.parse(portable.checkpoint).active).world;
 for(const c of Object.values(p.characters))centsOK(c.finances);
 for(const where of ['active','paused'])for(const [label,edit] of [
  ['bool',f=>f.money_cents.annual_income=true],
  ['fractional',f=>f.money_cents.annual_income=1.5],
  ['negative',f=>f.money_cents.annual_income=-1],
  ['overcap',f=>f.money_cents.annual_income=1000000000001],
  ['mirror mismatch',f=>f.liquid_savings+=0.01],
  ['missing key',f=>delete f.money_cents.liquid_savings],
  ['extra key',f=>f.money_cents.fake=0],
 ]){
  const bad=await backup('synthetic-restore-'+where+'-'+label,'import',tamper(portable,where,edit));
  assert.equal(bad.status,400,`${where} ${label}`);assert.equal(await snapshot('synthetic-restore-'+where+'-'+label),null);
 }
 assert.deepEqual(await snapshot(owner),original);
 console.log('PASS all 14 recomputed-hash invalid cent imports denied, zero target rows');
 const restore='synthetic-valid-restore';
 const restored=await backupOK(await backup(restore,'import',portable));assert.equal(restored.revision,2);
 assert.equal((await snapshot(restore)).checkpoint,portable.checkpoint);
 const oldEpoch=await epochFor(mf,restore);
 const base=await snapshot(restore);
 const attempts=await Promise.all([call(restore,'play_one_year',{revision:2,choice_id:'drift',epoch:oldEpoch}),call(restore,'play_one_year',{revision:2,choice_id:'family',epoch:oldEpoch})]);
 const successful=attempts.filter(r=>r.http===200&&r.json.result?.isError===false&&r.json.result.structuredContent.status==='completed');
 assert.equal(successful.length,1);
 const committed=await snapshot(restore);assert.equal(committed.revision,3);
 assert.equal(JSON.parse(committed.checkpoint).paused,JSON.parse(base.checkpoint).paused);
 const current=JSON.parse(JSON.parse(committed.checkpoint).active).world;for(const c of Object.values(current.characters))centsOK(c.finances);
 denied(await call(restore,'play_one_year',{revision:2,choice_id:'drift',epoch:oldEpoch}));
 assert.deepEqual(await snapshot(restore),committed);
 console.log('PASS competing financial years one commit; stale revision refused; archived bytes exact');
 await backupOK(await backup(restore,'erase',{revision:3,confirmation:'ERASE MY WORLD'}));
 assert.equal(await snapshot(restore),null);
 await backupOK(await backup(restore,'import',portable));
 const afterRestore=await snapshot(restore);assert.equal(afterRestore.revision,2);
 denied(await call(restore,'play_one_year',{revision:2,choice_id:'drift',epoch:oldEpoch}));
 assert.deepEqual(await snapshot(restore),afterRestore);
 console.log('PASS stale epoch after restore cannot repeat previously offered financial decision');
 for(const v of ['v0.7.0','v0.7.1','v0.10.0']){
  const legacy=JSON.parse(fs.readFileSync(path.join(source,'integrations/sites/native/tests','legacy-'+v+'-checkpoint.json'),'utf8'));
  const who='synthetic-legacy-'+v;
  const result=await backupOK(await backup(who,'import',{format:'aetherweave-save',version:1,revision:legacy.revision,checkpoint:legacy.checkpoint,checkpoint_sha256:legacy.checkpoint_sha256}));
  assert.equal(result.revision,legacy.revision);assert.equal((await snapshot(who)).checkpoint,legacy.checkpoint);
  const year=ok(await call(who,'play_one_year',{revision:legacy.revision,choice_id:'drift'}));
  assert.equal(year.status,'completed');assert.equal(year.revision,legacy.revision+1);
  const after=await snapshot(who);assert.equal(JSON.parse(after.checkpoint).paused,JSON.parse(legacy.checkpoint).paused);
  for(const c of Object.values(JSON.parse(JSON.parse(after.checkpoint).active).world.characters))centsOK(c.finances);
  console.log('PASS historical exact hosted import and active-only M1 migration',v);
 }
 }
}finally{await mf.dispose()}
