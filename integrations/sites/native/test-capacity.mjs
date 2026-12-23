/* Disposable actual hosted Worker: finite budget and portable recovery boundaries. */
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import {epochFor,epochArgs,omitEpoch} from './test-epoch-helper.mjs';
const {Miniflare}=await import(process.env.MINIFLARE_MODULE??'miniflare');
const dir=process.env.WORKER_DIR??'build/worker';
const files=['index.js','dashboard.mjs','web.mjs','pilot-limits.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>p.endsWith('.wasm')||p.endsWith('.bin')).map(p=>'assets/'+p)];
const mf=new Miniflare({modules:files.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(path.join(dir,p))})),compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
const bytes=s=>Buffer.byteLength(s,'utf8'),sha=s=>crypto.createHash('sha256').update(s,'utf8').digest('hex');
const fixture=JSON.parse(fs.readFileSync('tests/legacy-v0.7.0-checkpoint.json','utf8'));
const cpAt=(revision)=>{const e=JSON.parse(fixture.checkpoint),a=JSON.parse(e.active);a.revision=revision;a.story='É '+a.story;e.active=JSON.stringify(a);return JSON.stringify(e);};
const portable=(checkpoint,revision)=>({format:'aetherweave-save',version:1,revision,checkpoint,checkpoint_sha256:sha(checkpoint)});
const atRaw=(cp,n)=>cp+' '.repeat(n-bytes(cp));
// Trailing ASCII tabs are legitimate JSON whitespace but cost two bytes in a JSON string.
const atEnvelope=(cp,revision,n)=>{const gap=n-bytes(JSON.stringify(portable(cp,revision)));assert.ok(gap>=0);return cp+'\t'.repeat(Math.floor(gap/2))+' '.repeat(gap%2);};
let rid=0;
async function call(owner,name,args={}){const r=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers:{'Content-Type':'application/json','oai-authenticated-user-id':owner},body:JSON.stringify({jsonrpc:'2.0',id:++rid,method:'tools/call',params:{name,arguments:await epochArgs(mf,owner,name,args)}})});return {http:r.status,json:await r.json()};}
function ok(r){assert.equal(r.http,200);assert.equal(r.json.result.isError,false,JSON.stringify(r.json));return r.json.result.structuredContent;}
function deny(r){assert.ok(r.http>=400||r.json.result?.isError===true,JSON.stringify(r));}
async function backup(owner,action,body){return mf.dispatchFetch('http://localhost/save/'+action,{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':owner,'X-AetherWeave-Epoch':await epochFor(mf,owner)},body:JSON.stringify(body)});}
async function backupOK(r){const p=await r.json();assert.equal(r.status,200,JSON.stringify(p));assert.equal(p.ok,true);return omitEpoch(p.result);}
function capMatches(cap,cp,revision){assert.equal(cap.remaining_revision_writes,1000-revision);assert.equal(cap.raw_checkpoint.used_bytes,bytes(cp));assert.equal(cap.raw_checkpoint.headroom_bytes,1100000-bytes(cp));assert.equal(cap.portable_envelope.used_bytes,bytes(JSON.stringify(portable(cp,revision))));assert.equal(cap.native_contacts_input.used_bytes,bytes(JSON.stringify([cp,null,'','contacts',-1,null])));}
try{
 const db=await mf.getD1Database('DB');for(const f of ['0000_players.sql','0001_pilot_limits.sql','0002_owner_incarnations.sql'])for(const q of fs.readFileSync('source/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 const state=o=>db.prepare('SELECT revision,checkpoint,checkpoint_sha256,last_job,card_json FROM players WHERE owner=?').bind(o).first();
 const owner='synthetic-capacity-revision';
 const cp=cpAt(999);await backupOK(await backup(owner,'import',portable(cp,999)));const before=await state(owner);
 capMatches(ok(await call(owner,'show_life_card')).capacity,cp,999);
 // Read continuity is independent from conversation length. 1,000 actual MCP calls,
 // plus epoch reads, cannot consume one revision or grow the committed checkpoint.
 for(let i=0;i<1000;i++) assert.equal(ok(await call(owner,'show_life_card')).capacity.remaining_revision_writes,1);
 assert.deepEqual(await state(owner),before);
 const next=ok(await call(owner,'play_one_year',{revision:999,choice_id:'drift'}));assert.equal(next.status,'completed');assert.equal(next.revision,1000);const final=await state(owner);
 const card=ok(await call(owner,'show_life_card'));assert.equal(card.capacity.revision_exhausted,true);capMatches(card.capacity,final.checkpoint,1000);assert.equal(card.pending,null);
 for(const [name,args] of [['play_one_year',{revision:1000,choice_id:'drift'}],['play_planned_year',{revision:1000,plan_id:'anything'}],['configure_ambient',{revision:1000,mode:'enable'}],['collect_ambient',{revision:1000}],['new_life',{revision:1000,seed:42}],['relationship_interact',{revision:1000,target_id:'fake',action:'appreciate',evidence:null}]])deny(await call(owner,name,args));
 assert.deepEqual(await state(owner),final);assert.equal(ok(await call(owner,'show_life_card')).pending,null);
 const exported=await backupOK(await backup(owner,'export',{revision:1000}));assert.equal(exported.checkpoint,final.checkpoint);
 await backupOK(await backup('synthetic-capacity-restored','import',exported));assert.equal(ok(await call('synthetic-capacity-restored','show_life_card')).capacity.revision_exhausted,true);
 console.log('PASS 1,000 actual reads unchanged; one valid 999→1000 commit, later writes refused, export/restore at cap exact');
 for(const n of [1099999,1100000,1100001]){const who='synthetic-raw-'+n,raw=atRaw(cpAt(16),n),b=portable(raw,16);assert.equal(bytes(raw),n);const r=await backup(who,'import',b);if(n>1100000){assert.equal(r.status,400);assert.equal(await state(who),null);}else{await backupOK(r);capMatches(ok(await call(who,'show_life_card')).capacity,raw,16);assert.equal((await backupOK(await backup(who,'export',{revision:16}))).checkpoint,raw);}}
 console.log('PASS exact 1.1MB UTF-8 raw checkpoint boundary with non-ASCII and preserved whitespace');
 for(const n of [1499999,1500000,1500001]){const who='synthetic-envelope-'+n,raw=atEnvelope(cpAt(16),16,n),b=portable(raw,16);assert.equal(bytes(JSON.stringify(b)),n);assert.ok(bytes(raw)<1100000);const r=await backup(who,'import',b);if(n>1500000){assert.ok(r.status>=400);assert.equal(await state(who),null);}else{await backupOK(r);capMatches(ok(await call(who,'show_life_card')).capacity,raw,16);assert.equal((await backupOK(await backup(who,'export',{revision:16}))).checkpoint,raw);}}
 console.log('PASS exact 1.5MB escaped JSON portable transfer boundary');
 // Old active + paused worlds. Bind the renewal to the exact displayed epoch.
 const who='synthetic-capacity-restored',oldEpoch=await epochFor(mf,who);
 const renew=(identity,token,body={revision:1000,confirmation:'RENEW'},origin='http://localhost')=>mf.dispatchFetch('http://localhost/save/renew',{method:'POST',headers:{'Content-Type':'application/json','Origin':origin,'oai-authenticated-user-id':identity,'X-AetherWeave-Epoch':token},body:JSON.stringify(body)});
 const unchanged=await state(who);
 for(const args of [[who,oldEpoch,{revision:1000,confirmation:false}],[who,oldEpoch,{revision:999,confirmation:'RENEW'}],[who,oldEpoch,undefined,'https://other.invalid'],[who,await epochFor(mf,owner)],['',oldEpoch]]){
  assert.ok((await renew(...args)).status>=400);
  assert.deepEqual(await state(who),unchanged);
 }
 const id='e'.repeat(64);
 await db.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES (?,?,999,'play_one_year','{}','pending')").bind(who,id).run();
 assert.equal((await renew(who,oldEpoch)).status,400);
 assert.deepEqual(await state(who),unchanged);
 await db.prepare("DELETE FROM jobs WHERE owner=? AND job_id=? AND status='pending'").bind(who,id).run();
 const renewed=await backupOK(await renew(who,oldEpoch));
 assert.equal(renewed.status,'renewed');
 assert.equal(renewed.revision,1+card.card.paused.length);
 assert.notEqual(await epochFor(mf,who),oldEpoch);
 const now=await state(who);
 assert.equal((await renew(who,oldEpoch)).status,400);
 assert.deepEqual(await state(who),now);
 assert.deepEqual(await state(owner),final);
 const restored=ok(await call(who,'play_one_year',{revision:renewed.revision,choice_id:'drift'}));
 assert.equal(restored.status,'completed');
 assert.equal(restored.card.year,card.card.year+1);
 console.log('PASS legacy renewal, pending/foreign/unauthenticated/wrong-origin/stale requests refused, genuine next turn');
}finally{await mf.dispose();}
