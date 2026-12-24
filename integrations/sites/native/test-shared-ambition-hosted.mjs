import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import {epochFor,epochArgs,omitEpoch} from './test-epoch-helper.mjs';
const {Miniflare}=await import(process.env.MINIFLARE_MODULE??'miniflare');
const dir=process.env.WORKER_DIR??'build/worker';
const files=['index.js','dashboard.mjs','web.mjs','pilot-limits.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>p.endsWith('.wasm')||p.endsWith('.bin')).map(p=>'assets/'+p)];
const mf=new Miniflare({modules:files.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(path.join(dir,p))})),compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
let rid=0; const owner='synthetic-ambition-one',other='synthetic-ambition-other';
async function call(who,name,args={}){const r=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers:{'Content-Type':'application/json','oai-authenticated-user-id':who},body:JSON.stringify({jsonrpc:'2.0',id:++rid,method:'tools/call',params:{name,arguments:await epochArgs(mf,who,name,args)}})});return {http:r.status,json:await r.json()};}
function ok(r){assert.equal(r.http,200);assert.equal(r.json.result.isError,false,JSON.stringify(r.json));return r.json.result.structuredContent;}
function deny(r){assert.ok(r.http>=400||r.json.result?.isError===true||r.json.result?.structuredContent?.status==='refused',JSON.stringify(r));}
async function web(who,name,args={}){const r=await mf.dispatchFetch('http://localhost/play',{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':who},body:JSON.stringify({name,args:await epochArgs(mf,who,name,args)})});const j=await r.json();assert.equal(r.status,200,JSON.stringify(j));assert.equal(j.ok,true);return j.result;}
async function backup(who,action,body){return mf.dispatchFetch('http://localhost/save/'+action,{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':who,'X-AetherWeave-Epoch':await epochFor(mf,who)},body:JSON.stringify(body)});}
async function backupOK(r){const p=await r.json();assert.equal(r.status,200,JSON.stringify(p));assert.equal(p.ok,true);return omitEpoch(p.result);}
const terms={target_id:'peer_2020_0',protagonist_target_cents:500000,participant_target_cents:300000,protagonist_reserve_cents:100000,participant_reserve_cents:0,review_year:2024,deadline_year:2026};
const world=cp=>JSON.parse(JSON.parse(cp).active).world;
const sha=x=>crypto.createHash('sha256').update(x,'utf8').digest('hex');
try{
 const db=await mf.getD1Database('DB');for(const f of ['0000_players.sql','0001_pilot_limits.sql','0002_owner_incarnations.sql'])for(const q of fs.readFileSync('source/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 const state=o=>db.prepare('SELECT revision,checkpoint,checkpoint_sha256,last_job,card_json FROM players WHERE owner=?').bind(o).first();
 let card=ok(await call(owner,'start_life',{seed:42})).card;
 for(let i=0;i<23;i++){const r=ok(await call(owner,'play_one_year',{revision:card.revision,choice_id:JSON.parse((await db.prepare('SELECT card_json FROM players WHERE owner=?').bind(owner).first()).card_json).choices.some(c=>c.id==='career')?'career':'drift'})); assert.equal(r.status,'completed');card=r.card;}
 assert.equal(card.year,2023);assert.equal(card.age,28);
 const beforeContact=await state(owner);deny(await call(owner,'preview_shared_ambition',terms));assert.deepEqual(await state(owner),beforeContact);
 card=ok(await call(owner,'relationship_interact',{revision:card.revision,target_id:terms.target_id,action:'appreciate',evidence:null})).card;
 const adult=await state(owner);const preview=ok(await call(owner,'preview_shared_ambition',terms));assert.equal(preview.response,'accept');
 assert.deepEqual(omitEpoch(await web(owner,'preview_shared_ambition',terms)),omitEpoch(preview));assert.deepEqual(await state(owner),adult);
 assert.equal(ok(await call(other,'shared_ambition_status')).revision,0);
 deny(await call(owner,'shared_ambition_propose',{revision:card.revision,...terms,offer_digest:'0'.repeat(64)}));
 assert.deepEqual(await state(owner),adult);assert.equal(ok(await call(owner,'show_life_card')).pending,null);
 // Cross-channel explicit decision; browser and MCP share exact owner/epoch state.
 const made=await web(owner,'shared_ambition_propose',{revision:card.revision,...terms,offer_digest:preview.offer_digest});assert.equal(made.status,'completed');card=made.card;assert.equal(card.year,2023);const committed=await state(owner);
 const prior=world(adult.checkpoint),after=world(committed.checkpoint);delete prior.event_log;delete after.event_log;delete after.shared_ambition;assert.deepEqual(prior,after);
 const r0=ok(await call(owner,'shared_ambition_status'));assert.equal(r0.stage,'active');assert.equal(r0.goal.terms_history[0].consents.length,2);
 deny(await call(owner,'shared_ambition_propose',{revision:adult.revision,...terms,offer_digest:preview.offer_digest}));assert.deepEqual(await state(owner),committed);
 const savedStart=await backupOK(await backup(owner,'export',{revision:card.revision}));
 for(let i=0;i<3;i++){const result=await web(owner,'play_planned_year',{revision:card.revision,plan_id:'financial_focus'});assert.equal(result.status,'completed');card=result.card;const x=ok(await call(owner,'shared_ambition_status'));assert.equal(x.stage,i===2?'achieved':'active');assert.equal(x.goal.measurements[i].participant_liquid_cents,(i+1)*141360);assert.equal(x.year,2024+i);}
 const final=await state(owner);const complete=ok(await call(owner,'shared_ambition_status'));assert.equal(complete.current_readiness.currently_compliant,true);assert.equal(complete.goal.measurements.length,3);
 const packed=await backupOK(await backup(owner,'export',{revision:card.revision}));assert.equal(packed.checkpoint,final.checkpoint);
 await backupOK(await backup(other,'import',savedStart));let resumed=ok(await call(other,'show_life_card')).card;
 for(let i=0;i<3;i++){const x=ok(await call(other,'play_planned_year',{revision:resumed.revision,plan_id:'financial_focus'}));assert.equal(x.status,'completed');resumed=x.card;}
 assert.equal((await state(other)).checkpoint,final.checkpoint);
 // Authenticated ownership and old epoch remain distinct, even if data are imported.
 const stale=await epochFor(mf,other);await backupOK(await backup(other,'erase',{revision:resumed.revision,confirmation:'ERASE MY WORLD'}));await backupOK(await backup(other,'import',savedStart));const restored=await state(other);
 deny(await call(other,'shared_ambition_decide',{revision:restored.revision,epoch:stale,decision:'withdraw',terms_digest:r0.terms_digest}));assert.deepEqual(await state(other),restored);
 console.log('PASS real seed42, recorded interaction, explicit exact proposal shared across browser/MCP, no unrelated state changes, 3 measured years, exact restore/replay and stale epoch refusal');
 // Tamper a persisted consent actor in a copied portable save and recompute checksum.
 let envelope=JSON.parse(savedStart.checkpoint),active=JSON.parse(envelope.active);let m=active.world.shared_ambition.terms_history[0].consents[1];m.actor_id=active.world.protagonist_id;envelope.active=JSON.stringify(active);const tampered=JSON.stringify(envelope);const bad=await backup('synthetic-forged-goal','import',{...savedStart,checkpoint:tampered,checkpoint_sha256:sha(tampered)});assert.equal(bad.status,400);assert.equal(await state('synthetic-forged-goal'),null);
 console.log('PASS import rejects recomputed-hash forged consent');
 for(const caseName of ['orphan','gap','missing_consent']){
  let e=JSON.parse(savedStart.checkpoint),active=JSON.parse(e.active);const w=active.world;
  if(caseName==='orphan')delete w.shared_ambition;
  else if(caseName==='gap')w.current_year+=1;
  else {const g=w.shared_ambition;g.status='countered';const rec=g.terms_history.at(-1);rec.consents=rec.consents.filter(c=>c.actor_id===rec.terms.participant_id);}
  e.active=JSON.stringify(active);const cp=JSON.stringify(e),who='synthetic-goal-'+caseName;
  const rejected=await backup(who,'import',{...savedStart,checkpoint:cp,checkpoint_sha256:sha(cp)});assert.equal(rejected.status,400,caseName);assert.equal(await state(who),null);
 }
 console.log('PASS actual hosted recovery refuses orphan evidence, active year gaps and omitted consent even with matching checksums');
 const waiting='synthetic-pending-goal';await backupOK(await backup(waiting,'import',savedStart));const pendingBefore=await state(waiting);const id=sha('pending-goal-staged');
 await db.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES (?,?,?,?,?,'pending')").bind(waiting,id,pendingBefore.revision,'play_one_year',JSON.stringify({revision:pendingBefore.revision,choice_id:'drift'})).run();
 const pendingGoal=ok(await call(waiting,'shared_ambition_status'));assert.deepEqual(pendingGoal.choices,[]);assert.equal(pendingGoal.pending.job_id,id);assert.deepEqual(await state(waiting),pendingBefore);
 assert.equal(ok(await call(waiting,'cancel_pending',{job_id:id,base_revision:pendingBefore.revision,confirmed:true})).status,'cancelled');assert.deepEqual(await state(waiting),pendingBefore);
 console.log('PASS active pending job suppresses offered goal writes and exact cancel retains state');

}finally{await mf.dispose();}
