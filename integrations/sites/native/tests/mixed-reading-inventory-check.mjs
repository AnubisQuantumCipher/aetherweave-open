// Fresh synthetic D1 instances. Preserve paid snapshot across runtime change.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {Miniflare} from 'miniflare';
const priv=!!process.env.AETHERWEAVE_TEST_PRIVATE_INDEX;
const enabled='build/worker',paused=process.env.AETHERWEAVE_PAUSE_WORKER;
const migrations=priv?process.env.AETHERWEAVE_TEST_PRIVATE_MIGRATIONS:'source';
assert.ok(paused&&migrations);
const owner='synthetic-inventory';
const inv={kind:'everyday',parameters:{budget_cents:0,actions:[{kind:'inventory_count_v1',subject:'inventory',minutes:120,amount_cents:0}]}};
const course={kind:'everyday',parameters:{budget_cents:2500,actions:[{kind:'course',subject:'kitchen',minutes:60,amount_cents:0}]}};
async function open(dir,wrapper){
 const names=['index.js','dashboard.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...(!priv?['web.mjs','pilot-limits.mjs']:[]),...fs.readdirSync(dir+'/assets').filter(p=>/\.(wasm|bin)$/.test(p)).map(p=>'assets/'+p)];
 const modules=names.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(p==='index.js'&&priv?wrapper:dir+'/'+p)}));
 const mf=new Miniflare({modules,compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
 const db=await mf.getD1Database('DB');
 for(const f of fs.readdirSync(migrations).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migrations+'/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 return {mf,db};
}
let epoch='initial';
const row=async o=>o.db.prepare('SELECT * FROM players WHERE owner=?').bind(owner).first();
async function rpc(o,name,args={},site=false){
 const r=await o.mf.dispatchFetch('http://localhost/'+(site?'play':'mcp'),{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':owner},body:JSON.stringify(site?{name,args}:{jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}})});
 assert.equal(r.status,200);const x=await r.json();return site?x:x.result;
}
function ok(x,site=false){assert.equal(site?x.ok:!x.isError,true,JSON.stringify(x));return site?x.result:x.structuredContent;}
function bound(revision){return priv?{revision}:{revision,epoch};}
function failed(x){return x.isError||x.structuredContent?.status==='refused'||x.structuredContent?.error;}
async function seed(o,snapshot){
 const fields=['owner','revision','card_json','checkpoint','checkpoint_sha256','last_job','created_at'];
 await o.db.prepare('INSERT INTO players('+fields.join(',')+') VALUES('+fields.map(()=>'?').join(',')+')').bind(...fields.map(k=>snapshot[k])).run();
 if(!priv)await o.db.prepare('INSERT INTO owner_incarnations(owner,epoch) VALUES(?,?)').bind(owner,epoch).run();
 assert.deepEqual(await row(o),snapshot);
}
async function confirm(o,args,revision,expectedCost){
 const before=await row(o),q=ok(await rpc(o,'preview_life_action',args));
 assert.equal(q.quoted_cents,expectedCost);assert.deepEqual(await row(o),before);
 const write={...args,...bound(revision),offer_digest:q.offer_digest};
 const result=ok(await rpc(o,'life_action_decide',write));assert.equal(result.card.revision,revision+1);
 return {q,result,write};
}
const primary=await open(enabled,process.env.AETHERWEAVE_TEST_PRIVATE_INDEX);
let pausePaid,pausePending;
try{
 const started=ok(await rpc(primary,'start_life',{seed:1,...(!priv?{epoch:'initial'}:{})}));epoch=started.epoch??started.card?.epoch??epoch;
 for(let r=1;r<10;r++)assert.equal(ok(await rpc(primary,'play_one_year',{...bound(r),choice_id:'drift'})).card.revision,r+1);
 assert.equal(ok(await rpc(primary,'play_planned_year',{...bound(10),plan_id:'learn:negotiation'})).card.revision,11);
 for(let r=11;r<14;r++)assert.equal(ok(await rpc(primary,'play_planned_year',{...bound(r),plan_id:'practice:negotiation'})).card.revision,r+1);
 const job={kind:'everyday',parameters:{budget_cents:0,actions:[{kind:'apply_job',subject:'salesperson',minutes:60,amount_cents:0}]}};
 const work={kind:'everyday',parameters:{budget_cents:0,actions:[{kind:'work',subject:'',minutes:480,amount_cents:0}]}};
 await confirm(primary,job,14,0);
 const w=await confirm(primary,work,15,0);assert.match(w.q.pay_timing,/No cash/);
 const unpaid=await row(primary);
 assert.ok(failed(await rpc(primary,'preview_life_action',course)));
 const q=ok(await rpc(primary,'preview_life_action',inv));
 assert.equal(q.inventory_count_v1.cash_before_cents,0);assert.equal(q.inventory_count_v1.task_net_cents,2560);
 assert.deepEqual(await row(primary),unpaid);
 const write={...inv,...bound(16),offer_digest:q.offer_digest};
 const results=await Promise.all([rpc(primary,'life_action_decide',write,!priv),rpc(primary,'life_action_decide',write)]);
 const receipts=[priv?results[0].structuredContent:results[0].result,results[1].structuredContent].map(x=>x?.card?.life_action_receipt?.inventory_count_v1).filter(Boolean);
 assert.ok(receipts.length>=1);for(const item of receipts)assert.deepEqual(item,{...q.inventory_count_v1,settled:true});
 const paidOnly=await row(primary);assert.equal(paidOnly.revision,17);
 assert.ok(failed(await rpc(primary,'life_action_decide',write)));assert.deepEqual(await row(primary),paidOnly);
 const reading={kind:'everyday',parameters:{budget_cents:0,actions:[{kind:'reading_hour_v1',subject:'reading',minutes:60,amount_cents:0}]}};
 const confirmed=await confirm(primary,reading,17,0);assert.equal(confirmed.result.card.life_action_receipt.reading_hour_v1.settled,true);
 const paid=await row(primary);assert.equal(paid.revision,18);
 // Restore the actual completed checkpoint in a new pause build; do not replay income.
 pausePaid=await open(paused,process.env.AETHERWEAVE_PAUSE_PRIVATE_INDEX);
 await seed(pausePaid,paid);
 const reopened=ok(await rpc(pausePaid,'show_life_card')).card;
 assert.equal(reopened.revision,18);
 assert.equal(ok(await rpc(pausePaid,'life_action_catalog')).kinds[0].availability.contracts.room_v1.cash_cents,2560);
 assert.ok(failed(await rpc(pausePaid,'preview_life_action',inv)));
 assert.ok(failed(await rpc(pausePaid,'preview_life_action',reading)));
 assert.deepEqual(await row(pausePaid),paid);
 // Unpaid baseline with prior offer and a synthetic interrupted reservation generated from the valid primary offer.
 pausePending=await open(paused,process.env.AETHERWEAVE_PAUSE_PRIVATE_INDEX);
 await seed(pausePending,unpaid);
 assert.ok(failed(await rpc(pausePending,'preview_life_action',inv)));
 assert.ok(failed(await rpc(pausePending,'life_action_decide',write)));
 assert.deepEqual(await row(pausePending),unpaid);
 const jobargs={...write};delete jobargs.epoch;
 const canon=JSON.stringify(Object.fromEntries(Object.entries(jobargs).sort(([a],[b])=>a.localeCompare(b))));
 await pausePending.db.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES(?,?,?,?,?,'pending')").bind(owner,'a'.repeat(64),16,'life_action_decide',canon).run();
 const resumed=await rpc(pausePending,'retry_pending',{job_id:'a'.repeat(64),...(!priv?{epoch}:{})});
 assert.ok(failed(resumed)||resumed.structuredContent?.status==='pending',JSON.stringify(resumed));
 assert.deepEqual(await row(pausePending),unpaid);
 const outstanding=await pausePending.db.prepare("SELECT status FROM jobs WHERE owner=? AND status='pending'").bind(owner).first();
 if(outstanding){
  const cancel=ok(await rpc(pausePending,'cancel_pending',{job_id:'a'.repeat(64),base_revision:16,confirmed:true,...(!priv?{epoch}:{})}));
  assert.equal(cancel.status,'cancelled');assert.deepEqual(await row(pausePending),unpaid);
 }
 // Existing paid player buys course and completes study year identically on enabled and recovery builds.
 for(const o of [primary,pausePaid]){
  await confirm(o,course,18,2500);
  const f=ok(await rpc(o,'play_planned_year',{...bound(19),plan_id:'education_study'})).card.year_summary.finances;
  assert.equal(f.cash_open_cents,60);assert.equal(f.cash_close_cents,189180);
  assert.equal(f.prior_vocational_fees.paid_cents,2500);
  assert.equal(f.budget.gross_cents,3038000);assert.equal(f.budget.tax_cents,607600);
  assert.equal(f.inventory_count_v1.combined_net_earnings_cents,2432960);
 }
 const a=await row(primary),b=await row(pausePaid);
 assert.equal(a.revision,20);assert.equal(b.revision,20);
 assert.equal(a.checkpoint,b.checkpoint);assert.equal(a.checkpoint_sha256,b.checkpoint_sha256);
 console.log((priv?'PRIVATE':'SHARED')+' MIXED READING AND INVENTORY RECOVERY PASS: exact $25.60 once, course funded, stale and interrupted offer refused, paid save reopened, next year byte-exact');
}finally{
 await Promise.all([primary,pausePaid,pausePending].filter(Boolean).map(o=>o.mf.dispose()));
}
