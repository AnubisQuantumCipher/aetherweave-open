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

const cash=w=>w.characters[w.protagonist_id].finances.money_cents.liquid_savings;
const world=r=>JSON.parse(JSON.parse(r.checkpoint).active).world;
async function inject(who,job,rev,args){await db.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES (?,?,?,?,?,'pending')").bind(who,job,rev,'life_action_decide',JSON.stringify(args)).run();}
async function quote(who,plan){return val(await rpc(who,'preview_life_action',plan));}
async function decide(who,plan,q){return val(await rpc(who,'life_action_decide',mut({...plan,revision:q.revision,offer_digest:q.offer_digest})));}
try{
 const migrations=process.env.AETHERWEAVE_TEST_PRIVATE_MIGRATIONS??'source';
 for(const n of fs.readdirSync(migrations).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migrations+'/'+n,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 for(const type of ['care','travel']){
  const fixture=f[type], legacy=type+'-legacy',who=type+'-first',oldOwner=type+'-old';
  await seed(legacy,fixture.legacy);const lr=await row(legacy);assert.equal(val(await rpc(legacy,'show_life_card')).card.revision,fixture.legacy.card.revision);assert.deepEqual(await row(legacy),lr);
  await seed(oldOwner,fixture.declined);const oldBefore=await row(oldOwner);const oldJob=sha(type+'-old-pending');
  await inject(oldOwner,oldJob,oldBefore.revision,fixture.old);
  assert.equal(val(await rpc(oldOwner,'retry_pending',mut({job_id:oldJob}))).status,'refused');
  assert.equal(val(await rpc(oldOwner,'show_life_card')).pending,null);assert.deepEqual(await row(oldOwner),oldBefore);
  await seed(who,fixture.base);const before=await row(who);
  const first=fixture.first,q=await quote(who,first);assert.deepEqual(await row(who),before);
  if(!priv)assert.deepEqual(await web(who,'preview_life_action',first),q);
  assert.equal(type==='care'?q.outcomes[0].response:q.response,'decline');
  const args=mut({...first,revision:before.revision,offer_digest:q.offer_digest});
  const pending=sha(type+'-cancel');await inject(who,pending,before.revision,args);
  const cancelled=val(await rpc(who,'cancel_pending',mut({job_id:pending,base_revision:before.revision,confirmed:true})));assert.equal(cancelled.status,'cancelled');assert.deepEqual(await row(who),before);
  // A new offer uses the same exact digest and neither a preview nor a cancelled job is a refusal.
  const q2=await quote(who,first);assert.equal(q2.offer_digest,q.offer_digest);
  if(!priv)assert(refuse(await rpc(who,'life_action_decide',{...args,epoch:'0'.repeat(32)})));
  assert.deepEqual(await row(who),before);
  assert(refuse(await rpc(who,'life_action_decide',{...args,offer_digest:'0'.repeat(64)})));assert.deepEqual(await row(who),before);
  const result=await Promise.all([rpc(who,'life_action_decide',args),priv?rpc(who,'life_action_decide',args):web(who,'life_action_decide',args).catch(()=>null)]);
  const done=result.map((r,i)=>(i===1&&!priv)?r:r?.structuredContent).find(r=>r?.status==='completed');
  assert(done,JSON.stringify(result));const settled=await row(who),receipt=done.card.life_action_receipt,w=world(settled),base=world(before);
  assert.equal(settled.revision,before.revision+1);assert.equal(cash(w),cash(base));assert.equal(done.card.year,fixture.base.card.year);
  const link=receipt.responses[0];assert.equal(link.response,'decline');assert.equal(w.event_log.length,base.event_log.length+(type==='care'?3:2));
  if(type==='care'){assert.equal(link.scheduled_minutes,60);assert.equal(link.response_index,20);}
  else {assert.equal(link.completion_index,null);assert.equal(link.response_index,4);}
  assert(refuse(await rpc(who,'life_action_decide',args)));assert.deepEqual(await row(who),settled);
  const oldplan={kind:fixture.old.kind,parameters:fixture.old.parameters};
  const repeated=await rpc(who,'preview_life_action',oldplan);assert(refuse(repeated));assert.match(JSON.stringify(repeated),/declined/);assert.deepEqual(await row(who),settled);
  assert.equal(val(await rpc(type+'-unrelated','show_life_card')).card.stage,'start');assert.deepEqual(await row(who),settled);
  if(!priv){async function backup(owner,x,body,ep){const r=await mf.dispatchFetch('http://localhost/save/'+x,{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':owner,'x-aetherweave-epoch':ep},body:JSON.stringify(body)});const j=await r.json();assert.equal(j.ok,true,JSON.stringify(j));return j.result;}
   const save=await backup(who,'export',{revision:settled.revision},epoch);await backup(who+'-restore','import',save,'initial');assert.equal((await row(who+'-restore')).checkpoint_sha256,settled.checkpoint_sha256);}
  console.log('PASS '+type+' legacy, old pending released, explicit cancel, concurrent one decline, no spend, read-only rephrased repeat, stale/owner/epoch/recovery',priv?'private':'shared');
 }
 const who='alternative';await seed(who,f.alternative);
 const trip=(days,cap,mode='date',target='n')=>({kind:'journey',parameters:{mode,days,scope:'local',budget_cents:cap,target_id:target}});
 const start=await row(who);let plan=trip(1,1,'social'),q=await quote(who,plan);assert.equal(q.reason,'budget_exceeded');let x=await decide(who,plan,q);assert.equal(x.card.life_action_receipt.responses[0].responder_id,null);assert.equal(cash(world(await row(who))),cash(world(start)));
 plan=trip(14,1000000);q=await quote(who,plan);assert.equal(q.reason,'shorter_trip_preferred');assert(q.alternative_days.includes(7));x=await decide(who,plan,q);assert.equal(x.card.life_action_receipt.responses[0].response,'alternative');
 plan=trip(7,1000000);q=await quote(who,plan);assert.equal(q.response,'accept');x=await decide(who,plan,q);assert.equal(x.card.life_action_receipt.responses[0].response,'accept');assert.equal(cash(world(await row(who))),cash(world(start))-q.quoted_cents);
 const solo=trip(1,1000000,'solo','p'), soloQ=await quote('travel-first',solo);assert.equal(soloQ.response,'accept');
 console.log('PASS financial constraint distinct, genuine shorter counteroffer and exact cost, solo travel still offered',priv?'private':'shared');
}finally{await mf.dispose();}
