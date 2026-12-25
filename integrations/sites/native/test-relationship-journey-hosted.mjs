import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import {epochFor,epochArgs,omitEpoch} from './test-epoch-helper.mjs';
const {Miniflare}=await import(process.env.MINIFLARE_MODULE??'miniflare');
const dir=process.env.WORKER_DIR??'build/worker';
const files=['index.js','dashboard.mjs','web.mjs','pilot-limits.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>p.endsWith('.wasm')||p.endsWith('.bin')).map(p=>'assets/'+p)];
const mf=new Miniflare({modules:files.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(path.join(dir,p))})),compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
let rid=0; const owner='synthetic-journey-one',other='synthetic-journey-other';
async function call(who,name,args={}){const r=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers:{'Content-Type':'application/json','oai-authenticated-user-id':who},body:JSON.stringify({jsonrpc:'2.0',id:++rid,method:'tools/call',params:{name,arguments:await epochArgs(mf,who,name,args)}})});return {http:r.status,json:await r.json()};}
function ok(r){assert.equal(r.http,200);assert.equal(r.json.result.isError,false,JSON.stringify(r.json));return r.json.result.structuredContent;}
function deny(r){assert.ok(r.http>=400||r.json.result?.isError===true||r.json.result?.structuredContent?.status==='refused',JSON.stringify(r));}
async function web(who,name,args={}){const r=await mf.dispatchFetch('http://localhost/play',{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':who},body:JSON.stringify({name,args:await epochArgs(mf,who,name,args)})});const j=await r.json();assert.equal(r.status,200,JSON.stringify(j));assert.equal(j.ok,true);return j.result;}
async function backup(who,action,body){return mf.dispatchFetch('http://localhost/save/'+action,{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':who,'X-AetherWeave-Epoch':await epochFor(mf,who)},body:JSON.stringify(body)});}
async function backupOK(r){const p=await r.json();assert.equal(r.status,200,JSON.stringify(p));assert.equal(p.ok,true);return omitEpoch(p.result);}

const target_id='peer_2008_0';
const world=cp=>JSON.parse(JSON.parse(cp).active).world;
const sha=x=>crypto.createHash('sha256').update(x,'utf8').digest('hex');
try {
 const db=await mf.getD1Database('DB');for(const f of ['0000_players.sql','0001_pilot_limits.sql','0002_owner_incarnations.sql'])for(const q of fs.readFileSync('source/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 const state=o=>db.prepare('SELECT revision,checkpoint,checkpoint_sha256,last_job,card_json FROM players WHERE owner=?').bind(o).first();
 let card=ok(await call(owner,'start_life',{seed:1})).card;
 for(let i=0;i<13;i++)card=ok(await call(owner,'play_one_year',{revision:card.revision,choice_id:'drift'})).card;
 assert.equal(card.age,18);assert.equal(card.year,2013);
 const step='invite_date'; const args={target_id,step};
 let p=ok(await call(owner,'preview_relationship_journey',args));assert.equal(p.response,'refuse');
 card=ok(await call(owner,'relationship_interact',{revision:card.revision,target_id,action:'appreciate',evidence:null})).card;
 const before=await state(owner);p=ok(await call(owner,'preview_relationship_journey',args));assert.equal(p.response,'accept');
 assert.deepEqual(omitEpoch(await web(owner,'preview_relationship_journey',args)),omitEpoch(p));assert.deepEqual(await state(owner),before);
 deny(await call(owner,'relationship_journey_decide',{revision:card.revision,...args,offer_digest:'0'.repeat(64)}));assert.deepEqual(await state(owner),before);
 card=(await web(owner,'relationship_journey_decide',{revision:card.revision,...args,offer_digest:p.offer_digest})).card;
 const accepted=await state(owner);assert.equal(card.year,2013);assert.equal(card.age,18);
 let js=ok(await call(owner,'relationship_journey_status'));assert.equal(js.stage,'dating');assert.equal(js.journey.participant_id,target_id);
 const prev=world(before.checkpoint),next=world(accepted.checkpoint);delete prev.event_log;delete next.event_log;delete next.relationship_journey;delete prev.graph;delete next.graph;assert.deepEqual(prev,next);
 deny(await call(owner,'relationship_journey_decide',{revision:before.revision,...args,offer_digest:p.offer_digest}));assert.deepEqual(await state(owner),accepted);
 assert.equal(ok(await call(other,'relationship_journey_status')).revision,0);
 const packed=await backupOK(await backup(owner,'export',{revision:card.revision}));
 const advance=async(who,c)=>{
  c=ok(await call(who,'play_one_year',{revision:c.revision,choice_id:'drift'})).card;
  assert.equal(c.year,2014);assert.equal(ok(await call(who,'relationship_journey_status')).stage,'dating');
  let scene=ok(await call(who,'relationship_scene',{target_id}));let promise=scene.choices.find(q=>q.id==='make_promise');assert.ok(promise);
  c=ok(await call(who,'relationship_interact',{revision:c.revision,target_id,action:'make_promise',evidence:promise.evidence})).card;
  c=ok(await call(who,'play_one_year',{revision:c.revision,choice_id:'drift'})).card;assert.equal(c.year,2015);
  const walk={target_id,activities:['walk'],mode:'social',budget_cents:0};
  const q=ok(await call(who,'preview_living_moment',walk));assert.equal(q.response,'accept');
  c=ok(await call(who,'living_moment_decide',{...walk,revision:c.revision,offer_digest:q.offer_digest})).card;
  scene=ok(await call(who,'relationship_scene',{target_id}));let keep=scene.choices.find(q=>q.id==='keep_promise');assert.ok(keep);
  c=ok(await call(who,'relationship_interact',{revision:c.revision,target_id,action:'keep_promise',evidence:keep.evidence})).card;
  const a={target_id,step:'commit_relationship'};const offer=ok(await call(who,'preview_relationship_journey',a));assert.equal(offer.response,'accept');
  c=(await web(who,'relationship_journey_decide',{revision:c.revision,...a,offer_digest:offer.offer_digest})).card;
  assert.equal(c.year,2015);assert.equal(ok(await call(who,'relationship_journey_status')).stage,'committed');return c;
 };
 card=await advance(owner,card);const committed=await state(owner);
 await backupOK(await backup(other,'import',packed));let copy=ok(await call(other,'show_life_card')).card;copy=await advance(other,copy);assert.equal((await state(other)).checkpoint,committed.checkpoint);
 const a={target_id,step:'withdraw'};const end=ok(await call(owner,'preview_relationship_journey',a));card=ok(await call(owner,'relationship_journey_decide',{revision:card.revision,...a,offer_digest:end.offer_digest})).card;assert.equal(card.year,2015);assert.equal(ok(await call(owner,'relationship_journey_status')).stage,'withdrawn');
 const final=await backupOK(await backup(owner,'export',{revision:card.revision}));
 for(const defect of ['orphan','forged','missing-marker','prior-marriage']){
   const envelope=JSON.parse(final.checkpoint),active=JSON.parse(envelope.active),w=active.world,j=w.relationship_journey;
   if(defect==='orphan')delete w.relationship_journey;
   else if(defect==='forged')w.event_log[j.steps[0].event_index].actor_id=j.protagonist_id;
   else {
    const edges=Object.values(w.graph.edges),e=edges.find(x=>x.from_id===j.protagonist_id&&x.to_id===j.participant_id);assert.ok(e);
    if(defect==='missing-marker')e.history=e.history.filter(h=>!String(h.kind).startsWith('journey_'));
    else e.history.unshift({kind:'marriage',year:2012,delta_aff:0,delta_trust:0,summary:'synthetic forged past'});
   }
   envelope.active=JSON.stringify(active);const cp=JSON.stringify(envelope),who='synthetic-journey-'+defect;
   const r=await backup(who,'import',{...final,checkpoint:cp,checkpoint_sha256:sha(cp)});assert.equal(r.status,400,defect);assert.equal(await state(who),null);
 }
 const waiting='synthetic-journey-pending';await backupOK(await backup(waiting,'import',packed));const snap=await state(waiting),id=sha('pending-journey-staged');
 await db.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES (?,?,?,?,?,'pending')").bind(waiting,id,snap.revision,'play_one_year',JSON.stringify({revision:snap.revision,choice_id:'drift'})).run();
 const pend=ok(await call(waiting,'relationship_journey_status'));assert.deepEqual(pend.choices,[]);assert.equal(pend.pending.job_id,id);
 const blocked=ok(await call(waiting,'preview_relationship_journey',a));assert.equal(blocked.pending.job_id,id);assert.deepEqual(blocked.choices,[]);
 assert.deepEqual(await state(waiting),snap);assert.equal(ok(await call(waiting,'cancel_pending',{job_id:id,base_revision:snap.revision,confirmed:true})).status,'cancelled');
 console.log('PASS real ordinary age18 dating, later kept meaningful-time promise, commitment in 2015, same-year withdrawal, both transports and byte-exact restore/replay; forged digest, stale revision, orphan/actor/marker/prior commitment, pending controls');
} finally{await mf.dispose();}
