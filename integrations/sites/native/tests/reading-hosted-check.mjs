import {Miniflare} from 'miniflare';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const dir='build/worker',priv=!!process.env.AETHERWEAVE_TEST_PRIVATE_INDEX;
const modules=['index.js','dashboard.mjs','web.mjs','pilot-limits.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>/\.(wasm|bin)$/.test(p)).map(p=>'assets/'+p)].map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(p==='index.js'&&priv?process.env.AETHERWEAVE_TEST_PRIVATE_INDEX:dir+'/'+p)}));
const mf=new Miniflare({modules,compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
const f=JSON.parse(fs.readFileSync(process.argv[2],'utf8')), epoch='1234567890abcdef1234567890abcdef',sha=x=>createHash('sha256').update(x).digest('hex');
const db=await mf.getD1Database('DB'), row=async who=>db.prepare('SELECT * FROM players WHERE owner=?').bind(who).first();
const mut=args=>priv?args:{...args,epoch},val=r=>{assert.equal(r.isError,false,JSON.stringify(r));return r.structuredContent},refuse=r=>r.isError===true||!!r.structuredContent?.error||r.structuredContent?.status==='refused';
let seq=0;
async function rpc(who,name,args={}){const r=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers:{'Content-Type':'application/json','oai-authenticated-user-id':who},body:JSON.stringify({jsonrpc:'2.0',id:++seq,method:'tools/call',params:{name,arguments:args}})});assert.equal(r.status,200);return(await r.json()).result;}
async function web(who,name,args={}){const r=await mf.dispatchFetch('http://localhost/play',{method:'POST',headers:{'Content-Type':'application/json',Origin:'http://localhost','oai-authenticated-user-id':who},body:JSON.stringify({name,args})});const j=await r.json();assert.equal(j.ok,true,JSON.stringify(j));return j.result;}
async function seed(who,c){await db.prepare('INSERT INTO players(owner,revision,card_json,checkpoint,checkpoint_sha256,last_job) VALUES(?,?,?,?,?,?)').bind(who,c.card.revision,JSON.stringify(c.card),c.checkpoint,c.sha,sha(who)).run();if(!priv)await db.prepare('INSERT INTO owner_incarnations(owner,epoch) VALUES(?,?)').bind(who,epoch).run();}

const world=r=>JSON.parse(JSON.parse(r.checkpoint).active).world;
const cash=w=>w.characters[w.protagonist_id].finances.money_cents.liquid_savings;
const receipts={};
try {
 const migrations=process.env.AETHERWEAVE_TEST_PRIVATE_MIGRATIONS??'source';
 for(const n of fs.readdirSync(migrations).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migrations+'/'+n,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 for(const type of ['declined','discussed','solo','quiet','tired','stress']){
  const fixture=f[type],who='reading-'+type;await seed(who,fixture.base);const before=await row(who),w0=world(before);
  const catalog=val(await rpc(who,'life_action_catalog'));assert.deepEqual(catalog.reading_hour_v1.parameters,fixture.plan.parameters);
  const q=val(await rpc(who,'preview_life_action',fixture.plan));assert.deepEqual(q,priv?fixture.quote:{...fixture.quote,epoch});
  if(!priv)assert.deepEqual(await web(who,'preview_life_action',fixture.plan),q);
  assert.deepEqual(await row(who),before);const pred=q.reading_hour_v1,expected=pred.outcome;assert.equal(q.quoted_cents,0);assert.equal(pred.minutes,60);assert.equal(pred.settled,false);
  const args=mut({...fixture.plan,revision:before.revision,offer_digest:q.offer_digest});
  assert(refuse(await rpc(who,'life_action_decide',{...args,offer_digest:'0'.repeat(64)})));assert.deepEqual(await row(who),before);
  if(!priv)assert(refuse(await rpc(who,'life_action_decide',{...args,epoch:'0'.repeat(32)})));
  const job=sha(type+'-reading-pending');await db.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES (?,?,?,?,?,'pending')").bind(who,job,before.revision,'life_action_decide',JSON.stringify(args)).run();
  const pending=val(await rpc(who,'life_action_catalog'));assert.deepEqual(pending.kinds,[]);assert.equal(pending.reading_hour_v1,undefined);if(!priv)assert.deepEqual(await web(who,'life_action_catalog'),pending);
  assert.equal(val(await rpc(who,'cancel_pending',mut({job_id:job,base_revision:before.revision,confirmed:true}))).status,'cancelled');assert.deepEqual(await row(who),before);
  const res=await Promise.all([rpc(who,'life_action_decide',args),priv?rpc(who,'life_action_decide',args):web(who,'life_action_decide',args).catch(()=>null)]);
  const done=res.map((r,i)=>i===1&&!priv?r:r?.structuredContent).find(r=>r?.status==='completed');assert(done,JSON.stringify(res));const settled=await row(who),w=world(settled),r=done.card.life_action_receipt.reading_hour_v1;
  assert.equal(settled.revision,before.revision+1);assert.equal(done.card.year,fixture.base.card.year);assert.equal(r.outcome,expected);assert.equal(r.settled,true);assert.equal(r.minutes,60);assert.equal(r.cost_cents,0);assert.equal(r.contact_minutes,pred.contact_minutes);assert.equal(r.discussion_minutes,pred.discussion_minutes);assert.equal(cash(w),cash(w0));assert.deepEqual(w.graph,w0.graph);
  for(const [k,c] of Object.entries(w0.characters))if(k!==w0.protagonist_id)assert.deepEqual(w.characters[k],c);
  assert.equal(w.event_log.length,w0.event_log.length+3);assert.equal(w.reading_hours_v1.length,1);const event=w.event_log[r.step_index];assert.equal(event.impacts.minutes,60);assert.equal(event.impacts.spent_cents,0);
  assert.deepEqual(event.involved,r.discussion_minutes?[w.protagonist_id,r.contact_id]:[w.protagonist_id]);
  assert(refuse(await rpc(who,'life_action_decide',args)));assert.deepEqual(await row(who),settled);
  assert.equal(val(await rpc(who,'life_action_catalog')).reading_hour_v1,undefined);assert(refuse(await rpc(who,'preview_life_action',fixture.plan)));assert.deepEqual(await row(who),settled);
  assert.equal(val(await rpc(who+'-other','show_life_card')).card.stage,'start');
  if(!priv){async function backup(owner,x,body,ep){const rr=await mf.dispatchFetch('http://localhost/save/'+x,{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':owner,'x-aetherweave-epoch':ep},body:JSON.stringify(body)});const j=await rr.json();assert.equal(j.ok,true,JSON.stringify(j));return j.result;}
   const saved=await backup(who,'export',{revision:settled.revision},epoch);await backup(who+'-restore','import',saved,'initial');assert.equal((await row(who+'-restore')).checkpoint_sha256,settled.checkpoint_sha256);}
  if(type==='discussed'){
   receipts.active={card:JSON.parse(settled.card_json),checkpoint:settled.checkpoint,sha:settled.checkpoint_sha256};
   const next=val(await rpc(who,'new_life',mut({revision:settled.revision,seed:31})));const archive=await row(who);assert.equal(next.card.revision,settled.revision+1);
   receipts.archive={card:JSON.parse(archive.card_json),checkpoint:archive.checkpoint,sha:archive.checkpoint_sha256};
   const resume=val(await rpc(who,'resume_life',mut({revision:archive.revision,slot:next.card.paused[0].slot})));assert.equal(resume.card.revision,archive.revision+1);const resumed=await row(who);assert.deepEqual(world(resumed).reading_hours_v1,w.reading_hours_v1);
  }
  console.log('PASS '+type+' reading '+expected+', quote/zero spend/exact attendance, cancel/race/stale/owner/restore',priv?'private':'shared');
 }
 fs.writeFileSync(process.argv[3],JSON.stringify(receipts));
}finally{await mf.dispose();}
