/* Real native engine + persistent local D1, synthetic owners only.
 * This is an API lifecycle test, not a real ChatGPT sign-in or human UX test. */
import {Miniflare} from 'miniflare';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
const dir='build/worker';
const names=['index.js','dashboard.mjs','web.mjs','pilot-limits.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>p.endsWith('.wasm')||p.endsWith('.bin')).map(p=>'assets/'+p)];
const modules=names.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(dir+'/'+p)}));
const persistence=fs.mkdtempSync(path.join(os.tmpdir(),'aether-guide-test-'));
const owner='synthetic-guided-restart';
let mf;
async function boot() {
  mf=new Miniflare({modules,compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB'],d1Persist:persistence});
}
async function web(name,args={},identity=owner) {
  const resp=await mf.dispatchFetch('http://localhost/play',{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':identity},body:JSON.stringify({name,args})});
  const result=await resp.json();
  assert.equal(resp.status,200,JSON.stringify(result));assert.equal(result.ok,true);
  return result.result;
}
async function checkpoint(revision) {
  const resp=await mf.dispatchFetch('http://localhost/save/export',{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':owner},body:JSON.stringify({revision})});
  const result=await resp.json();assert.equal(resp.status,200,JSON.stringify(result));return result.result;
}
try {
  await boot();
  const db=await mf.getD1Database('DB');
  for(const f of ['0000_players.sql','0001_pilot_limits.sql'])for(const q of fs.readFileSync('source/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
  const start=Date.now();
  assert.equal((await web('show_life_card')).card.stage,'start');
  const fresh=await web('start_life',{seed:42});
  const firstGuide=await web('year_plan');
  assert.equal(firstGuide.guide.phase,'first_year');assert.equal(firstGuide.guide.recommended_choice_ids.length,3);
  const before=await checkpoint(fresh.revision);
  assert.deepEqual(await web('year_plan'),firstGuide);
  assert.deepEqual(await checkpoint(fresh.revision),before);
  const bond=firstGuide.guide.recommended_choice_ids.find(id=>id.startsWith('bond:'));
  assert.ok(bond);
  const made=await web('play_planned_year',{revision:fresh.revision,plan_id:bond});
  assert.equal(made.revision,fresh.revision+1);assert.equal(made.card.year,fresh.card.year+1);
  const returned=await web('year_plan');
  assert.equal(returned.guide.phase,'returning');
  assert.deepEqual(returned.guide.recent_evidence,made.card.plan_receipt.path_evidence);
  assert.equal(returned.guide.memory_lead.target_id,bond.slice(5));
  const remembered=await web('relationship_scene',{target_id:returned.guide.memory_lead.target_id});
  assert.equal(remembered.revision,made.revision);
  const committed=await checkpoint(made.revision);
  console.log('Synthetic first-session API milliseconds:',Date.now()-start);
  await mf.dispose();mf=null;
  const restart=Date.now();await boot();
  assert.deepEqual((await web('show_life_card')).card,made.card);
  assert.deepEqual(await web('year_plan'),returned);
  assert.deepEqual(await checkpoint(made.revision),committed);
  assert.equal((await web('show_life_card',{},'synthetic-independent')).card.stage,'start');
  const secondChoice=returned.guide.recommended_choice_ids.find(id=>id!==bond)??returned.guide.recommended_choice_ids[0];
  const next=await web('play_planned_year',{revision:made.revision,plan_id:secondChoice});
  assert.equal(next.revision,made.revision+1);assert.equal(next.card.year,made.card.year+1);
  console.log('Synthetic restart, read, continue API milliseconds:',Date.now()-restart);
  console.log('GUIDED RESTART PASS: two explicit years; evidence and checkpoint survive a new Worker; second owner starts empty.');
} finally {
  if(mf)await mf.dispose();
  fs.rmSync(persistence,{recursive:true,force:true});
}
