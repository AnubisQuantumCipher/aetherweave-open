import {Miniflare} from 'miniflare';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {epochArgs} from './test-epoch-helper.mjs';
const dir='build/worker';
const names=['index.js','dashboard.mjs','web.mjs','pilot-limits.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>p.endsWith('.wasm')||p.endsWith('.bin')).map(p=>'assets/'+p)];
const modules=names.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(dir+'/'+p)}));
if(process.env.AETHERWEAVE_TEST_PRIVATE_INDEX)modules.find(m=>m.path==='index.js').contents=fs.readFileSync(process.env.AETHERWEAVE_TEST_PRIVATE_INDEX);
const mf=new Miniflare({modules,compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
const owner='synthetic-living-choices-1';
let seq=0;
async function call(name,args={}){
 const a=process.env.AETHERWEAVE_TEST_PRIVATE_INDEX?args:await epochArgs(mf,owner,name,args);
 const r=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers:{'Content-Type':'application/json','oai-authenticated-user-id':owner},body:JSON.stringify({jsonrpc:'2.0',id:++seq,method:'tools/call',params:{name,arguments:a}})});
 return (await r.json()).result;
}
function ok(r){assert.equal(r.isError,false,JSON.stringify(r));assert.deepEqual(JSON.parse(r.content[0].text),r.structuredContent);return r.structuredContent;}
try {
 const db=await mf.getD1Database('DB');
 const migrations=process.env.AETHERWEAVE_TEST_PRIVATE_MIGRATIONS??'source';
 for(const f of fs.readdirSync(migrations).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migrations+'/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 const started=ok(await call('start_life',{seed:42}));
 const status=ok(await call('show_life_card'));
 assert.equal(status.card.revision,1);assert.deepEqual(status.card.choices,[]);assert.equal(status.card.next_year.shortlist_tool,'voice_plan');
 assert.deepEqual(started.card.choices,[]);
 const recap=ok(await call('recap_life'));assert.deepEqual(recap.options,[]);assert.equal(recap.next_year.all_plans_tool,'year_plan');
 const state=()=>db.prepare("SELECT * FROM players WHERE owner=?").bind(owner).first();
 const before=await state();
 const all=ok(await call('year_plan'));const healthy=ok(await call('voice_plan',{focus:'health'}));
 assert.equal(healthy.focus,'health');assert.equal(healthy.total_choices,all.choices.length);
 assert(healthy.choices.every(c=>all.choices.some(x=>JSON.stringify(x)===JSON.stringify(c))));
 const contacts=ok(await call('relationship_contacts')).contacts;
 const minor=contacts.find(c=>c.age<18);assert(minor);
 const scene=ok(await call('inspect_contact',{target_id:minor.id}));assert.equal(scene.age,minor.age);assert(scene.invitation_blocker);assert(scene.shared_goal_participant_blocker);
 assert.deepEqual(await state(),before);
 assert.equal((await call('voice_plan',{focus:'invented'})).isError,true);
 const choice=healthy.choices.find(c=>c.id==='health_focus');assert(choice);
 const result=ok(await call('play_planned_year',{revision:1,plan_id:choice.id}));
 assert.equal(result.card.year,status.card.year+1);assert.equal(result.revision,2);assert.equal(result.card.plan_receipt.plan_id,choice.id);assert.deepEqual(result.card.choices,[]);
 const committed=await state();assert.equal((await call('play_planned_year',{revision:1,plan_id:choice.id})).isError,true);
 const after=ok(await call('voice_plan',{focus:'relationships'}));assert.equal(after.revision,2);assert.deepEqual(await state(),committed);
 console.log('LIVING CHOICES PASS actual MCP: no classic menu, focused and complete offers, recorded contact ages, exact one-year commit, stale refusal and unchanged reads.');
} finally {await mf.dispose();}
