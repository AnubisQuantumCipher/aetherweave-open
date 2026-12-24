import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import {epochFor,omitEpoch} from './test-epoch-helper.mjs';
const {Miniflare}=await import(process.env.MINIFLARE_MODULE??'miniflare');
const dir=process.env.WORKER_DIR??'build/worker';
const files=['index.js','dashboard.mjs','web.mjs','pilot-limits.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>p.endsWith('.wasm')||p.endsWith('.bin')).map(p=>'assets/'+p)];
const mf=new Miniflare({modules:files.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(path.join(dir,p))})),compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB'],bindings:{AETHERWEAVE_MCP_READ_ONLY:'1'}});
const owner='synthetic-independent-review',other='synthetic-review-other',base='http://localhost';
async function rpc(name,args={},who=owner){const r=await mf.dispatchFetch(base+'/mcp',{method:'POST',headers:{'Content-Type':'application/json','oai-authenticated-user-id':who},body:JSON.stringify({jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}})});const b=await r.json();return b.result;}
function value(r){assert.equal(r.isError,false,JSON.stringify(r));return r.structuredContent;}
async function web(name,args,who=owner,origin=base){const r=await mf.dispatchFetch(base+'/play',{method:'POST',headers:{'Content-Type':'application/json','Origin':origin,'oai-authenticated-user-id':who},body:JSON.stringify({name,args})});return {status:r.status,...await r.json()};}
async function save(op,body,epoch,who=owner){const r=await mf.dispatchFetch(base+'/save/'+op,{method:'POST',headers:{'Content-Type':'application/json','Origin':base,'oai-authenticated-user-id':who,'X-AetherWeave-Epoch':epoch},body:JSON.stringify(body)});return {status:r.status,...await r.json()};}
try {
 const db=await mf.getD1Database('DB');for(const f of ['0000_players.sql','0001_pilot_limits.sql','0002_owner_incarnations.sql'])for(const q of fs.readFileSync('source/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 const list=await (await mf.dispatchFetch(base+'/mcp',{method:'POST',body:JSON.stringify({jsonrpc:'2.0',id:2,method:'tools/list'})})).json();
 assert.ok(list.result.tools.every(t=>t.annotations.readOnlyHint===true));
 assert.ok(list.result.tools.some(t=>t.name==='recorded_event_evidence'));
 assert.ok(list.result.tools.some(t=>t.name==='npc_agency_status'));
 assert.equal(value(await rpc('show_life_card')).mcp_write_policy,'browser_review_only');
 const names=['start_life','new_life','resume_life','play_one_year','play_planned_year','continue_as_heir','choose_legacy','answer_family_offer','relationship_interact','shared_ambition_propose','shared_ambition_decide','relationship_journey_decide','npc_agency_enable','living_moment_decide','life_action_decide','configure_ambient','collect_ambient','cancel_pending','retry_pending','save/import','restore','erase','reset','reset_life','step_year','fast_forward','submit_action','author_event','runner_commit','continue_as_child'];
 for(const name of names)assert.equal((await rpc(name,{epoch:'initial',revision:1,confirmed:true})).isError,true,name);
 assert.equal(value(await rpc('show_life_card')).card.stage,'start');assert.equal((await db.prepare('SELECT COUNT(*) n FROM jobs WHERE owner=?').bind(owner).first()).n,0);
 assert.equal((await web('start_life',{seed:1,epoch:'initial'},owner,'https://foreign.invalid')).status,403);
 let st=await web('start_life',{seed:1,epoch:'initial'});assert.equal(st.ok,true,JSON.stringify(st));const epoch=st.result.epoch;
 let c=st.result.card;
 for(let i=0;i<13;i++){const turn=await web('play_one_year',{epoch,revision:c.revision,choice_id:'drift'});assert.equal(turn.ok,true,JSON.stringify(turn));c=turn.result.card;}
 assert.equal(c.year,2013);
 const status=value(await rpc('npc_agency_status'));assert.equal(status.can_enable,true);assert.equal(status.enabled,false);
 const before=await db.prepare('SELECT checkpoint,revision FROM players WHERE owner=?').bind(owner).first();
 const activate={epoch,revision:c.revision};
 assert.equal((await rpc('npc_agency_enable',activate)).isError,true);
 const activated=await web('npc_agency_enable',activate);assert.equal(activated.ok,true,JSON.stringify(activated));c=activated.result.card;assert.equal(c.year,2013);
 const after=await db.prepare('SELECT checkpoint,revision FROM players WHERE owner=?').bind(owner).first();
 assert.equal(after.revision,before.revision+1);
 assert.equal((await web('npc_agency_enable',activate)).ok,false);
 const a=value(await rpc('npc_agency_status'));assert.equal(a.enabled,true);assert.ok(a.goals.length>0&&a.goals.length<=4);
 // Get exact causal evidence using actual committed event identity, not narration.
 const world=JSON.parse(JSON.parse(after.checkpoint).active).world;const goal=a.goals[0];
 const ev=world.event_log[goal.activation_event_index];
 const args={epoch,revision:c.revision,protagonist_id:world.protagonist_id,event_index:goal.activation_event_index,event_year:ev.year,expected_title:ev.title,actor_id:goal.actor_id,participant_id:goal.actor_id};
 assert.equal(value(await rpc('recorded_event_evidence',args)).status,'recorded_fields_match');
 for(const override of [{epoch:'initial'},{revision:c.revision-1},{protagonist_id:goal.actor_id},{event_index:20000},{event_year:ev.year+1},{expected_title:'invented event'},{actor_id:world.protagonist_id},{participant_id:'not-a-character'}])assert.equal((await rpc('recorded_event_evidence',{...args,...override})).isError,true,JSON.stringify(override));
 assert.equal((await rpc('recorded_event_evidence',args,other)).isError,true);
 assert.deepEqual(await db.prepare('SELECT checkpoint,revision FROM players WHERE owner=?').bind(owner).first(),after);
 for(let i=0;i<3;i++){const turn=await web('play_one_year',{epoch,revision:c.revision,choice_id:'drift'});assert.equal(turn.ok,true,JSON.stringify(turn));c=turn.result.card;}
 const complete=value(await rpc('npc_agency_status'));assert.ok(complete.goals.every(g=>g.initiatives.length>0));
 const final=await db.prepare('SELECT checkpoint,revision FROM players WHERE owner=?').bind(owner).first();
 const exported=await save('export',{revision:c.revision},epoch);assert.equal(exported.ok,true,JSON.stringify(exported));
 const erased=await save('erase',{revision:c.revision,confirmation:'ERASE MY WORLD'},epoch);assert.equal(erased.ok,true,JSON.stringify(erased));
 const restored=await save('import',omitEpoch(exported.result),erased.result.epoch);assert.equal(restored.ok,true,JSON.stringify(restored));
 assert.notEqual(restored.result.epoch,epoch);
 assert.equal((await rpc('recorded_event_evidence',args)).isError,true);
 assert.equal((await web('play_one_year',{revision:c.revision,epoch,choice_id:'drift'})).ok,false);
 assert.deepEqual(await db.prepare('SELECT checkpoint,revision FROM players WHERE owner=?').bind(owner).first(),final);
 console.log('PASS strict MCP mutation/reset alias refusal, browser route, independent NPC activation and annual initiative, actual event grounding and exact recovery with stale epoch refusal');
} finally {await mf.dispose();}
