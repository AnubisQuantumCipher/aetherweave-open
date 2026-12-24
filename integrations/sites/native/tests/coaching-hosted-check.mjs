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
const db=await mf.getD1Database('DB'), owner='synthetic-coaching';
let epoch='initial';
const row=()=>db.prepare('SELECT * FROM players WHERE owner=?').bind(owner).first();
async function rpc(name,args={},site=false){
 const r=await mf.dispatchFetch('http://localhost/'+(site?'play':'mcp'),{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':owner},body:JSON.stringify(site?{name,args}:{jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}})});
 assert.equal(r.status,200);const x=await r.json(); return site?x:x.result;
}
function ok(x,site=false){assert.equal(site?x.ok:!x.isError,true,JSON.stringify(x));return site?x.result:x.structuredContent;}
function bind(revision){return priv?{revision}:{revision,epoch};}

try{
 for(const f of fs.readdirSync(migrations).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migrations+'/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 const started=ok(await rpc('start_life',{seed:3,...(!priv?{epoch:'initial'}:{})}));epoch=started.epoch??started.card?.epoch??epoch;
 for(let r=1;r<8;r++)assert.equal(ok(await rpc('play_one_year',{...bind(r),choice_id:'drift'})).card.revision,r+1);
 const before=await row(), target='father_of_prot_3', topic='Dad, can we talk about your coaching and the bullying at school?';
 const args={target_id:target,topic};
 const view=ok(await rpc('inspect_contact',args));
 const scene=ok(await rpc('relationship_scene',args,!priv),!priv);
 assert.deepEqual(view.topic_evidence,scene.topic_evidence);
 assert.deepEqual(view.topic_evidence.map(x=>[x.event_index,x.year]),[[4,2004],[3,2002]]);
 assert.ok(view.topic_evidence.every(x=>x.cause_id===null));
 assert.match(view.spoken_summary,/neither a causal link/);
 assert.equal(view.topic_preview.tool,'preview_living_moment');
 const preview=ok(await rpc('preview_living_moment',view.topic_preview.args));assert.equal(preview.quoted_cents,0);assert.equal(preview.response,'accept');
 for(const [query,actor,yr,indices] of [[topic,target,2002,[3]],[topic,target,2004,[4]],['Did your coaching cause the bullying?',target,null,[]],['Dad, can we talk about your coaching and the bullying at school?','mother_of_prot_3',null,[]]]){
  const r=ok(await rpc('inspect_contact',{target_id:actor,topic:query,...(yr===null?{}:{memory_year:yr})}));
  assert.deepEqual((r.topic_evidence??[]).map(x=>x.event_index),indices);assert.equal(r.topic_preview,undefined);
 }
 assert.deepEqual(await row(),before);
 await db.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES(?,?,?,?,?,'pending')").bind(owner,'synthetic-pending',8,'play_one_year','{}').run();
 for(const tool of ['relationship_scene','inspect_contact']){
  const r=ok(await rpc(tool,args));assert.equal(r.pending.job_id,'synthetic-pending');assert.deepEqual(r.choices,[]);assert.equal(r.topic_preview,undefined);
 }
 const catalog=ok(await rpc('life_action_catalog'));assert.deepEqual(catalog.kinds,[]);assert.equal(catalog.pending.job_id,'synthetic-pending');
 assert.deepEqual(await row(),before);
 console.log((priv?'PRIVATE':'SHARED')+' COACHING PASS: natural separate evidence, chronological/causal refusal, preview and pending unchanged');
}finally{await mf.dispose();}
