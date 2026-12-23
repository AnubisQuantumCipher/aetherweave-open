import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import {epochFor,omitEpoch} from './test-epoch-helper.mjs';
const {Miniflare}=await import(process.env.MINIFLARE_MODULE??'miniflare');
const dir=process.env.WORKER_DIR??'build/worker';
const files=['index.js','dashboard.mjs','web.mjs','pilot-limits.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>p.endsWith('.wasm')||p.endsWith('.bin')).map(p=>'assets/'+p)];
import os from 'node:os';
import {inflateSync} from 'node:zlib';
import {createHash} from 'node:crypto';
const persistence=fs.mkdtempSync(path.join(os.tmpdir(),'enduring-test-'));
const boot=()=>new Miniflare({d1Persist:persistence,modules:files.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(path.join(dir,p))})),compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB'],bindings:{AETHERWEAVE_MCP_READ_ONLY:'1'}});
let mf=boot();
const owner='synthetic-independent-review',other='synthetic-review-other',base='http://localhost';
async function rpc(name,args={},who=owner){const r=await mf.dispatchFetch(base+'/mcp',{method:'POST',headers:{'Content-Type':'application/json','oai-authenticated-user-id':who},body:JSON.stringify({jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}})});const b=await r.json();return b.result;}
function value(r){assert.equal(r.isError,false,JSON.stringify(r));return r.structuredContent;}
async function web(name,args,who=owner,origin=base){const r=await mf.dispatchFetch(base+'/play',{method:'POST',headers:{'Content-Type':'application/json','Origin':origin,'oai-authenticated-user-id':who},body:JSON.stringify({name,args})});return {status:r.status,...await r.json()};}
async function save(op,body,epoch,who=owner){const r=await mf.dispatchFetch(base+'/save/'+op,{method:'POST',headers:{'Content-Type':'application/json','Origin':base,'oai-authenticated-user-id':who,'X-AetherWeave-Epoch':epoch},body:JSON.stringify(body)});return {status:r.status,...await r.json()};}
try {
 const db=await mf.getD1Database('DB');for(const f of ['0000_players.sql','0001_pilot_limits.sql','0002_owner_incarnations.sql'])for(const q of fs.readFileSync('source/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 const fixture=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
 let c=(await save('import',fixture,'initial')).result.card;
 let epoch=c.epoch,successions=0,years=0;
 const move=async(name,args)=>{
  const r=await web(name,{...args,revision:c.revision,epoch});
  assert.equal(r.result?.status,'completed',JSON.stringify(r).slice(0,300));
  c=r.result.card;
 };
 for(let i=0;i<100;i++){
  if(c.revision===1000){
   const r=await Promise.all([1,2].map(()=>save('renew',{revision:1000,confirmation:'RENEW'},epoch)));
   assert.equal(r.filter(x=>x.ok).length,1,JSON.stringify(r).slice(0,400));
   c=r.find(x=>x.ok).result.card;
   assert.notEqual(c.epoch,epoch);
   assert.equal((await web('play_one_year',{revision:c.revision,choice_id:'drift',epoch})).ok,false);
   epoch=c.epoch;
  }
  if(c.stage==='ended'){
   const heir_id='g'+(successions+1);
   assert.ok(c.heirs.some(x=>x.id===heir_id),JSON.stringify(c.heirs));
   await move('continue_as_heir',{heir_id});successions++;
   console.log('handoff',successions,c.year,c.name);
  }else if(c.stage==='legacy'){
   await move('choose_legacy',{choice_id:'keep'});
   if(successions===10)break;
  }else{await move('play_one_year',{choice_id:'drift'});years++;}
 }
 assert.equal(successions,10);
 const view=value(await rpc('show_life_card'));
 console.log('annual turns',years,'expanded',view.capacity.expanded_bytes,'stored',view.capacity.raw_checkpoint.used_bytes);
 assert.ok(view.capacity.expanded_bytes>1100000);
 const saved=omitEpoch((await save('export',{revision:c.revision},epoch)).result);
 console.log('Restarting persisted Worker');const previous=mf;mf=null;await previous.dispose();mf=boot();await mf.ready;console.log('Worker restarted');
 assert.deepEqual(omitEpoch((await save('export',{revision:c.revision},epoch)).result),saved);
 const archive=JSON.parse(saved.checkpoint);
 const raw=Buffer.concat(archive.pages.map(([offset,digest,payload])=>{
  const chunk=inflateSync(Buffer.from(payload,'base64'));
  assert.equal(createHash('sha256').update(chunk).digest('hex'),digest);
  return chunk;
 }));
 const world=JSON.parse(JSON.parse(raw.toString()).active).world;
 const prefix=JSON.parse(JSON.parse(fixture.checkpoint).active).world.event_log;
 assert.deepEqual(world.event_log.slice(0,prefix.length),prefix);
 assert.equal(world.event_log.filter(e=>e.origin==='rule:fixture').length,prefix.length);
 for(let i=0;i<10;i++)assert.equal(world.characters['g'+i].death_year,2000+i);
 const bad=structuredClone(archive);bad.pages.reverse();
 const corrupted=JSON.stringify(bad);
 const rejected=await save('import',{...saved,checkpoint:corrupted,checkpoint_sha256:createHash('sha256').update(corrupted).digest('hex')},'initial',other);
 assert.equal(rejected.ok,false);
 const restored=await save('import',saved,'initial',other);
 assert.ok(restored.ok,restored.error);
 assert.deepEqual(omitEpoch((await save('export',{revision:c.revision},restored.result.epoch,other)).result),saved);
 const evidence={revision:c.revision,epoch,protagonist_id:'g10',event_index:0,event_year:1999,expected_title:'Fixture 0'};
 value(await rpc('recorded_event_evidence',evidence));
 const historic=world.event_log[prefix.length];
 value(await rpc('recorded_event_evidence',{...evidence,event_index:prefix.length,event_year:historic.year,expected_title:historic.title.slice(0,120)}));
 assert.ok((await rpc('recorded_event_evidence',{...evidence,event_year:2001})).isError);
 assert.equal(value(await rpc('read_life_history',{year:1999})).events.length,6);
 const twin=await web('play_one_year',{revision:c.revision,choice_id:'drift',epoch:restored.result.epoch},other);
 await move('play_one_year',{choice_id:'drift'});
 assert.equal(twin.result.status,'completed');
 assert.deepEqual(omitEpoch((await save('export',{revision:c.revision},epoch)).result),omitEpoch((await save('export',{revision:c.revision},restored.result.epoch,other)).result));
 console.log('PASS ten synthetic handoffs, exact restore, historic evidence, identical next turn');
}finally{if(mf)await mf.dispose();fs.rmSync(persistence,{recursive:true,force:true});}
