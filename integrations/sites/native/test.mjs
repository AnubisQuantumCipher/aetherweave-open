import {Miniflare} from 'miniflare';import fs from 'node:fs';import assert from 'node:assert/strict';import crypto from 'node:crypto';
const dir='build/worker';const names=['index.js','dashboard.mjs','web.mjs','pilot-limits.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>p.endsWith('.wasm')||p.endsWith('.bin')).map(p=>'assets/'+p)];
const modules=names.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(dir+'/'+p)}));
const mf=new Miniflare({modules,compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
let rpcId=0;
async function call(n,a={},owner='synthetic-owner-A'){const headers={'Content-Type':'application/json'};if(owner)headers['oai-authenticated-user-id']=owner;const r=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers,body:JSON.stringify({jsonrpc:'2.0',id:++rpcId,method:'tools/call',params:{name:n,arguments:a}})});return {http:r.status,json:await r.json()}}
function ok(r){assert.equal(r.http,200);assert.equal(r.json.result.isError,false,JSON.stringify(r.json));return r.json.result.structuredContent}
function denied(r){assert.ok(r.http>=400||r.json.result?.isError===true)}
try{const db=await mf.getD1Database('DB');for(const f of ['0000_players.sql','0001_pilot_limits.sql'])for(const q of fs.readFileSync('source/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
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
// Backup and restore use the actual D1 checkpoint, not a client card.
const backup=(operation,body,owner,origin='http://localhost')=>mf.dispatchFetch('http://localhost/save/'+operation,{method:'POST',headers:{'Content-Type':'application/json','Origin':origin,...(owner?{'oai-authenticated-user-id':owner}:{})},body:JSON.stringify(body)});
const backupOk=async r=>{assert.equal(r.status,200);const p=await r.json();assert.equal(p.ok,true);return p.result;};
const sha=(checkpoint)=>crypto.createHash('sha256').update(checkpoint,'utf8').digest('hex');
const portable=await backupOk(await backup('export',{revision:last.revision},'synthetic-owner-A'));
assert.equal(portable.revision,last.revision);
assert.equal(portable.checkpoint_sha256,sha(portable.checkpoint));
assert.ok(JSON.parse(portable.checkpoint).paused);
const archive=JSON.parse(JSON.parse(portable.checkpoint).paused);
assert.ok(Object.keys(archive.lives).length>0);
assert.equal((await backup('export',{revision:last.revision},null)).status,401);
assert.equal((await backup('export',{revision:last.revision},'synthetic-owner-B')).status,400);
assert.equal((await backup('export',{revision:last.revision,owner:'synthetic-owner-A'},'synthetic-owner-B')).status,400);
assert.equal((await backup('export',{revision:last.revision-1},'synthetic-owner-A')).status,400);
assert.equal((await backup('import',{},'synthetic-restore','https://other.invalid')).status,403);
assert.equal((await backup('import',{...portable,checkpoint:portable.checkpoint+' '},'synthetic-restore')).status,400);
assert.equal((await backup('import',{...portable,revision:portable.revision+1},'synthetic-restore')).status,400);
assert.equal((await backup('import',{...portable,owner:'synthetic-owner-A'},'synthetic-restore')).status,400);
assert.equal((await backup('import',{...portable,version:2},'synthetic-restore')).status,400);
const rawImport=body=>mf.dispatchFetch('http://localhost/save/import',{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':'synthetic-restore'},body});
assert.equal((await rawImport(JSON.stringify(portable).replace('"version":1','"version":2,"version":1'))).status,400);
assert.equal((await rawImport(JSON.stringify(portable).slice(0,-1)+',}')).status,400);
try{assert.equal((await rawImport(' '.repeat(1500001))).status,400);}catch(e){if(e.cause?.code!=='ECONNRESET')throw e;}

const corrupt=JSON.parse(portable.checkpoint);
const bogus=JSON.parse(corrupt.active);bogus.world.protagonist_id='not-a-character';corrupt.active=JSON.stringify(bogus);
const corruptCheckpoint=JSON.stringify(corrupt);
assert.equal((await backup('import',{...portable,checkpoint:corruptCheckpoint,checkpoint_sha256:sha(corruptCheckpoint)},'synthetic-restore')).status,400);
const invalidArchive=JSON.parse(portable.checkpoint);
const archiveLife=JSON.parse(invalidArchive.paused);
const firstSlot=Object.keys(archiveLife.lives)[0];
archiveLife.lives[firstSlot].revision=portable.revision;
invalidArchive.paused=JSON.stringify(archiveLife);
const badSlot=JSON.stringify(invalidArchive);
assert.equal((await backup('import',{...portable,checkpoint:badSlot,checkpoint_sha256:sha(badSlot)},'synthetic-restore')).status,400);
const unsupported=JSON.parse(portable.checkpoint);
const unsupportedActive=JSON.parse(unsupported.active);
unsupportedActive.world.schema_version=99;
unsupported.active=JSON.stringify(unsupportedActive);
const badSchema=JSON.stringify(unsupported);
assert.equal((await backup('import',{...portable,checkpoint:badSchema,checkpoint_sha256:sha(badSchema)},'synthetic-restore')).status,400);

const duplicate=portable.checkpoint.replace('"active":','"active":"duplicate","active":');
assert.equal((await backup('import',{...portable,checkpoint:duplicate,checkpoint_sha256:sha(duplicate)},'synthetic-restore')).status,400);
assert.equal(ok(await call('show_life_card',{},'synthetic-restore')).card.stage,'start');
const restored=await backupOk(await backup('import',portable,'synthetic-restore'));
assert.deepEqual(restored.card,last);assert.equal(restored.status,'restored');
assert.deepEqual(await backupOk(await backup('export',{revision:last.revision},'synthetic-restore')),portable);
assert.equal((await backup('import',portable,'synthetic-restore')).status,400);
assert.deepEqual(ok(await call('show_life_card',{},'synthetic-owner-A')).card,last);
const restoredNext=ok(await call('play_one_year',{revision:last.revision,choice_id:'drift'},'synthetic-restore'));
assert.equal(restoredNext.revision,last.revision+1);
assert.deepEqual(await backupOk(await backup('export',{revision:last.revision},'synthetic-owner-A')),portable);
const restoreRace=await Promise.all([backup('import',portable,'synthetic-restore-race'),backup('import',portable,'synthetic-restore-race')]);
assert.deepEqual(restoreRace.map(r=>r.status).sort(),[200,400]);
const startRace=await Promise.all([backup('import',portable,'synthetic-start-race'),call('start_life',{seed:123},'synthetic-start-race')]);
const raceCard=ok(await call('show_life_card',{},'synthetic-start-race')).card;
assert.ok([1,last.revision].includes(raceCard.revision));
assert.equal(startRace[0].status===200,raceCard.revision===last.revision);
await db.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES(?,?,?,?,?,'pending')").bind('synthetic-pending-restore','b'.repeat(64),0,'start_life','{"seed":5}').run();
assert.equal((await backup('import',portable,'synthetic-pending-restore')).status,400);
await db.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES(?,?,?,?,?,'pending')").bind('synthetic-owner-A','a'.repeat(64),last.revision,'play_one_year','{}').run();
assert.equal((await backup('export',{revision:last.revision},'synthetic-owner-A')).status,400);
console.log('PASS authenticated portable export; exact active/paused restore; corrupt, stale, cross-owner, pending and concurrent operation refusals');

const planOwner='synthetic-planner';
const startPlan=ok(await call('start_life',{seed:42},planOwner));
const plans=ok(await call('year_plan',{},planOwner));
assert.equal(plans.revision,1);assert.equal(plans.year,startPlan.card.year);assert.ok(plans.choices.length>=2);
assert.equal(ok(await call('show_life_card',{},planOwner)).card.revision,1);
denied(await call('play_planned_year',{revision:1,plan_id:'made_up'},planOwner));
assert.equal(ok(await call('show_life_card',{},planOwner)).pending,null);
const chosen=plans.choices.find(x=>x.id==='restore_balance')??plans.choices[0];
const planCommit=ok(await call('play_planned_year',{revision:1,plan_id:chosen.id},planOwner));
assert.equal(planCommit.status,'completed');assert.equal(planCommit.revision,2);assert.equal(planCommit.card.year,startPlan.card.year+1);assert.ok(planCommit.card.plan_receipt);assert.ok(planCommit.card.plan_receipt.path_evidence);
const savedPath=ok(await call('year_plan',{},planOwner)).life_path;
assert.deepEqual(savedPath.recent[0],planCommit.card.plan_receipt.path_evidence);

denied(await call('play_planned_year',{revision:1,plan_id:chosen.id},planOwner));
assert.equal(ok(await call('show_life_card',{},planOwner)).card.revision,2);
console.log('PASS contextual plan read, forged plan refusal, one actual annual transition and durable consequence receipt');
// Erasure acts only on a synthetic owner's explicit current revision.
const eraseOwner='synthetic-erase';
const eraseStart=ok(await call('start_life',{seed:611},eraseOwner));
assert.equal(eraseStart.revision,1);
assert.ok((await backup('erase',{revision:1,confirmation:'wrong'},eraseOwner)).status>=400);
assert.ok((await backup('erase',{revision:2,confirmation:'ERASE MY WORLD'},eraseOwner)).status>=400);
assert.ok((await backup('erase',{revision:1,confirmation:'ERASE MY WORLD'},null)).status>=400);
assert.equal(ok(await call('show_life_card',{},eraseOwner)).card.revision,1);
const erased=await backupOk(await backup('erase',{revision:1,confirmation:'ERASE MY WORLD'},eraseOwner));
assert.equal(erased.status,'erased');assert.equal(ok(await call('show_life_card',{},eraseOwner)).card.revision,0);
assert.equal(ok(await call('show_life_card',{},planOwner)).card.revision,2);
assert.equal((await db.prepare('SELECT COUNT(*) AS n FROM jobs WHERE owner=?').bind(eraseOwner).first()).n,0);
assert.equal((await db.prepare('SELECT COUNT(*) AS n FROM pilot_accounts WHERE owner=?').bind(eraseOwner).first()).n,0);
console.log('PASS synthetic typed-confirmation owner-only erasure, stale refusal, other owner intact');
// Immutable synthetic checkpoint generated by the v0.7.0 engine before fixes.
const legacy=JSON.parse(fs.readFileSync('tests/legacy-v0.7.0-checkpoint.json','utf8'));
const legacyFile={format:'aetherweave-save',version:1,revision:legacy.revision,checkpoint:legacy.checkpoint,checkpoint_sha256:legacy.checkpoint_sha256};
const legacyRestored=await backupOk(await backup('import',legacyFile,'synthetic-v070-upgrade'));
assert.equal(legacyRestored.revision,legacy.revision);
assert.equal(legacyRestored.card.year,legacy.year);
assert.equal((await backupOk(await backup('export',{revision:legacy.revision},'synthetic-v070-upgrade'))).checkpoint,legacy.checkpoint);
const legacyNext=ok(await call('play_one_year',{revision:legacy.revision,choice_id:'drift'},'synthetic-v070-upgrade'));
assert.equal(legacyNext.revision,legacy.revision+1);
assert.equal(legacyNext.card.year,legacy.year+1);
assert.equal(legacyNext.card.paused.length,legacyRestored.card.paused.length);
console.log('PASS exact v0.7.0 legacy import and current continuation, paused lives preserved');
const previous=JSON.parse(fs.readFileSync('tests/legacy-v0.7.1-checkpoint.json','utf8'));
const previousFile={format:'aetherweave-save',version:1,revision:previous.revision,checkpoint:previous.checkpoint,checkpoint_sha256:previous.checkpoint_sha256};
const previousRestore=await backupOk(await backup('import',previousFile,'synthetic-v071-upgrade'));
assert.equal(previousRestore.revision,previous.revision);
assert.equal((await backupOk(await backup('export',{revision:previous.revision},'synthetic-v071-upgrade'))).checkpoint,previous.checkpoint);
const priorHistory=ok(await call('year_plan',{},'synthetic-v071-upgrade')).life_path;
assert.equal(priorHistory.recent.length,0);
const nextReceipt=ok(await call('play_planned_year',{revision:previous.revision,plan_id:'restore_balance'},'synthetic-v071-upgrade'));
assert.equal(nextReceipt.revision,previous.revision+1);
assert.equal(nextReceipt.card.year,previous.year+1);
assert.equal(ok(await call('year_plan',{},'synthetic-v071-upgrade')).life_path.recent.length,1);
assert.equal(nextReceipt.card.paused.length,previousRestore.card.paused.length);
console.log('PASS exact v0.7.1 legacy import, no invented history, one persisted path receipt and paused lives preserved');


console.log('NATIVE BRIDGE PASS');}finally{await mf.dispose()}
