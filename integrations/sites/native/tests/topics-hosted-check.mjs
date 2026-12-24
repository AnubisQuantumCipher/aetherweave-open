import assert from 'node:assert/strict';
import fs from 'node:fs';
import {Miniflare} from 'miniflare';
const dir='build/worker', priv=process.env.AETHERWEAVE_TEST_PRIVATE_INDEX;
const migrations=priv?process.env.AETHERWEAVE_TEST_PRIVATE_MIGRATIONS:'source';
assert.ok(migrations);
const names=['index.js','dashboard.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...(!priv?['web.mjs','pilot-limits.mjs']:[]),...fs.readdirSync(dir+'/assets').filter(p=>/\.(wasm|bin)$/.test(p)).map(p=>'assets/'+p)];
const modules=names.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(p==='index.js'&&priv?priv:dir+'/'+p)}));
const mf=new Miniflare({modules,compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
const db=await mf.getD1Database('DB'),owner='synthetic-topics';
const {card,baby,contact,...fixture}=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
let epoch='initial';
const row=()=>db.prepare('SELECT * FROM players WHERE owner=?').bind(owner).first();
async function rpc(name,args={},site=false){
 const r=await mf.dispatchFetch('http://localhost/'+(site?'play':'mcp'),{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':owner},body:JSON.stringify(site?{name,args}:{jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}})});
 assert.equal(r.status,200);const x=await r.json(); return site?x:x.result;
}
function ok(x,site=false){assert.equal(site?x.ok:!x.isError,true,JSON.stringify(x));return site?x.result:x.structuredContent;}
try{
 for(const f of fs.readdirSync(migrations).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migrations+'/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 if(priv){
  await db.prepare('INSERT INTO players (owner,revision,card_json,checkpoint,checkpoint_sha256,last_job) VALUES (?,?,?,?,?,?)').bind(owner,9,JSON.stringify(card),fixture.checkpoint,fixture.checkpoint_sha256,'synthetic-fixture').run();
 }else{
  const res=await mf.dispatchFetch('http://localhost/save/import',{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','X-AetherWeave-Epoch':'initial','oai-authenticated-user-id':owner},body:JSON.stringify(fixture)});
  const imported=ok(await res.json(),true);epoch=imported.card.epoch;assert.equal(imported.card.revision,9);
 }
 const before=await row(),replies=[];
 for(const [topic,scope,idx,activity] of [['Can we talk about the bullying at school?','journal_only',0,'walk'],['How is baby '+baby+' doing?','family_record',1,'park']]){
  const args={target_id:contact,topic};
  const scene=ok(await rpc('relationship_scene',args,!priv),!priv);
  const brief=ok(await rpc('inspect_contact',args));
  assert.equal(scene.reply,brief.reply);assert.deepEqual(scene.topic_context,brief.topic_context);
  assert.equal(brief.reply_is_simulated,true);assert.equal(brief.topic_context.scope,scope);assert.equal(brief.topic_context.event_index,idx);
  assert.deepEqual(brief.topic_preview.args.activities,[activity]);assert.equal(brief.topic_preview.event_index,idx);
  const preview=ok(await rpc('preview_living_moment',brief.topic_preview.args));
  assert.equal(preview.quoted_cents,0);assert.equal(preview.response,'accept');assert.deepEqual(await row(),before);
  replies.push(brief.reply);
 }
 assert.notEqual(replies[0],replies[1]);
 for(const topic of ['Did you bully me?','How is baby Unrecorded doing?']){
  const brief=ok(await rpc('inspect_contact',{target_id:contact,topic}));
  assert.equal(brief.topic_context,null);assert.equal(brief.next_step,null);assert.equal(brief.topic_preview,undefined);assert.match(brief.reply,/confirm/);
 }
 assert.deepEqual(await row(),before);
 await db.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES(?,?,?,?,?,'pending')").bind(owner,'synthetic-pending',9,'play_one_year','{}').run();
 for(const tool of ['relationship_scene','inspect_contact']){
  const view=ok(await rpc(tool,{target_id:contact,topic:'bullying'}));
  assert.equal(view.pending.job_id,'synthetic-pending');assert.deepEqual(view.choices,[]);assert.equal(view.topic_preview,undefined);
 }
 assert.deepEqual(await row(),before);
 console.log((priv?'PRIVATE':'SHARED')+' TOPIC PASS: two distinct grounded responses, separate evidence, unsupported claims refused, previews unchanged, pending guard');
}finally{await mf.dispose();}
