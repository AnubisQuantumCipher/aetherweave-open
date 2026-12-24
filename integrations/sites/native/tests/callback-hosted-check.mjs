// Actual runtime with natural synthetic callback and deliberate tampering of disposable rows.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {Miniflare} from 'miniflare';
const dir='build/worker',priv=process.env.AETHERWEAVE_TEST_PRIVATE_INDEX;
const migrations=priv?process.env.AETHERWEAVE_TEST_PRIVATE_MIGRATIONS:'source';
const fixture=JSON.parse(fs.readFileSync(process.argv[2],'utf8')),epoch='aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa';
const names=['index.js','dashboard.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...(!priv?['web.mjs','pilot-limits.mjs']:[]),...fs.readdirSync(dir+'/assets').filter(p=>/\.(wasm|bin)$/.test(p)).map(p=>'assets/'+p)];
const modules=names.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(p==='index.js'&&priv?priv:dir+'/'+p)}));
const mf=new Miniflare({modules,compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
const db=await mf.getD1Database('DB');
async function seed(owner,cp){
 await db.prepare('INSERT INTO players(owner,revision,card_json,checkpoint,checkpoint_sha256,last_job) VALUES(?,?,?,?,?,?)').bind(owner,fixture.revision,JSON.stringify(fixture.card),cp.checkpoint,cp.checkpoint_sha256,'synthetic').run();
 if(!priv)await db.prepare('INSERT INTO owner_incarnations(owner,epoch) VALUES(?,?)').bind(owner,epoch).run();
}
const row=owner=>db.prepare('SELECT * FROM players WHERE owner=?').bind(owner).first();
async function rpc(owner,name,args={}){
 const r=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':owner},body:JSON.stringify({jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}})});
 assert.equal(r.status,200);return (await r.json()).result;
}
function ok(r){assert.equal(!!r.isError,false,JSON.stringify(r));return r.structuredContent;}
function denied(r){return r.isError||r.structuredContent?.error||r.structuredContent?.status==='refused';}
const args={revision:fixture.revision,choice_id:'accept',...(!priv?{epoch}:{})};
try{
 for(const f of fs.readdirSync(migrations).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migrations+'/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 await seed('valid-synthetic',fixture.base);
 const valid=ok(await rpc('valid-synthetic','inspect_contact',{target_id:fixture.sibling}));assert.ok(valid.npc_offer);
 const prior=await row('valid-synthetic');
 const settled=ok(await rpc('valid-synthetic','answer_family_offer',args));assert.equal(settled.card.revision,fixture.revision+1);assert.equal(settled.card.year,fixture.card.year);
 const after=await row('valid-synthetic');assert.notDeepEqual(after,prior);
 assert.ok(denied(await rpc('valid-synthetic','answer_family_offer',args)));assert.deepEqual(await row('valid-synthetic'),after);
 for(const [owner,cp] of Object.entries(fixture.variants)){
  await seed(owner,cp);const before=await row(owner);
  const view=await rpc(owner,'inspect_contact',{target_id:fixture.sibling});assert.ok(!view.structuredContent?.npc_offer);
  const attempt=await rpc(owner,'answer_family_offer',args);
  assert.deepEqual(await row(owner),before);
  const job=await db.prepare("SELECT job_id,status FROM jobs WHERE owner=? AND status='pending'").bind(owner).first();
  if(job){
   assert.equal(attempt.structuredContent?.status,'pending',JSON.stringify(attempt).slice(0,400));
   const cancelled=ok(await rpc(owner,'cancel_pending',{job_id:job.job_id,base_revision:fixture.revision,confirmed:true,...(!priv?{epoch}:{})}));assert.equal(cancelled.status,'cancelled');
  }else assert.ok(denied(attempt),JSON.stringify(attempt).slice(0,400));
  assert.deepEqual(await row(owner),before);
 }
 console.log((priv?'PRIVATE':'SHARED')+' CALLBACK PASS: valid settlement exactly once, malformed/tampered/duplicate callbacks do not transfer');
}finally{await mf.dispose();}
