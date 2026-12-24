import {epochFor,epochArgs,omitEpoch} from './test-epoch-helper.mjs';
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
  args=await epochArgs(mf,identity,name,args);
  const resp=await mf.dispatchFetch('http://localhost/play',{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':identity},body:JSON.stringify({name,args})});
  const result=await resp.json();
  assert.equal(resp.status,200,JSON.stringify(result));assert.equal(result.ok,true);
  return omitEpoch(result.result);
}
let rpcId=0;
async function mcpRaw(name,args={},identity=owner) {
  args=await epochArgs(mf,identity,name,args);
  const response=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers:{'Content-Type':'application/json',...(identity?{'oai-authenticated-user-id':identity}:{})},body:JSON.stringify({jsonrpc:'2.0',id:++rpcId,method:'tools/call',params:{name,arguments:args}})});
  return {status:response.status,body:await response.json()};
}
async function mcp(name,args={},identity=owner) {
  const r=await mcpRaw(name,args,identity);assert.equal(r.status,200);assert.equal(r.body.result.isError,false,JSON.stringify(r.body));return omitEpoch(r.body.result.structuredContent);
}
async function denied(name,args,identity=owner) {
  const r=await mcpRaw(name,args,identity);assert.ok(r.status>=400||r.body.result?.isError===true,JSON.stringify(r.body));
}
async function checkpoint(revision) {
  const resp=await mf.dispatchFetch('http://localhost/save/export',{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':owner,'X-AetherWeave-Epoch':await epochFor(mf,owner)},body:JSON.stringify({revision})});
  const result=await resp.json();assert.equal(resp.status,200,JSON.stringify(result));return omitEpoch(result.result);
}
try {
  await boot();
  const db=await mf.getD1Database('DB');
  for(const f of ['0000_players.sql','0001_pilot_limits.sql','0002_owner_incarnations.sql'])for(const q of fs.readFileSync('source/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
  const start=Date.now();
  assert.equal((await web('show_life_card')).card.stage,'start');
  const fresh=await web('start_life',{seed:42});
  const firstGuide=await web('year_plan');
  assert.equal(firstGuide.guide.phase,'first_year');assert.equal(firstGuide.guide.recommended_choice_ids.length,3);
  const before=await checkpoint(fresh.revision);
  assert.deepEqual(await web('year_plan'),firstGuide);
  assert.deepEqual(await checkpoint(fresh.revision),before);
  const offered=await mcp('voice_plan');
  assert.equal(offered.revision,fresh.revision);assert.equal(offered.year,fresh.card.year);assert.ok(offered.read_only);
  assert.deepEqual(offered.choices.map(c=>c.id),firstGuide.guide.recommended_choice_ids);
  assert.deepEqual(await web('voice_plan'),offered);
  const chosen=offered.choices[0].id;
  assert.equal((await mcp('voice_plan',{plan_id:chosen})).selected.id,chosen);
  await denied('voice_plan',{plan_id:'made-up-plan'});
  await denied('voice_plan',{},null);
  assert.equal((await mcp('life_recap',{opt_in:false})).status,'opt_in_required');
  const briefing=await mcp('life_recap',{opt_in:true});
  assert.equal(briefing.revision,fresh.revision);assert.deepEqual(await web('life_recap',{opt_in:true}),briefing);
  if(!briefing.has_more){
    const quiet=await mcp('life_recap',{opt_in:true,cursor:briefing.next_cursor});
    assert.equal(quiet.new_events,false);assert.deepEqual(quiet.upcoming_commitments,briefing.upcoming_commitments);
  }
  const journal=await mcp('life_journal',{limit:1});assert.equal(journal.format,'aetherweave-life-journal-v1');
  assert.deepEqual(await web('life_journal',{limit:1}),journal);
  await denied('life_journal',{cursor:'garbage'});
  const contact=(await mcp('relationship_contacts')).contacts[0];
  const contactView=await mcp('inspect_contact',{target_id:contact.id});
  assert.equal(contactView.revision,fresh.revision);assert.ok(contactView.read_only);
  assert.deepEqual(await web('inspect_contact',{target_id:contact.id}),contactView);
  await denied('inspect_contact',{target_id:contact.id},'synthetic-independent');
  await denied('inspect_contact',{target_id:contact.id,memory_year:4999});
  assert.deepEqual(await checkpoint(fresh.revision),before);
  console.log('DOT READS PASS: MCP and browser identical; declined recap, invalid contact, plan and cursor, unchanged exact checkpoint.');
  const bond=firstGuide.guide.recommended_choice_ids.find(id=>id.startsWith('bond:'));
  assert.ok(bond);
  const made=await mcp('play_planned_year',{revision:fresh.revision,plan_id:bond});
  assert.equal(made.revision,fresh.revision+1);assert.equal(made.card.year,fresh.card.year+1);
  await denied('play_planned_year',{revision:fresh.revision,plan_id:bond});
  if(journal.next_cursor)await denied('life_journal',{cursor:journal.next_cursor});
  const subsequent=await mcp('life_recap',{opt_in:true,cursor:briefing.next_cursor});
  assert.equal(subsequent.revision,made.revision);
  const returned=await web('year_plan');
  assert.equal(returned.guide.phase,'returning');
  assert.deepEqual(returned.guide.recent_evidence,made.card.plan_receipt.path_evidence);
  assert.equal(returned.guide.memory_lead.target_id,bond.slice(5));
  const remembered=await web('inspect_contact',{target_id:returned.guide.memory_lead.target_id,memory_year:returned.guide.memory_lead.year});
  assert.equal(remembered.revision,made.revision);
  const committed=await checkpoint(made.revision);
  console.log('Synthetic first-session API milliseconds:',Date.now()-start);
  await mf.dispose();mf=null;
  const restart=Date.now();await boot();
  const rawReload=(await web('show_life_card')).card;const {next_year,...projection}=made.card;assert.equal(next_year.commit_tool,'play_planned_year');assert.deepEqual(rawReload,{...projection,choices:rawReload.choices});
  assert.deepEqual(await web('year_plan'),returned);
  assert.deepEqual(await checkpoint(made.revision),committed);
  const journalReload=await mcp('life_journal',{limit:1});
  assert.equal(journalReload.revision,made.revision);
  assert.deepEqual(await web('life_journal',{limit:1}),journalReload);
  const restored=await mf.dispatchFetch('http://localhost/save/import',{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':'synthetic-restored','X-AetherWeave-Epoch':await epochFor(mf,'synthetic-restored')},body:JSON.stringify(committed)});
  assert.equal(restored.status,200,await restored.clone().text());
  assert.deepEqual(await mcp('life_journal',{limit:1},'synthetic-restored'),journalReload);
  assert.deepEqual(await mcp('voice_plan',{},'synthetic-restored'),await mcp('voice_plan'));
  assert.deepEqual(await checkpoint(made.revision),committed);
  console.log('DOT CONTINUITY PASS: exact journal and voice plan after restart and restore; source unchanged.');
  assert.equal((await web('show_life_card',{},'synthetic-independent')).card.stage,'start');
  await mcp('start_life',{seed:85721},'synthetic-independent');
  if(journalReload.next_cursor)await denied('life_journal',{cursor:journalReload.next_cursor},'synthetic-independent');
  await denied('life_recap',{opt_in:true,cursor:briefing.next_cursor},'synthetic-independent');
  assert.equal((await mcp('show_life_card',{},'synthetic-independent')).card.revision,1);
  const secondChoice=returned.guide.recommended_choice_ids.find(id=>id!==bond)??returned.guide.recommended_choice_ids[0];
  const next=await web('play_planned_year',{revision:made.revision,plan_id:secondChoice});
  assert.equal(next.revision,made.revision+1);assert.equal(next.card.year,made.card.year+1);
  console.log('Synthetic restart, read, continue API milliseconds:',Date.now()-restart);
  console.log('GUIDED RESTART PASS: two explicit years; evidence and checkpoint survive a new Worker; second owner starts empty, foreign-life cursors refused.');
} finally {
  if(mf)await mf.dispose();
  fs.rmSync(persistence,{recursive:true,force:true});
}
