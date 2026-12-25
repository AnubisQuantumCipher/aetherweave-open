import {Miniflare} from 'miniflare';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const priv=!!process.env.AETHERWEAVE_TEST_PRIVATE_INDEX,baseline=!!process.env.AETHERWEAVE_BASELINE_WORKER,dir=process.env.AETHERWEAVE_BASELINE_WORKER??'build/worker',migrations=process.env.AETHERWEAVE_TEST_PRIVATE_MIGRATIONS??'source';
const names=['index.js','dashboard.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...(!priv?['web.mjs','pilot-limits.mjs']:[]),...fs.readdirSync(dir+'/assets').filter(p=>/\.(wasm|bin)$/.test(p)).map(p=>'assets/'+p)];
const mf=new Miniflare({modules:names.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(p==='index.js'&&priv?process.env.AETHERWEAVE_TEST_PRIVATE_INDEX:dir+'/'+p)})),compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
const f=JSON.parse(fs.readFileSync(process.argv[2],'utf8')),sha=x=>createHash('sha256').update(x).digest('hex');
const db=await mf.getD1Database('DB'), row=who=>db.prepare('SELECT * FROM players WHERE owner=?').bind(who).first(),epoch='1234567890abcdef1234567890abcdef',epochs=new Map();
let seq=0;
function bound(who){return priv?{}:{epoch:epochs.get(who)??'initial'};}
async function request(who,path,body,ep=epochs.get(who)??'initial'){
 const r=await mf.dispatchFetch('http://localhost/'+path,{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':who,'x-aetherweave-epoch':ep},body:JSON.stringify(body)});return r.json();
}
async function rpc(who,name,args={}){return(await request(who,'mcp',{jsonrpc:'2.0',id:++seq,method:'tools/call',params:{name,arguments:args}})).result;}
const ok=r=>{assert.equal(r.isError,false,JSON.stringify(r));return r.structuredContent;}
const portable=c=>({format:'aetherweave-save',version:1,revision:c.card.revision,checkpoint:c.checkpoint,checkpoint_sha256:sha(c.checkpoint)});
async function importShared(who,c){const r=await request(who,'save/import',portable(c));if(r.ok)epochs.set(who,r.result.epoch);return r;}
async function seed(who,c){
 await db.prepare('INSERT INTO players(owner,revision,card_json,checkpoint,checkpoint_sha256,last_job) VALUES(?,?,?,?,?,?)').bind(who,c.card.revision,JSON.stringify(c.card),c.checkpoint,sha(c.checkpoint),sha(who)).run();
 if(!priv){await db.prepare('INSERT INTO owner_incarnations(owner,epoch) VALUES(?,?)').bind(who,epoch).run();epochs.set(who,epoch);}
}
async function open(who,c){if(priv)await seed(who,c);else{const r=await importShared(who,c);assert.equal(r.ok,true,JSON.stringify(r));const out=await request(who,'save/export',{revision:c.card.revision});assert.deepEqual(out.result,portable(c));}assert.equal((await row(who)).checkpoint_sha256,sha(c.checkpoint));}
async function commit(who,name,args,expected){const r=ok(await rpc(who,name,{...args,...bound(who)}));assert.equal(r.status,'completed',JSON.stringify(r));const s=await row(who);assert.equal(s.revision,args.revision+1);assert.equal(r.checkpoint_sha256,s.checkpoint_sha256);assert.equal(s.checkpoint_sha256,expected.sha);assert.equal(s.checkpoint,expected.checkpoint);return r;}
function world(cp){return JSON.parse(JSON.parse(cp).active).world;}
function cash(w,id){const z=w.characters[id].finances;return z.money_cents?.liquid_savings??Math.round(z.liquid_savings*100);}
try{
 for(const n of fs.readdirSync(migrations).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migrations+'/'+n,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 if(baseline){
  for(const field of ['sibling_name','share_cents','inherited_cents']){
   const c={card:f.current.card,checkpoint:f.bad[field].active};const r=await importShared('baseline-'+field,c);assert.equal(r.ok,true,JSON.stringify(r));console.log('REPRODUCED actual old worker accepts '+field+' in portable legacy');
  }
 }else{
  // Portable user-facing admission rejects malformed owner-supplied save;
  // injected D1 fixture exercises direct committed-checkpoint write guard separately.
  for(const [field,variants] of Object.entries(f.bad))for(const mode of ['active','archive']){
   const t=mode==='active'?f.current:f.archive,c={card:t.card,checkpoint:variants[mode]},who='bad-'+field+'-'+mode;
   if(!priv){const x=await importShared(who+'-import',c);assert.equal(x.ok,false,JSON.stringify(x));assert.equal(await row(who+'-import'),null);}
   await seed(who,c);const prior=await row(who);
   const name=mode==='active'?'choose_legacy':'resume_life',args=mode==='active'?{choice_id:'share',revision:2}:{slot:2,revision:3};
   const refused=await rpc(who,name,{...args,...bound(who)});
   assert.equal((await row(who)).checkpoint_sha256,prior.checkpoint_sha256);assert.deepEqual(await row(who),prior);
   assert.ok(refused.isError||['refused','pending'].includes(refused.structuredContent?.status),JSON.stringify(refused));
   const pending=ok(await rpc(who,'show_life_card')).pending;
   if(pending){const cancel=ok(await rpc(who,'cancel_pending',{job_id:pending.job_id,base_revision:prior.revision,confirmed:true,...bound(who)}));assert.equal(cancel.status,'cancelled');}
   assert.deepEqual(await row(who),prior);console.log('PASS malformed '+field+' '+mode+' refused without checkpoint change',priv?'private':'shared');
  }
  for(const name of ['current','legacy_float'])for(const choice of ['keep','share']){
   const who=name+'-'+choice,c=f[name];await open(who,c);const before=world(c.checkpoint);
   const result=await commit(who,'choose_legacy',{revision:2,choice_id:choice},f[name+'_'+choice]);assert.equal(result.card.legacy,null);const after=world((await row(who)).checkpoint);
   const moved=choice==='share'?f.share_cents:0;
   assert.equal(cash(before,f.heir)-cash(after,f.heir),moved);
   assert.equal(cash(after,f.sibling)-cash(before,f.sibling),moved);
   assert.equal(cash(after,f.parent),cash(before,f.parent));
   assert.equal(after.current_year,before.current_year);assert.deepEqual(after.event_log.slice(0,before.event_log.length),before.event_log);
   const saved=await row(who);const duplicate=await rpc(who,'choose_legacy',{revision:2,choice_id:choice,...bound(who)});assert.equal(duplicate.isError,true);assert.deepEqual(await row(who),saved);
   console.log('PASS '+name+' '+choice+' exact cents/events, no duplicate',priv?'private':'shared');
  }
  await open('archive-valid',f.archive);await commit('archive-valid','resume_life',{revision:3,slot:2},f.archive_resume);
  console.log('PASS paused inheritance exact resume',priv?'private':'shared');
  if(!priv){
   await open('renew-valid',f.packed);const r=await request('renew-valid','save/renew',{revision:1000,confirmation:'RENEW'});assert.equal(r.ok,true,JSON.stringify(r));assert.equal(r.result.revision,2);const oldEpoch=epochs.get('renew-valid');epochs.set('renew-valid',r.result.epoch);assert.notEqual(epochs.get('renew-valid'),oldEpoch);assert.equal((await row('renew-valid')).checkpoint_sha256,f.renew.sha);
   assert.equal((await rpc('renew-valid','resume_life',{revision:2,slot:1,epoch:oldEpoch})).isError,true);
  }else await open('renew-valid',f.renew);
  await commit('renew-valid','resume_life',{revision:2,slot:1},f.resumed);await commit('renew-valid','choose_legacy',{revision:3,choice_id:'share'},f.renew_share);
  console.log('PASS packed pending inheritance recovery/resume/share exact',priv?'private':'shared');
 }
}finally{await mf.dispose();}
