import {Miniflare} from 'miniflare';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const priv=!!process.env.AETHERWEAVE_TEST_PRIVATE_INDEX,baseline=!!process.env.AETHERWEAVE_BASELINE_WORKER,worker='build/worker',dir=process.env.AETHERWEAVE_BASELINE_WORKER??worker,ep='1234567890abcdef1234567890abcdef';
const migrations=process.env.AETHERWEAVE_TEST_PRIVATE_MIGRATIONS??'source';
const id='a'.repeat(64);
let index=fs.readFileSync(priv?process.env.AETHERWEAVE_TEST_PRIVATE_INDEX:dir+'/index.js','utf8');
const original='async function getJob(db,owner,id){return db.prepare("SELECT job_id,base_revision,action,args_json,status,result_sha256 FROM jobs WHERE owner=? AND job_id=?").bind(owner,id).first();}';
assert.equal(index.split(original).length,2);
// Only schedule interleaving; query result is real and unchanged.
index=index.replace(original,`const testSeen=new Set();
async function getJob(db,owner,id){
 const row=await db.prepare("SELECT job_id,base_revision,action,args_json,status,result_sha256 FROM jobs WHERE owner=? AND job_id=?").bind(owner,id).first();
 if(owner.startsWith("race-")&&id==="REPLACE_ID"&&row?.status==="pending"&&!testSeen.has(owner)){
  testSeen.add(owner);
  const bound=REPLACE_BOUND;
  const first=await callTool(db,owner,"retry_pending",{job_id:id,...bound});
  if(first.status!=="completed"||first.revision!==row.base_revision+1)throw Error("Test first action failed");
  if(owner==="race-later"){const later=await callTool(db,owner,"play_one_year",{choice_id:"drift",revision:first.revision,...bound});if(later.status!=="completed"||later.revision!==first.revision+1)throw Error("Test second action failed");}
 }
 return row;
}`.replace('REPLACE_ID',id).replace('REPLACE_BOUND',priv?'{}':'{epoch:await readEpoch(db,owner)}'));
const names=['index.js','dashboard.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...(!priv?['web.mjs','pilot-limits.mjs']:[]),...fs.readdirSync(dir+'/assets').filter(p=>/\.(wasm|bin)$/.test(p)).map(p=>'assets/'+p)];
const mf=new Miniflare({modules:names.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:p==='index.js'?index:fs.readFileSync(dir+'/'+p)})),compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
const db=await mf.getD1Database('DB');
const row=who=>db.prepare('SELECT * FROM players WHERE owner=?').bind(who).first();
const jobs=async who=>(await db.prepare('SELECT * FROM jobs WHERE owner=? ORDER BY base_revision').bind(who).all()).results;
let seq=0,epochs={};
async function rpc(who,name,args={}){
 const r=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers:{'Content-Type':'application/json','oai-authenticated-user-id':who},body:JSON.stringify({jsonrpc:'2.0',id:++seq,method:'tools/call',params:{name,arguments:args}})});
 assert.equal(r.status,200);return (await r.json()).result;
}
function ok(r){assert.equal(r.isError,false,JSON.stringify(r));return r.structuredContent;}
function bound(who){return priv?{}:{epoch:epochs[who]??'initial'};}
async function start(who){const r=ok(await rpc(who,'start_life',{seed:1,...bound(who)}));epochs[who]=r.epoch??r.card?.epoch??ep;assert.equal(r.revision,1);}
async function pending(who,base,action,args){await db.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES(?,?,?,?,?,'pending')").bind(who,id,base,action,JSON.stringify(Object.fromEntries(Object.entries(args).sort(([a],[b])=>a.localeCompare(b))))).run();}
try{
 for(const n of fs.readdirSync(migrations).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migrations+'/'+n,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 for(const who of ['race-later','race-same']){
  await start(who);await pending(who,1,'play_one_year',{choice_id:'drift',revision:1});
  const response=await rpc(who,'retry_pending',{job_id:id,...bound(who)}),s=await row(who),js=await jobs(who),later=who==='race-later';
  assert.equal(s.revision,later?3:2);assert.equal(js.length,later?3:2);assert.equal(js[1].job_id,id);assert.equal(js[1].status,'completed');
  if(later){assert.notEqual(s.last_job,id);assert.equal(s.checkpoint_sha256,js[2].result_sha256);
   if(baseline){const x=ok(response);assert.equal(x.job_id,id);assert.equal(x.revision,3);assert.equal(x.checkpoint_sha256,s.checkpoint_sha256);console.log('REPRODUCED late receipt wrong revision/hash on actual D1');}
   else{assert.equal(response.isError,true,JSON.stringify(response));console.log('PASS late receipt refused; two exact real commits retained');}
  }else{const x=ok(response);assert.equal(x.revision,2);assert.equal(x.job_id,id);assert.equal(x.checkpoint_sha256,js[1].result_sha256);assert.equal(x.checkpoint_sha256,s.checkpoint_sha256);const stored=JSON.parse(s.card_json); const returned={...x.card}; if(!priv){assert.equal(returned.epoch,epochs[who]);delete returned.epoch;} assert.deepEqual(returned.choices,[]);stored.choices=[];assert.equal(returned.next_year.mode,"contextual");assert.equal(returned.next_year.commit_tool,"play_planned_year");delete returned.next_year;assert.deepEqual(returned,stored);
   if(!baseline)assert.deepEqual([x.before_revision,x.after_revision],[1,2]);console.log('PASS same-job recovery actual D1');}
 }
 if(!baseline){
  const who='race-paid';await start(who);
  for(let r=1;r<10;r++)ok(await rpc(who,'play_one_year',{revision:r,choice_id:'drift',...bound(who)}));
  ok(await rpc(who,'play_planned_year',{revision:10,plan_id:'learn:negotiation',...bound(who)}));
  for(let r=11;r<14;r++)ok(await rpc(who,'play_planned_year',{revision:r,plan_id:'practice:negotiation',...bound(who)}));
  const act=async (action,subject,minutes,r)=>{const a={kind:'everyday',parameters:{budget_cents:0,actions:[{kind:action,subject,minutes,amount_cents:0}]}},q=ok(await rpc(who,'preview_life_action',a));const args={...a,revision:r,offer_digest:q.offer_digest};return {args,q}};
  for(const [action,subject,minutes,r] of [['apply_job','salesperson',60,14],['work','',480,15]]){const {args}=await act(action,subject,minutes,r);ok(await rpc(who,'life_action_decide',{...args,...bound(who)}));}
  const {args,q}=await act('inventory_count_v1','inventory',120,16);assert.equal(q.inventory_count_v1.task_net_cents,2560);
  const before=await row(who);await pending(who,16,'life_action_decide',args);
  const x=ok(await rpc(who,'retry_pending',{job_id:id,...bound(who)})),after=await row(who);
  assert.equal(x.job_id,id);assert.deepEqual([x.before_revision,x.after_revision],[16,17]);assert.equal(x.checkpoint_sha256,after.checkpoint_sha256);
  assert.deepEqual(x.card.life_action_receipt.inventory_count_v1,{...q.inventory_count_v1,settled:true});
  const w0=JSON.parse(JSON.parse(before.checkpoint).active).world,w1=JSON.parse(JSON.parse(after.checkpoint).active).world;
  assert.equal(w1.characters[w1.protagonist_id].finances.money_cents.liquid_savings-w0.characters[w0.protagonist_id].finances.money_cents.liquid_savings,2560);
  const again=await rpc(who,'retry_pending',{job_id:id,...bound(who)});assert.equal(again.isError,true);assert.deepEqual(await row(who),after);
  console.log('PASS paid inventory same-job recovery $25.60 exactly once; no second mutation');
 }
}finally{await mf.dispose();}
