import {Miniflare} from 'miniflare';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {epochArgs,omitEpoch} from './test-epoch-helper.mjs';
const dir='build/worker';
const names=['index.js','dashboard.mjs','web.mjs','pilot-limits.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>p.endsWith('.wasm')||p.endsWith('.bin')).map(p=>'assets/'+p)];
const modules=names.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(dir+'/'+p)}));
if(process.env.AETHERWEAVE_TEST_PRIVATE_INDEX)modules.find(m=>m.path==='index.js').contents=fs.readFileSync(process.env.AETHERWEAVE_TEST_PRIVATE_INDEX);
const mf=new Miniflare({modules,compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
const owner='synthetic-moment-player';let seq=0;const priv=!!process.env.AETHERWEAVE_TEST_PRIVATE_INDEX;
async function call(name,args={}){
 const a=priv?args:await epochArgs(mf,owner,name,args);
 const r=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers:{'Content-Type':'application/json','oai-authenticated-user-id':owner},body:JSON.stringify({jsonrpc:'2.0',id:++seq,method:'tools/call',params:{name,arguments:a}})});
 return (await r.json()).result;
}
function ok(r){assert.equal(r.isError,false,JSON.stringify(r));return r.structuredContent;}
async function web(name,args){const r=await mf.dispatchFetch('http://localhost/play',{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':owner},body:JSON.stringify({name,args:await epochArgs(mf,owner,name,args)})});const j=await r.json();assert.equal(j.ok,true,JSON.stringify(j));return j.result;}
const target_id='peer_2008_0';const args={target_id,activities:['gym','healthy_dinner','movie'],mode:'date',budget_cents:10000};
try{
 const db=await mf.getD1Database('DB');const migrations=process.env.AETHERWEAVE_TEST_PRIVATE_MIGRATIONS??'source';
 for(const f of fs.readdirSync(migrations).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migrations+'/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 const state=()=>db.prepare('SELECT * FROM players WHERE owner=?').bind(owner).first();
 let card=ok(await call('start_life',{seed:1})).card;
 assert.equal((await call('preview_living_moment',args)).isError,true);
 for(let i=0;i<13;i++)card=ok(await call('play_one_year',{revision:card.revision,choice_id:'drift'})).card;
 card=ok(await call('relationship_interact',{revision:card.revision,target_id,action:'appreciate',evidence:null})).card;
 const invitation=ok(await call('preview_relationship_journey',{target_id,step:'invite_date'}));assert.equal(invitation.response,'accept');
 card=ok(await call('relationship_journey_decide',{revision:card.revision,target_id,step:'invite_date',offer_digest:invitation.offer_digest})).card;
 const preFunds=await state();
 const poor=await call('preview_living_moment',args);assert(poor.isError||poor.structuredContent?.error);assert.deepEqual(await state(),preFunds);
 card=ok(await call('play_planned_year',{revision:card.revision,plan_id:'financial_focus'})).card;
 const before=await state(),q=ok(await call('preview_living_moment',args));
 assert.equal(q.response,'accept');assert.equal(q.quoted_cents,8900);assert.equal(q.minutes,255);
 if(!priv)assert.deepEqual(omitEpoch(await web('preview_living_moment',args)),omitEpoch(q));
 assert.deepEqual(await state(),before);
 const forged=await call('living_moment_decide',{revision:card.revision,...args,offer_digest:'0'.repeat(64)});
 assert(forged.isError||forged.structuredContent?.status==='refused',JSON.stringify(forged));assert.deepEqual(await state(),before);
 const revision=card.revision,year=card.year;
 const commit={revision,...args,offer_digest:q.offer_digest};
 const result=priv?ok(await call('living_moment_decide',commit)):await web('living_moment_decide',commit);
 assert.equal(result.card.revision,revision+1);assert.equal(result.card.year,year);
 assert.equal(result.card.moment_receipt.phase,'completed');assert.equal(result.card.moment_receipt.impacts.spent_cents,8900);
 const committed=await state();const s=ok(await call('living_moment_status'));assert.equal(s.recent.at(-1).event_index,result.card.moment_receipt.event_index);assert.deepEqual(s.recent.at(-1).activities,args.activities);
 const old=JSON.parse(JSON.parse(before.checkpoint).active).world;const fresh=JSON.parse(JSON.parse(committed.checkpoint).active).world;
 assert.equal(old.characters[old.protagonist_id].finances.money_cents.liquid_savings-fresh.characters[fresh.protagonist_id].finances.money_cents.liquid_savings,8900);
 assert.equal(fresh.event_log.length,old.event_log.length+3);
 assert.equal((await call('living_moment_decide',commit)).isError,true);assert.deepEqual(await state(),committed);
 assert.equal(ok(await call('relationship_journey_status')).stage,'dating');
 console.log('LIVING MOMENTS PASS actual native engine: adult consent, ordered gym/dinner/movie, exact cents, no annual advance, causal record, stale and forged refusal, read-only preview.');
}finally{await mf.dispose();}
