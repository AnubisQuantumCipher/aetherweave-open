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
const digest=r=>sha(JSON.parse(r.checkpoint).active);
async function quote(who,name,args){return val(await rpc(who,name,args));}
try {
 const migrations=process.env.AETHERWEAVE_TEST_PRIVATE_MIGRATIONS??'source';
 for(const n of fs.readdirSync(migrations).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migrations+'/'+n,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 for(const type of ['accept','decline']){
  const fixture=f[type],who=type+'-study';
  await seed(who,fixture.base);const before=await row(who),w0=world(before);
  const catalog=val(await rpc(who,'life_action_catalog')),routes=catalog.study_options_v1;
  assert.deepEqual(routes.solo,fixture.solo);assert.deepEqual(routes.contacts.map(c=>c.target_id),fixture.eligible);
  assert(!JSON.stringify(routes).includes('offer_digest'));assert.equal(routes.actor_id,w0.protagonist_id);
  if(!priv)assert.deepEqual(await web(who,'life_action_catalog'),catalog);
  const sq=await quote(who,'preview_life_action',routes.solo),q=await quote(who,'preview_living_moment',fixture.args);
  assert.equal(sq.offer_digest,fixture.solo_digest);assert.equal(q.offer_digest,fixture.shared_digest);assert.notEqual(sq.offer_digest,q.offer_digest);assert.equal(q.response,type);assert.equal(sq.minutes,60);assert.equal(sq.quoted_cents,0);assert.deepEqual(q.solo_study_v1,routes.solo);assert.deepEqual(await row(who),before);
  const args=mut({...fixture.args,revision:before.revision,offer_digest:q.offer_digest});
  const soloArgs=mut({...routes.solo,revision:before.revision,offer_digest:sq.offer_digest});
  assert(refuse(await rpc(who,'life_action_decide',{...soloArgs,offer_digest:q.offer_digest})));assert.deepEqual(await row(who),before);
  assert(refuse(await rpc(who,'living_moment_decide',{...args,offer_digest:sq.offer_digest})));assert.deepEqual(await row(who),before);
  const j=sha(type+'-pending-study');await db.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES (?,?,?,?,?,'pending')").bind(who,j,before.revision,'living_moment_decide',JSON.stringify(args)).run();
  const pending=val(await rpc(who,'life_action_catalog'));assert.equal(pending.pending.job_id,j);assert.equal(pending.study_options_v1,undefined);assert.deepEqual(pending.kinds,[]);
  if(!priv){const webPending=await web(who,'life_action_catalog');assert.deepEqual(webPending,pending);}
  assert.equal(val(await rpc(who,'preview_living_moment',fixture.args)).stage,'pending');
  assert.equal(val(await rpc(who,'cancel_pending',mut({job_id:j,base_revision:before.revision,confirmed:true}))).status,'cancelled');assert.deepEqual(await row(who),before);
  // Branch solo after exiting an unsubmitted social preview; no outcome is invented.
  const soloWho=who+'-solo';await seed(soloWho,fixture.base);const soloBase=await row(soloWho);
  if(!priv)assert(refuse(await rpc(soloWho,'life_action_decide',{...soloArgs,epoch:'0'.repeat(32)})));
  const race=await Promise.all([rpc(soloWho,'life_action_decide',soloArgs),priv?rpc(soloWho,'life_action_decide',soloArgs):web(soloWho,'life_action_decide',soloArgs).catch(()=>null)]);
  const result=race.map((r,i)=>i===1&&!priv?r:r?.structuredContent).find(r=>r?.status==='completed');assert(result,JSON.stringify(race));assert.equal(result.card.life_action_receipt.impacts.minutes,60);assert.equal(result.card.life_action_receipt.impacts.spent_cents,0);
  const soloAfter=await row(soloWho),ws=world(soloAfter);assert.equal(soloAfter.revision,soloBase.revision+1);assert.deepEqual(ws.graph,w0.graph);assert.equal(cash(ws),cash(w0));
  for(const [k,c] of Object.entries(w0.characters))if(k!==w0.protagonist_id)assert.deepEqual(ws.characters[k],c);
  assert(refuse(await rpc(soloWho,'living_moment_decide',args)));assert.deepEqual(await row(soloWho),soloAfter);
  // Separate actual shared choice, positive and negative natural branches.
  const shared=val(await rpc(who,'living_moment_decide',args));assert.equal(shared.card.moment_receipt.response,type);assert.equal(shared.card.year,fixture.base.card.year);
  const after=await row(who),w=world(after),i=shared.card.moment_receipt.event_index;assert.equal(after.revision,before.revision+1);assert.equal(cash(w),cash(w0));assert.equal(w.event_log.length,w0.event_log.length+(type==='accept'?3:2));
  let memories=0;for(const c of Object.values(w.characters))for(const m of c.memories)if(JSON.stringify(m.tags)===JSON.stringify(['living_moment','completed','event_index:'+i]))memories++;
  assert.equal(memories,type==='accept'?2:0);
  if(type==='decline'){
   assert.deepEqual(w.graph,w0.graph);const afterCatalog=val(await rpc(who,'life_action_catalog')).study_options_v1;assert(afterCatalog.solo);assert(!afterCatalog.contacts.some(c=>c.target_id===fixture.args.target_id));const fresh=await quote(who,'preview_life_action',afterCatalog.solo);
   const fallback=val(await rpc(who,'life_action_decide',mut({...afterCatalog.solo,revision:after.revision,offer_digest:fresh.offer_digest})));assert.equal(fallback.card.life_action_receipt.impacts.minutes,60);assert.equal(fallback.card.life_action_receipt.impacts.spent_cents,0);
  }
  const settled=await row(who);assert(refuse(await rpc(who,'living_moment_decide',args)));assert.deepEqual(await row(who),settled);
  assert.equal(val(await rpc(who+'-other','show_life_card')).card.stage,'start');assert.deepEqual(await row(who),settled);
  if(!priv){async function backup(owner,x,body,ep){const r=await mf.dispatchFetch('http://localhost/save/'+x,{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':owner,'x-aetherweave-epoch':ep},body:JSON.stringify(body)});const j=await r.json();assert.equal(j.ok,true,JSON.stringify(j));return j.result;}
   const save=await backup(who,'export',{revision:settled.revision},epoch);await backup(who+'-restore','import',save,'initial');assert.equal((await row(who+'-restore')).checkpoint_sha256,settled.checkpoint_sha256);}
  console.log('PASS natural '+type+' study: exact distinct previews, pending hidden, cancel, concurrent solo, shared evidence '+memories+', no spend, stale/owner persistence',priv?'private':'shared');
 }
}finally{await mf.dispose();}
