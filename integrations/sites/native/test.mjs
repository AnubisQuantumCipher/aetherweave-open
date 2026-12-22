import {Miniflare} from 'miniflare';import fs from 'node:fs';import assert from 'node:assert/strict';import crypto from 'node:crypto';
const dir='build/worker';const names=['index.js','dashboard.mjs','web.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>p.endsWith('.wasm')||p.endsWith('.bin')).map(p=>'assets/'+p)];
const modules=names.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(dir+'/'+p)}));
const mf=new Miniflare({modules,compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
let rpcId=0;
async function call(n,a={},owner='synthetic-owner-A'){const headers={'Content-Type':'application/json'};if(owner)headers['oai-authenticated-user-id']=owner;const r=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers,body:JSON.stringify({jsonrpc:'2.0',id:++rpcId,method:'tools/call',params:{name:n,arguments:a}})});return {http:r.status,json:await r.json()}}
function ok(r){assert.equal(r.http,200);assert.equal(r.json.result.isError,false,JSON.stringify(r.json));return r.json.result.structuredContent}
function denied(r){assert.ok(r.http>=400||r.json.result?.isError===true)}
try{const db=await mf.getD1Database('DB');for(const f of ['0000_players.sql'])for(const q of fs.readFileSync('source/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
const refs=JSON.parse(fs.readFileSync('tests/reference.json','utf8'));let last=null;
for(let i=0;i<refs.length;i++){let action,args;if(i===0){action='start_life';args={seed:57021}}else if(i===8){action='new_life';args={seed:57022,revision:last.revision}}else if(i===11){action='resume_life';args={slot:8,revision:last.revision}}else{action='play_one_year';args={revision:last.revision,choice_id:last.choices[0].id}}const r=ok(await call(action,args));assert.equal(r.status,'completed',JSON.stringify(r));assert.deepEqual(r.card,refs[i].card);assert.equal(r.checkpoint_sha256,refs[i].checkpoint_sha256);last=r.card;console.log('COMMIT MATCH',i+1,action,r.revision)}
assert.equal(ok(await call('show_life_card',{},'synthetic-owner-B')).card.stage,'start');console.log('PASS second player empty');
denied(await call('play_one_year',{revision:1,choice_id:'career'}));denied(await call('play_one_year',{revision:last.revision,choice_id:'not-a-choice'}));denied(await call('show_life_card',{},null));
console.log('PASS stale invalid unauthenticated');
const started=ok(await call('start_life',{seed:60011},'synthetic-race'));const rev=started.card.revision;const a=started.card.choices[0].id,b='drift';const race=await Promise.all([call('play_one_year',{revision:rev,choice_id:a},'synthetic-race'),call('play_one_year',{revision:rev,choice_id:b},'synthetic-race')]);assert.equal(race.filter(x=>x.json.result?.structuredContent?.status==='completed').length,1);assert.equal(ok(await call('show_life_card',{},'synthetic-race')).card.revision,rev+1);console.log('PASS competing decisions cannot fork');
const rows=await db.prepare('select job_id from jobs where owner=? order by base_revision desc limit 1').bind('synthetic-race').first();denied(await call('poll_turn',{job_id:rows.job_id},'synthetic-owner-B'));denied(await call('runner_commit',{payload:'{}',signature:'A'.repeat(86)+'=='}));denied(await call('retry_pending',{job_id:rows.job_id},'synthetic-owner-B'));assert.equal(ok(await call('start_life',{seed:90011},'synthetic-owner-B')).status,'completed');assert.equal(ok(await call('show_life_card',{},'synthetic-owner-B')).card.revision,1);assert.equal(ok(await call('show_life_card',{},'synthetic-owner-A')).card.revision,last.revision);console.log('PASS separate new lives; cross-player job, retry and external commit refused');
const web=(name,args,owner,origin='http://localhost')=>mf.dispatchFetch('http://localhost/play',{method:'POST',headers:{'Content-Type':'application/json','Origin':origin,...(owner?{'oai-authenticated-user-id':owner}:{})},body:JSON.stringify({name,args})});
assert.equal((await web('show_life_card',{},null)).status,401);assert.equal((await web('start_life',{seed:1},'synthetic-web','https://other.invalid')).status,403);
const w=await web('start_life',{seed:12},'synthetic-web');assert.equal(w.status,200);assert.equal((await w.json()).result.revision,1);
const c=ok(await call('show_life_card',{},'synthetic-web')).card;assert.equal(c.revision,1);assert.equal(ok(await call('play_one_year',{revision:1,choice_id:c.choices[0].id},'synthetic-web')).revision,2);assert.equal((await (await web('show_life_card',{},'synthetic-web')).json()).result.card.revision,2);
const html=await mf.dispatchFetch('http://localhost/');assert.match(await html.text(),/AetherWeave/);const js=await mf.dispatchFetch('http://localhost/game.js');assert.equal(js.status,200);console.log('PASS web and MCP share exactly one save; anonymous and cross-origin mutations refused');

const who='synthetic-relationship', who2='synthetic-unrelated';
const st=ok(await call('start_life',{seed:42},who));const contacts=ok(await call('relationship_contacts',{},who));
assert.equal(contacts.revision,1);const target=contacts.contacts[0].id;const scene=ok(await call('relationship_scene',{target_id:target,topic:'history'},who));assert.equal(scene.revision,1);
assert.equal(ok(await call('show_life_card',{},who)).card.revision,1);
denied(await call('relationship_scene',{target_id:target},who2));denied(await call('relationship_interact',{revision:1,target_id:target,action:'keep_promise',evidence:0},who));
const promise=ok(await call('relationship_interact',{revision:1,target_id:target,action:'make_promise',evidence:null},who));assert.equal(promise.status,'completed');assert.equal(promise.revision,2);assert.equal(promise.card.year,st.card.year);
denied(await call('relationship_interact',{revision:1,target_id:target,action:'make_promise',evidence:null},who));
const ps=ok(await call('relationship_scene',{target_id:target},who));assert.equal(ps.pending_promises.length,1);const proof=ps.pending_promises[0].event_index;
assert.equal(ps.choices.length,0);const year=ok(await call('play_one_year',{revision:2,choice_id:'drift'},who));assert.equal(year.revision,3);
const due=ok(await call('relationship_scene',{target_id:target},who));assert.ok(due.choices.some(c=>c.id==='keep_promise'&&c.evidence===proof));
denied(await call('relationship_interact',{revision:3,target_id:target,action:'keep_promise',evidence:proof+1},who));
const kept=ok(await call('relationship_interact',{revision:3,target_id:target,action:'keep_promise',evidence:proof},who));assert.equal(kept.revision,4);assert.equal(kept.card.year,year.card.year);
const after=ok(await call('relationship_scene',{target_id:target,topic:'promise'},who));assert.equal(after.pending_promises.length,0);assert.equal(after.reflection.kept,1);assert.ok(after.memories.some(m=>m.kind==='kept'&&m.cause_id===proof));
const viaWeb=await web('relationship_scene',{target_id:target,topic:'promise'},who);assert.equal(viaWeb.status,200);assert.equal((await viaWeb.json()).result.reflection.kept,1);
denied(await call('relationship_interact',{revision:4,target_id:target,action:'keep_promise',evidence:proof},who));
console.log('PASS living relationship read, explicit promise, yearly due, kept, provenance, stale and wrong proof refusal, browser continuity');
const tree=ok(await call('family_tree',{},who));assert.equal(tree.revision,4);assert.ok(tree.nodes.some(n=>n.is_player));assert.ok(tree.nodes.length<=48);
const feed=ok(await call('world_updates',{after:-1},who));assert.equal(feed.revision,4);assert.ok(feed.events.some(e=>e.kind==='kept'&&e.cause_id===proof));
const quiet=ok(await call('world_updates',{after:feed.cursor},who));assert.equal(quiet.events.length,0);
const resource=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({jsonrpc:'2.0',id:900,method:'resources/read',params:{uri:'ui://aetherweave/turn.html'}})});const rd=await resource.json();assert.match(rd.result.contents[0].text,/Family tree/);assert.equal(rd.result.contents[0].mimeType,'text/html;profile=mcp-app');console.log('PASS family snapshot, cursor feed, MCP Apps resource');
console.log('NATIVE BRIDGE PASS');}finally{await mf.dispose()}
