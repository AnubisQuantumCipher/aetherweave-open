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
const readPlan={kind:'everyday',parameters:{actions:[{kind:'reading_hour_v1',subject:'reading',minutes:60,amount_cents:0}],budget_cents:0}};
const portable=(cp,revision)=>({format:'aetherweave-save',version:1,revision,checkpoint:cp,checkpoint_sha256:sha(cp)});
async function backup(owner,action,body,ep){const r=await mf.dispatchFetch('http://localhost/save/'+action,{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':owner,'x-aetherweave-epoch':ep},body:JSON.stringify(body)});return await r.json();}
try{
 const migrations=process.env.AETHERWEAVE_TEST_PRIVATE_MIGRATIONS??'source';
 for(const n of fs.readdirSync(migrations).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migrations+'/'+n,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 const who='reading-full';await seed(who,f);const before=await row(who),w=world(before);assert.equal(w.reading_hours_v1.length,64);
 const cat=val(await rpc(who,'life_action_catalog'));assert.equal(cat.reading_hour_v1,undefined);assert(refuse(await rpc(who,'preview_life_action',readPlan)));assert.deepEqual(await row(who),before);
 const rest={kind:'everyday',parameters:{actions:[{kind:'rest',subject:'',minutes:60,amount_cents:0}],budget_cents:0}};
 const q=val(await rpc(who,'preview_life_action',rest));const done=val(await rpc(who,'life_action_decide',mut({...rest,revision:before.revision,offer_digest:q.offer_digest})));assert.equal(done.card.revision,before.revision+1);const after=await row(who);assert.deepEqual(world(after).reading_hours_v1,w.reading_hours_v1);
 if(!priv){
  const max=JSON.parse(f.checkpoint),a=JSON.parse(max.active);a.revision=1000;max.active=JSON.stringify(a);const cp=JSON.stringify(max),rwho='reading-renew';
  await seed(rwho,{card:{...f.card,revision:1000},checkpoint:cp,sha:sha(cp)});const prior=await row(rwho);
  const renewed=await backup(rwho,'renew',{revision:1000,confirmation:'RENEW'},epoch);assert.equal(renewed.ok,true,JSON.stringify(renewed));assert.equal(renewed.result.revision,1);assert.notEqual(renewed.result.epoch,epoch);
  const now=await row(rwho);assert.equal(now.checkpoint_sha256,sha(now.checkpoint));fs.writeFileSync(process.argv[3],now.checkpoint);
  const stale=await rpc(rwho,'play_one_year',{revision:1,epoch,choice_id:'drift'});assert(refuse(stale));assert.deepEqual(await row(rwho),now);
  console.log('PASS reading-bearing epoch renewal; stale epoch refused; wrote exact packed receipt for independent decode');
  // Legitimate JSON padding tests the raw transport boundary, not density of a natural lifetime.
  for(const n of [1099999,1100000,1100001]){
   const cp=f.checkpoint+' '.repeat(n-Buffer.byteLength(f.checkpoint,'utf8')),body=portable(cp,f.card.revision),owner='reading-raw-'+n;
   assert.equal(Buffer.byteLength(cp,'utf8'),n);const r=await backup(owner,'import',body,'initial');
   if(n>1100000){assert.equal(r.ok,false);assert.equal(await row(owner),null);}
   else{assert.equal(r.ok,true,JSON.stringify(r));const old=await row(owner);assert.equal(old.checkpoint_sha256,body.checkpoint_sha256);const c=val(await rpc(owner,'show_life_card'));const exported=await backup(owner,'export',{revision:f.card.revision},c.epoch);assert.equal(exported.ok,true);assert.equal(exported.result.checkpoint,cp);assert.deepEqual(await row(owner),old);}
  }
 }
 console.log('PASS 64-record cap, exact history, unrelated rest, shared raw wire boundaries where applicable',priv?'private':'shared');
}finally{await mf.dispose();}
