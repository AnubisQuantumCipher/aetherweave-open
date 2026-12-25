import {Miniflare} from 'miniflare';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const priv=!!process.env.AETHERWEAVE_TEST_PRIVATE_INDEX,dir='build/worker',migrations=process.env.AETHERWEAVE_TEST_PRIVATE_MIGRATIONS??'source';
const names=['index.js','dashboard.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...(!priv?['web.mjs','pilot-limits.mjs']:[]),...fs.readdirSync(dir+'/assets').filter(p=>/\.(wasm|bin)$/.test(p)).map(p=>'assets/'+p)];
const mf=new Miniflare({modules:names.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(p==='index.js'&&priv?process.env.AETHERWEAVE_TEST_PRIVATE_INDEX:dir+'/'+p)})),compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
const fixtures=JSON.parse(fs.readFileSync(process.argv[2]+'/death-fixtures.json','utf8')),sha=x=>createHash('sha256').update(x).digest('hex');
const db=await mf.getD1Database('DB'), row=who=>db.prepare('SELECT * FROM players WHERE owner=?').bind(who).first();
let seq=0,count=0,annual=0;const movements=new Map(fs.readFileSync(process.argv[2]+'/audit.jsonl','utf8').trim().split('\n').map(JSON.parse).filter(r=>r.movements).map(r=>[r.seed+'-'+r.posting_rev,r.movements]));
async function request(who,path,body,ep='initial'){
 const r=await mf.dispatchFetch('http://localhost/'+path,{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':who,'x-aetherweave-epoch':ep},body:JSON.stringify(body)});return r.json();
}
async function rpc(who,name,args={}){return(await request(who,'mcp',{jsonrpc:'2.0',id:++seq,method:'tools/call',params:{name,arguments:args}})).result;}
const ok=r=>{assert.equal(r.isError,false,JSON.stringify(r));return r.structuredContent;}
try{
 for(const n of fs.readdirSync(migrations).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migrations+'/'+n,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 assert.equal(fixtures.length,12);
 for(const f of fixtures){
  const who='synthetic-life-'+f.seed;let rev=f.death.rev,epoch='initial';assert.equal(sha(f.checkpoint),f.death.sha);
  const portable={format:'aetherweave-save',version:1,revision:rev,checkpoint:f.checkpoint,checkpoint_sha256:f.death.sha};
  if(priv)await db.prepare('INSERT INTO players(owner,revision,card_json,checkpoint,checkpoint_sha256,last_job) VALUES(?,?,?,?,?,?)').bind(who,rev,JSON.stringify(f.card),f.checkpoint,f.death.sha,sha(who)).run();
  else{const i=await request(who,'save/import',portable);assert.equal(i.ok,true,JSON.stringify(i));epoch=i.result.epoch;assert.deepEqual((await request(who,'save/export',{revision:rev},epoch)).result,portable);}
  assert.equal((await row(who)).checkpoint,f.checkpoint);const c=ok(await rpc(who,'show_life_card')).card;assert.equal(c.stage,'ended');assert.equal(c.revision,rev);
  if(process.argv[3]==='read-only'){const before=await row(who),read=ok(await rpc(who,'chronicle_summary',{view:'life'}));assert.equal(read.revision,rev);assert.deepEqual(await row(who),before);console.log('PASS private actual Chronicle reader exact founder '+f.seed);continue;}
  for(const step of f.steps){
   const name=step.action,params={revision:rev,...(name==='continue_as_heir'?{heir_id:step.actor}:{choice_id:step.choice}),...(!priv?{epoch}:{})};
   const x=ok(await rpc(who,name,params));assert.equal(x.status,'completed',JSON.stringify(x));assert.equal(x.revision,rev+1);assert.equal(x.checkpoint_sha256,step.sha);const saved=await row(who);assert.equal(saved.checkpoint_sha256,step.sha);assert.equal(sha(saved.checkpoint),step.sha);
   if(['play_one_year','play_planned_year'].includes(name)){const m=movements.get(f.seed+'-'+step.rev);assert(m);assert.deepEqual(x.card.year_summary.finances.movements_v1,m);assert.deepEqual(JSON.parse(saved.card_json).year_summary.finances.movements_v1,m);annual++;}
   const dup=await rpc(who,name,params);assert.equal(dup.isError,true);assert.deepEqual(await row(who),saved);
   if(!priv){const out=await request(who,'save/export',{revision:rev+1},epoch);assert.equal(out.result.checkpoint_sha256,step.sha);}
   rev++;count++;
  }
  console.log('PASS founder '+f.seed+' archived '+f.death.rev+' and '+f.steps.length+' successor steps byte-exact, duplicate refused',priv?'private':'shared');
 }
 if(process.argv[3]==='read-only'){assert.equal(count,0);console.log('PASS all 12 independent private Chronicle reads');}else{assert.equal(count,38);assert.equal(annual,24);console.log('PASS exact 24 successor annual movement receipts and stored results');console.log('PASS all 12 founder recoveries and 38 successor steps '+(priv?'private':'shared'));}
}finally{await mf.dispose();}
