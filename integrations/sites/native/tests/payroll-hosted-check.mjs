// Exact education-year financial replay through fresh native hosted workers.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {Miniflare} from 'miniflare';
const dir='build/worker', priv=process.env.AETHERWEAVE_TEST_PRIVATE_INDEX;
const migrations=priv?process.env.AETHERWEAVE_TEST_PRIVATE_MIGRATIONS:'source';
assert.ok(migrations);
const names=['index.js','dashboard.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...(!priv?['web.mjs','pilot-limits.mjs']:[]),...fs.readdirSync(dir+'/assets').filter(p=>/\.(wasm|bin)$/.test(p)).map(p=>'assets/'+p)];
const modules=names.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(p==='index.js'&&priv?priv:dir+'/'+p)}));
const mf=new Miniflare({modules,compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
const db=await mf.getD1Database('DB'), owner='synthetic-payroll';
let epoch='initial';
const row=()=>db.prepare('SELECT * FROM players WHERE owner=?').bind(owner).first();
async function rpc(name,args={},site=false){
 const r=await mf.dispatchFetch('http://localhost/'+(site?'play':'mcp'),{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':owner},body:JSON.stringify(site?{name,args}:{jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}})});
 assert.equal(r.status,200);const x=await r.json(); return site?x:x.result;
}
function ok(x,site=false){assert.equal(site?x.ok:!x.isError,true,JSON.stringify(x));return site?x.result:x.structuredContent;}
function bind(revision){return priv?{revision}:{revision,epoch};}
async function step(revision,kind,subject=''){
 const args={kind:'everyday',parameters:{actions:[{kind,subject,minutes:60,amount_cents:0}],budget_cents:0}};
 const prev=await row();const offer=ok(await rpc('preview_life_action',args));
 assert.equal(offer.quoted_cents,0);assert.deepEqual(await row(),prev);
 const write={...args,...bind(revision),offer_digest:offer.offer_digest};
 const result=ok(await rpc('life_action_decide',write)); assert.equal(result.card.revision,revision+1);
 assert.equal(result.card.life_action_receipt.impacts.spent_cents,0);
 const after=await row();assert.equal((await rpc('life_action_decide',write)).isError,true);assert.deepEqual(await row(),after);
 return offer.outcomes[0].impacts;
}
try{
 for(const f of fs.readdirSync(migrations).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migrations+'/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 const started=ok(await rpc('start_life',{seed:1,...(!priv?{epoch:'initial'}:{})}));epoch=started.epoch??started.card?.epoch??epoch;
 for(let r=1;r<10;r++)assert.equal(ok(await rpc('play_one_year',{...bind(r),choice_id:'drift'})).card.revision,r+1);
 assert.equal(ok(await rpc('play_planned_year',{...bind(10),plan_id:'learn:negotiation'})).card.revision,11);
 for(let r=11;r<14;r++)assert.equal(ok(await rpc('play_planned_year',{...bind(r),plan_id:'practice:negotiation'})).card.revision,r+1);
 const job=await step(14,'apply_job','salesperson');assert.equal(job.salary_quote_cents,4340000);
 assert.ok((await step(15,'work')).performance_delta>0);
 const offer=ok(await rpc('year_plan'));assert.ok(offer.choices.some(p=>p.id==='education_study'));
 const before=await row();const args={...bind(16),plan_id:'education_study'};
 const result=ok(await rpc('play_planned_year',args,!priv),!priv),card=result.card;
 assert.equal(card.revision,17);assert.equal(card.year,2014);
 const f=card.year_summary.finances,b=f.budget,p=f.payroll;
 assert.equal(p.budget_event_index,b.event_index);
 assert.equal(p.settlement_wage_cents,4340000);assert.equal(p.wage_reduction_cents,1302000);
 assert.equal(b.gross_cents,3038000);assert.equal(b.tax_cents,607600);
 assert.equal(p.after_tax_cents,2430400);assert.equal(p.separate_tuition_debit_cents,0);
 assert.equal(b.essential_cents,1800000);assert.equal(b.discretionary_cents,441280);
 assert.equal(f.cash_close_cents,189120);assert.equal(f.debt_close_cents,0);
 const after=await row();assert.notDeepEqual(after,before);
 assert.equal((await rpc('play_planned_year',args)).isError,true);assert.deepEqual(await row(),after);
 const reopened=ok(await rpc('show_life_card')).card;
 assert.equal(reopened.revision,17);assert.deepEqual(await row(),after);
 if(reopened.year_summary)assert.deepEqual(reopened.year_summary.finances.payroll,p);
 console.log((priv?'PRIVATE':'SHARED')+' PAYROLL PASS: exact salary, tax, expenses, cash, no tuition; stale retry unchanged');
}finally{await mf.dispose();}
