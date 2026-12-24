import {Miniflare} from 'miniflare';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {epochArgs,omitEpoch} from './test-epoch-helper.mjs';
const dir='build/worker';
const names=['index.js','dashboard.mjs','web.mjs','pilot-limits.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>p.endsWith('.wasm')||p.endsWith('.bin')).map(p=>'assets/'+p)];
const modules=names.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(dir+'/'+p)}));
const priv=!!process.env.AETHERWEAVE_TEST_PRIVATE_INDEX;if(priv)modules.find(m=>m.path==='index.js').contents=fs.readFileSync(process.env.AETHERWEAVE_TEST_PRIVATE_INDEX);
const mf=new Miniflare({modules,compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
const owner='synthetic-life-action-player';let seq=0;
async function call(name,args={}){const a=priv?args:await epochArgs(mf,owner,name,args);const r=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers:{'Content-Type':'application/json','oai-authenticated-user-id':owner},body:JSON.stringify({jsonrpc:'2.0',id:++seq,method:'tools/call',params:{name,arguments:a}})});return (await r.json()).result;}
function ok(r){assert.equal(r.isError,false,JSON.stringify(r));return r.structuredContent;}
async function web(name,args){const r=await mf.dispatchFetch('http://localhost/play',{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':owner},body:JSON.stringify({name,args:await epochArgs(mf,owner,name,args)})});const j=await r.json();assert.equal(j.ok,true,JSON.stringify(j));return j.result;}
const refused=r=>r.isError||r.structuredContent?.error||r.structuredContent?.status==='refused';
const valueWorld=row=>JSON.parse(JSON.parse(row.checkpoint).active).world;
try {
 const db=await mf.getD1Database('DB'), migrations=process.env.AETHERWEAVE_TEST_PRIVATE_MIGRATIONS??'source';
 for(const f of fs.readdirSync(migrations).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migrations+'/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 if(priv){
  const request={payload:JSON.stringify({method:"latest_checkpoint"}),signature:"AA=="};
  const invalid=await mf.dispatchFetch("http://localhost/runner",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(request)});
  assert.equal(invalid.status,403);
  const unsigned=await mf.dispatchFetch("http://localhost/mcp",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({jsonrpc:"2.0",id:0,method:"tools/call",params:{name:"show_life_card",arguments:{}}})});
  assert.equal(unsigned.status,401);
  assert(refused(await call("runner_commit",request)));
  console.log("PASS private invalid signature, missing owner and unsigned external commit refused");
 }
 const state=()=>db.prepare('SELECT * FROM players WHERE owner=?').bind(owner).first();
 let card=ok(await call('start_life',{seed:1})).card;
 let initial=await state();
 const catalog=ok(await call('life_action_catalog'));assert.deepEqual(catalog.kinds.map(k=>k.kind),['everyday','journey','proposal']);
 assert.deepEqual(initial,await state());
 const parameters={actions:[{kind:'exercise',subject:'',minutes:45,amount_cents:0},{kind:'rest',subject:'',minutes:60,amount_cents:0}],budget_cents:0};
 const a={kind:'everyday',parameters},q=ok(await call('preview_life_action',a));
 assert.equal(q.minutes,105);assert.equal(q.quoted_cents,0);
 if(!priv)assert.deepEqual(omitEpoch(await web('preview_life_action',a)),omitEpoch(q));
 assert.deepEqual(initial,await state());
 const write={...a,revision:card.revision,offer_digest:q.offer_digest};
 assert(refused(await call('life_action_decide',{...write,offer_digest:'0'.repeat(64)})));
 assert(refused(await call('life_action_decide',{...write,unspecified:true})));
 assert(refused(await call('preview_life_action',{...a,days:30})));
 assert.deepEqual(initial,await state());
 const result=priv?ok(await call('life_action_decide',write)):await web('life_action_decide',write);
 assert.equal(result.card.year,card.year);assert.equal(result.card.revision,card.revision+1);
 assert.equal(result.card.life_action_receipt.impacts.spent_cents,0);
 card=result.card;const committed=await state();
 assert(refused(await call('life_action_decide',write)));assert.deepEqual(committed,await state());
 const target_id='peer_2008_0';
 assert(refused(await call('preview_life_action',{kind:'journey',parameters:{target_id,days:30,scope:'international',mode:'date',budget_cents:1000000}})));
 for(let i=0;i<13;i++)card=ok(await call('play_one_year',{revision:card.revision,choice_id:'drift'})).card;
 card=ok(await call('relationship_interact',{revision:card.revision,target_id,action:'appreciate',evidence:null})).card;
 const invite=ok(await call('preview_relationship_journey',{target_id,step:'invite_date'}));assert.equal(invite.response,'accept');
 card=ok(await call('relationship_journey_decide',{revision:card.revision,target_id,step:'invite_date',offer_digest:invite.offer_digest})).card;
 card=ok(await call('play_planned_year',{revision:card.revision,plan_id:'financial_focus'})).card;
 const gift={kind:'everyday',parameters:{actions:[{kind:'gift_support',subject:target_id,minutes:15,amount_cents:2000}],budget_cents:2000}};
 const giftBefore=await state(),g=ok(await call('preview_life_action',gift));assert.equal(g.quoted_cents,2000);
 const gifted=ok(await call('life_action_decide',{...gift,revision:card.revision,offer_digest:g.offer_digest}));assert.equal(gifted.card.life_action_receipt.impacts.spent_cents,2000);
 const old=JSON.parse(JSON.parse(giftBefore.checkpoint).active).world,newer=JSON.parse(JSON.parse((await state()).checkpoint).active).world;
 assert.equal(old.characters[old.protagonist_id].finances.money_cents.liquid_savings-newer.characters[newer.protagonist_id].finances.money_cents.liquid_savings,2000);
 assert.equal(newer.characters[target_id].finances.money_cents.liquid_savings-old.characters[target_id].finances.money_cents.liquid_savings,2000);
 card=gifted.card;
 const contract={kind:"everyday",parameters:{actions:[
  {kind:"set_limit",subject:"",minutes:15,amount_cents:10000,day:60},
  {kind:"course",subject:"kitchen",minutes:120,amount_cents:0},
  {kind:"appointment",subject:"counselling",minutes:45,amount_cents:0},
  {kind:"pay_bill",subject:"utilities",minutes:15,amount_cents:2000}],budget_cents:8000}};
 const firstState=await state();
 const offer=ok(await call("preview_life_action",contract));
 assert.equal(offer.activity_day,60);assert.equal(offer.quoted_cents,8000);
 const commit={...contract,revision:card.revision,offer_digest:offer.offer_digest};
 if(!priv){
  assert.deepEqual(omitEpoch(await web("preview_life_action",contract)),omitEpoch(offer));
  assert(refused(await call("life_action_decide",{...commit,epoch:"0".repeat(64)})));
 }
 assert.deepEqual(firstState,await state());
 const receipt=priv?ok(await call("life_action_decide",commit)):await web("life_action_decide",commit);
 card=receipt.card;
 assert.equal(card.life_action_receipt.impacts.spent_cents,8000);
 const snapshot=await state();
 assert(refused(await call("life_action_decide",commit)));
 assert(refused(await call("preview_life_action",contract)));
 assert.deepEqual(snapshot,await state());
 const ledger=ok(await call("life_action_catalog")).kinds[0].availability.contracts;
 assert.equal(ledger.plan_spending_cents,10000);
 assert.equal(ledger.invoice_remaining_cents.utilities,10000);
 assert.equal(ledger.course_minutes.kitchen,120);
 console.log("WORD IS BOND PASS worker day 60, exact 8000 cents, ledger, stale/epoch rollback");
 const recreation={kind:'everyday',parameters:{actions:[{kind:'recreation',subject:'tennis',minutes:60,amount_cents:0},{kind:'recreation',subject:'knitting',minutes:60,amount_cents:0}],budget_cents:0}};
 const rec=ok(await call('preview_life_action',recreation));assert.equal(rec.minutes,120);assert.equal(rec.quoted_cents,0);
 const recDone=ok(await call('life_action_decide',{...recreation,revision:card.revision,offer_digest:rec.offer_digest}));
 assert.equal(recDone.card.year,card.year);assert.equal(recDone.card.life_action_receipt.impacts.spent_cents,0);card=recDone.card;
 const p=ok(await call('travel_preferences',{target_id,scope:'international'}));
 assert(p.destination_name.includes(','));assert(p.experiences.length);
 const trip={kind:'journey',parameters:{target_id,days:30,scope:'international',mode:'date',budget_cents:0}};
 const before=await state();const t=ok(await call('preview_life_action',trip));assert.equal(t.reason,'budget_exceeded');assert.equal(t.response,'decline');
 assert.deepEqual(before,await state());
 const done=ok(await call('life_action_decide',{...trip,revision:card.revision,offer_digest:t.offer_digest}));
 assert.equal(done.card.year,card.year);assert.equal(done.card.revision,card.revision+1);
 assert.equal(done.card.life_action_receipt.title,'Shared journey: response');card=done.card;
 // Relationship choices must be usable through both actual workers, not just Python.
 for(const kind of ["marriage_talk","private_intimacy","family_talk"]){
  const action={kind:"everyday",parameters:{actions:[{kind,subject:target_id,minutes:30,amount_cents:0}],budget_cents:0}};
  const initial=await state();
  const quote=ok(await call("preview_life_action",action)),outcome=quote.outcomes[0];
  assert(["accept","decline"].includes(outcome.response));
  if(!priv)assert.deepEqual(omitEpoch(await web("preview_life_action",action)),omitEpoch(quote));
  assert.deepEqual(initial,await state());
  const request={...action,revision:card.revision,offer_digest:quote.offer_digest};
  assert(refused(await call("life_action_decide",{...request,offer_digest:"0".repeat(64)})));
  assert.deepEqual(initial,await state());
  const result=priv?ok(await call("life_action_decide",request)):await web("life_action_decide",request);
  assert.equal(result.card.revision,card.revision+1);assert.equal(result.card.year,card.year);
  assert.equal(result.card.relationship_journey.stage,"dating");
  assert.equal(result.card.life_action_receipt.impacts.spent_cents,0);
  const saved=await state();
  assert(refused(await call("life_action_decide",request)));assert.deepEqual(saved,await state());
  const restored=valueWorld(saved),prior=valueWorld(initial);
  assert.deepEqual(restored.event_log.slice(0,prior.event_log.length),prior.event_log);
  const event=restored.event_log.at(-2);assert.equal(JSON.parse(event.tags[4]).kind,kind);
  assert.equal(event.impacts.accepted,outcome.response==="accept"?1:0);
  if(outcome.response==="decline")assert.equal((event.impacts.trust_delta??0)+(event.impacts.affection_delta??0)+(event.impacts.family_interest??0),0);
  card=result.card;
 }
 console.log("LIFE THREADS ROMANTIC CHOICES PASS actual worker, exact quote, fresh consent, no year advance, stale refusal and preserved history");
 const intention={kind:"everyday",parameters:{actions:[{kind:"set_intention",subject:"health",minutes:15,amount_cents:0}],budget_cents:0}};
 const iq=ok(await call("preview_life_action",intention));
 card=ok(await call("life_action_decide",{...intention,revision:card.revision,offer_digest:iq.offer_digest})).card;
 const ir=ok(await call("voice_plan")).personal_life_threads;
 assert.equal(ir[0].domain,"health");
 if(!priv)assert.deepEqual(omitEpoch(await web("voice_plan",{})),omitEpoch(ok(await call("voice_plan"))));
 const proposal={kind:'proposal',parameters:{target_id}};
 const prop=ok(await call('preview_life_action',proposal));assert.equal(prop.response,'decline');assert.equal(prop.reason,'relationship_not_committed');
 const proposed=ok(await call('life_action_decide',{...proposal,revision:card.revision,offer_digest:prop.offer_digest}));
 assert.equal(proposed.card.year,card.year);assert.equal(proposed.card.relationship_journey.stage,'dating');
 console.log('LIVING INTENTIONS PASS actual native engine: catalog, composed health action, exact stale/unknown refusal, partner preferences, priced 30-day travel refusal, separate marriage proposal, no false acceptance or year change.');
}finally{await mf.dispose();}
