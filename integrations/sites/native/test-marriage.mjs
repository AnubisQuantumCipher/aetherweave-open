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
const persistence=fs.mkdtempSync(path.join(os.tmpdir(),'union-test-'));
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
 const epoch=c.epoch;
 const move=async(name,args)=>{
  const r=await web(name,{...args,revision:c.revision,epoch});
  assert.equal(r.result?.status,'completed',JSON.stringify(r).slice(0,300));
  c=r.result.card;
 };
 const args={kind:"everyday",parameters:{actions:[
  {kind:"buy_title",subject:"port",minutes:90,amount_cents:0,day:50},
  {kind:"move_home",subject:"port",minutes:120,amount_cents:0},
  {kind:"wedding",subject:"n",minutes:60,amount_cents:0},
  {kind:"share_home",subject:"n",minutes:60,amount_cents:0}],budget_cents:3040000}};
 const preview=value(await rpc("preview_life_action",args));
 assert.equal(preview.outcomes[2].response,"accept");
 assert.equal(preview.outcomes[3].response,"accept");
 assert.equal((await rpc("life_action_decide",{...args,revision:c.revision,epoch,offer_digest:preview.offer_digest})).isError,true);
 await move("life_action_decide",{...args,offer_digest:preview.offer_digest});
 assert.equal(c.relationship_journey.stage,"married");
 assert.equal(c.household.housemate_id,"n");
 const choose=async(kind,subject,minutes=60)=>{
  const req={kind:"everyday",parameters:{actions:[{kind,subject,minutes,amount_cents:0}],budget_cents:0}};
  const prior=c.revision, quote=value(await rpc("preview_life_action",req));
  await move("life_action_decide",{...req,offer_digest:quote.offer_digest});
  assert.equal(c.revision,prior+1);
  return quote.outcomes[0];
 };
 await choose("set_intention","family");
 assert.equal(value(await rpc("voice_plan")).personal_life_threads[0].domain,"family");
 assert.equal((await choose("household_work","n")).response,"accept");
 assert.equal((await choose("family_talk","n")).impacts.family_interest,1);
 assert.equal((await choose("pregnancy_partner","n")).impacts.pregnancy,1);
 assert.equal(value(await rpc("voice_plan")).family_plan_records[0].status,"pregnant");
 await move("play_one_year",{choice_id:"drift"});
 assert.equal(value(await rpc("voice_plan")).family_plan_records[0].status,"pregnant");
 await move("play_one_year",{choice_id:"drift"});
 const born=value(await rpc("voice_plan")).family_plan_records[0];
 assert.equal(born.status,"birth");
 assert(born.child_id);
 await choose("parent_time",born.child_id);
 console.log("PASS explicit family planning, pregnancy, confirmed years, actual child and parental activity through native Worker");

 assert.equal(c.relationship_journey.stage,"married");
 const saved=omitEpoch((await save("export",{revision:c.revision},epoch)).result);
 await mf.dispose();mf=boot();await mf.ready;
 const reopened=value(await rpc("show_life_card"));
 assert.equal(reopened.card.household.spouse_id,"n");
 assert.equal(value(await rpc("family_tree")).household.housemate_id,"n");
 assert.equal(value(await rpc("voice_plan")).family_plan_records[0].child_id,born.child_id);
 assert.equal(value(await rpc("chronicle_summary",{view:"threads"})).relationship_journey.status,"married");
 const restored=await save("import",saved,"initial",other);
 assert.equal(restored.result.card.relationship_journey.stage,"married");
 const withdraw={step:"withdraw",target_id:"n"};
 const divorce=value(await rpc("preview_relationship_journey",withdraw));
 assert.equal(divorce.divorce,true);
 await move("relationship_journey_decide",{...withdraw,offer_digest:divorce.offer_digest});
 assert.equal(c.relationship_journey.stage,"divorced");
 assert.equal(c.household.spouse_id,null);
 assert.equal(c.household.housemate_id,null);
 assert.equal(c.household.occupied_studio,"port");
 assert.equal(value(await rpc("show_life_card",{},other)).card.relationship_journey.stage,"married");
 console.log("PASS engaged fixture, strict MCP refusal, web title + wedding + household, annual, restart, export/restore, divorce and isolation");
}finally{if(mf)await mf.dispose();fs.rmSync(persistence,{recursive:true,force:true});}
