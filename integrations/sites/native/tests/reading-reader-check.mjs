import {Miniflare} from 'miniflare';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const [mode,dir,fixtureFile,checkpointsFile,outFile,migrations]=process.argv.slice(2);
const priv=process.env.AETHERWEAVE_TEST_PRIVATE_INDEX||null,epoch='1234567890abcdef1234567890abcdef';
const modules=['index.js','dashboard.mjs','web.mjs','pilot-limits.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>/\.(wasm|bin)$/.test(p)).map(p=>'assets/'+p)].filter(p=>fs.existsSync(dir+'/'+p)).map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(p==='index.js'&&priv?priv:dir+'/'+p)}));
const mf=new Miniflare({modules,compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
const f=JSON.parse(fs.readFileSync(fixtureFile)),checkpoints=JSON.parse(fs.readFileSync(checkpointsFile)),sha=x=>createHash('sha256').update(x).digest('hex');
const db=await mf.getD1Database('DB'),row=async who=>db.prepare('SELECT * FROM players WHERE owner=?').bind(who).first();
const mut=args=>priv?args:{...args,epoch};
const val=r=>{assert.equal(r.isError,false,JSON.stringify(r));return r.structuredContent};
const refuse=r=>r.isError===true||!!r.structuredContent?.error||r.structuredContent?.status==='refused';
let seq=0;
async function rpc(who,name,args={}){const r=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers:{'Content-Type':'application/json','oai-authenticated-user-id':who},body:JSON.stringify({jsonrpc:'2.0',id:++seq,method:'tools/call',params:{name,arguments:args}})});assert.equal(r.status,200);return(await r.json()).result;}
async function seed(who,c){await db.prepare('INSERT INTO players(owner,revision,card_json,checkpoint,checkpoint_sha256,last_job) VALUES(?,?,?,?,?,?)').bind(who,c.card.revision,JSON.stringify(c.card),c.checkpoint,c.sha,sha(who)).run();if(!priv)await db.prepare('INSERT INTO owner_incarnations(owner,epoch) VALUES(?,?)').bind(who,epoch).run();}
async function portable(who,c){const rr=await mf.dispatchFetch('http://localhost/save/import',{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':who,'x-aetherweave-epoch':'initial'},body:JSON.stringify({format:'aetherweave-save',version:1,revision:c.card.revision,checkpoint:c.checkpoint,checkpoint_sha256:c.sha})});return await rr.json();}
const world=r=>JSON.parse(JSON.parse(r.checkpoint).active).world;
try {
 for(const n of fs.readdirSync(migrations).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migrations+'/'+n,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 if(mode==='old'){
  for(const k of ['active','archive']){
   const who='old-'+k,c=checkpoints[k];await seed(who,c);const prior=await row(who);
   if(k==='active')assert(refuse(await rpc(who,'life_action_catalog')));
   if(!priv){const result=await portable(who+'-import',c);assert.equal(result.ok,false,JSON.stringify(result));assert.equal(await row(who+'-import'),null);}
   // Cache-only read can display a committed card; old writer must not advance active/paused state.
   const r=await rpc(who,'play_one_year',mut({revision:prior.revision,choice_id:'drift'}));assert.deepEqual(await row(who),prior);
   const pending=val(await rpc(who,'show_life_card')).pending;
   if(pending){const cancelled=val(await rpc(who,'cancel_pending',mut({job_id:pending.job_id,base_revision:prior.revision,confirmed:true})));assert.equal(cancelled.status,'cancelled');}
   assert.deepEqual(await row(who),prior);assert.equal(val(await rpc(who,'show_life_card')).pending,null);
   console.log('PASS old '+k+' exact checkpoint, no old writer advance, portable shared admission refusal where applicable, reservation cleared',priv?'private':'shared',r.structuredContent?.status??r.isError);
  }
 }else{
  // Same reading-bearing state is seeded to independently running new primary and combined pause.
  // Both must admit existing history and settle identical unrelated moves.
  const out={};
  for(const k of ['active','archive']){
   const who=mode+'-'+k,c=checkpoints[k];await seed(who,c);const prior=await row(who);
   assert.equal(val(await rpc(who,'show_life_card')).card.revision,prior.revision);
   assert.equal(val(await rpc(who,'life_action_catalog')).reading_hour_v1,undefined);
   if(!priv){const result=await portable(who+'-import',c);assert.equal(result.ok,true,JSON.stringify(result));assert.equal((await row(who+'-import')).checkpoint_sha256,c.sha);}
   const rev=prior.revision;
   if(k==='archive'){const resumed=val(await rpc(who,'resume_life',mut({revision:rev,slot:c.card.paused[0].slot})));assert.equal(resumed.card.revision,rev+1);}
   else {const rest={kind:'everyday',parameters:{actions:[{kind:'rest',subject:'',minutes:60,amount_cents:0}],budget_cents:0}};const q=val(await rpc(who,'preview_life_action',rest));const done=val(await rpc(who,'life_action_decide',mut({...rest,revision:rev,offer_digest:q.offer_digest})));assert.equal(done.card.revision,rev+1);}
   const next=await row(who);assert.equal(world(next).reading_hours_v1.length,1);
   const advanced=val(await rpc(who,'play_one_year',mut({revision:next.revision,choice_id:'drift'})));assert.equal(advanced.card.revision,next.revision+1);
   assert.deepEqual(world(await row(who)).reading_hours_v1,world(next).reading_hours_v1);
   out[k]={current:next.checkpoint_sha256,advanced:(await row(who)).checkpoint_sha256};
   console.log('PASS '+mode+' '+k+' restores and advances exact reading history, unrelated actions available',priv?'private':'shared');
  }
  if(mode==='pause'){
   const who='old-uncommitted-reading',fixture=f.discussed;await seed(who,fixture.base);const before=await row(who);const catalog=val(await rpc(who,'life_action_catalog'));assert.equal(catalog.reading_hour_v1,undefined);
   const args={...fixture.plan,revision:before.revision,offer_digest:fixture.quote.offer_digest};const id=sha('old-pending-read');
   await db.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES (?,?,?,?,?,'pending')").bind(who,id,before.revision,'life_action_decide',JSON.stringify(args)).run();
   assert.equal(val(await rpc(who,'retry_pending',mut({job_id:id}))).status,'refused');assert.deepEqual(await row(who),before);assert.equal(val(await rpc(who,'show_life_card')).pending,null);
   console.log('PASS combined pause refuses old pending reading proposal and preserves checkpoint',priv?'private':'shared');
  }
  fs.writeFileSync(outFile,JSON.stringify(out));
 }
}finally{await mf.dispose();}
