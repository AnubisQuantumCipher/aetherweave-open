import {createHash} from 'node:crypto';
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";
import assert from 'node:assert/strict';

function client(worker,DB,owner){
 return async (name,args={},path='play')=>{
  const body=path==='mcp'?{jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}}:
   path==='play'?{name,args}:args;
  const response=await worker.fetch(new Request('https://example.invalid/'+path,{
   method:'POST',headers:{origin:'https://example.invalid','oai-authenticated-user-id':owner,
    'content-type':'application/json','x-aetherweave-epoch':name},body:JSON.stringify(body)}),{DB});
  const value=await response.json();
  return path==='mcp'?{ok:!value.result.isError,result:value.result.structuredContent,error:value.result.content[0].text}:value;
 };
}
const step=(subject,kind='recreation')=>({kind,subject,minutes:60,amount_cents:0});
const plan=(...actions)=>({kind:'everyday',parameters:{actions,budget_cents:0}});
const preview='preview_life_action',commit='life_action_decide';
const sentinel='Sample TOKENXYZ';

async function negatives(call,state,epoch){
 const before=state(),bad={epoch,revision:1,offer_digest:'0'.repeat(64)};
 const catalog=(await call('life_action_catalog',{},'mcp')).result;
 assert.deepEqual(catalog.kinds.map(x=>x.kind),['everyday']);
 assert.doesNotMatch(JSON.stringify(catalog),/private_intimacy|pregnancy|marriage_talk|wedding/);
 const scene=(await call('relationship_scene',{target_id:'mother_of_prot_1'})).result;
 assert.ok(scene.choices.length>0);
 assert.ok(!Object.hasOwn(scene,'proposal_blocker'));
 const options=catalog.kinds[0].availability.recreation.choices_v1;
 assert.deepEqual(options,['Bird watching','Drawing','Puzzles','Reading for leisure']);
 for(const subject of ['Street racing',sentinel,'Something else','Drawing ','Ｄrawing','']){
  const a=plan(step('Drawing'),step(subject));
  for(const route of ['play','mcp']){
   const q=await call(preview,a,route);
   assert.equal(q.ok,false);
   assert.match(q.error,/life_action_catalog/);
   assert.equal((await call(commit,{...a,...bad},route)).ok,false);
  }
 }
 for(const a of [plan(step('mother_of_prot_1','private_intimacy')),
  {kind:'proposal',parameters:{target_id:'mother_of_prot_1'}}]){
  assert.equal((await call(preview,a)).ok,false);
  assert.equal((await call(commit,{...a,...bad})).ok,false);
 }
 assert.deepEqual(state(),before);
 console.log('PASS childhood catalog, mixed hazardous/personal/ambiguous labels, adult-only denials, no queue');
}

async function positive(call,state,epoch,interrupt){
 const a=plan(step('Drawing')),before=state();
 const q=(await call(preview,a,'mcp')).result;
 assert.equal(q.quoted_cents,0);
 assert.match(q.simulation_notice,/No real payment/);
 assert.equal(q.minutes,60);
 const confirmed={...a,epoch,revision:1,offer_digest:q.offer_digest};
 for(const edit of [plan(step('Puzzles')),plan(step(sentinel)),{offer_digest:'0'.repeat(64)}]){
  assert.equal((await call(commit,{...confirmed,...edit})).ok,false);
 }
 assert.deepEqual(state(),before);
 interrupt();
 const queued=(await call(commit,confirmed)).result;
 assert.equal(queued.status,'pending');
 const retry={job_id:queued.job_id,epoch};
 const settled=(await call('retry_pending',retry,'mcp')).result;
 assert.equal(settled.revision,2);
 assert.match(JSON.stringify(settled),/Drawing/);
 const final=state();
 assert.equal((await call('retry_pending',retry)).ok,false);
 assert.equal((await call(commit,confirmed)).ok,false);
 assert.deepEqual(state(),final);
 console.log('PASS exact selection, tampering, interrupted commit, retry, duplicate and stale');
}

export async function run(original,staged,DB,db,interrupt){
 await childCare(original,staged,DB,db);
 const {pendingProjection}=await import("./promise-guidance.mjs");
 await pendingProjection(staged,DB);
 await importChecks(original,staged,DB,db,interrupt);
 const owner='synthetic-audience';
 const call=client(staged,DB,owner);
 const state=()=>db.prepare('SELECT revision,checkpoint_sha256,(SELECT count(*) FROM jobs) AS jobs FROM players WHERE owner=?').get(owner);
 const {epoch}= (await call('start_life',{seed:1,epoch:'initial'})).result;
 await negatives(call,state,epoch);
 await positive(call,state,epoch,interrupt);
 await legacy(original,staged,DB,interrupt);
 await adults(original,staged,DB);
 await teen(staged,DB);
}

async function legacy(original,staged,DB,interrupt){
 const old=client(original,DB,'synthetic-original');
 const {epoch}=(await old('start_life',{seed:1,epoch:'initial'})).result;
 const a=plan(step(sentinel),step('Street racing'));
 const q=(await old(preview,a)).result;
 const confirmed={...a,epoch,revision:1,offer_digest:q.offer_digest};
 interrupt();
 const queued=(await old(commit,confirmed)).result;
 const pending=client(staged,DB,'synthetic-original');
 const blocked=await pending('retry_pending',{epoch,job_id:queued.job_id});
 assert.equal(blocked.result.status,'pending');
 assert.equal((await pending('show_life_card')).result.card.revision,1);
 const cancel=await pending('cancel_pending',{epoch,job_id:queued.job_id,base_revision:1,confirmed:true});
 assert.equal(cancel.result.status,'cancelled');
 const saved=(await old(commit,confirmed)).result;
 assert.match(JSON.stringify(saved),/TOKENXYZ/);
 const backup=(await old(epoch,{revision:2},'save/export')).result;
 const fresh=client(staged,DB,'synthetic-fresh');
 // Seed an existing legacy record through the default fixture writer only.
 const legacyWriter=client(original,DB,'synthetic-fresh');
 const restored=await legacyWriter('initial',backup,'save/import');
 assert.equal(restored.ok,true,restored.error);
 assert.doesNotMatch(JSON.stringify(await fresh("show_life_card")),/TOKENXYZ|Street racing/);
 for(const name of ['show_life_card','life_action_catalog','life_journal','read_life_history',
  'chronicle_summary','recap_life','world_updates']){
  for(const route of ['play','mcp']){
   const x=await fresh(name,{},route);
   assert.equal(x.ok,true,x.error);
   assert.equal(Boolean(x.result.error),false,name);
   assert.ok(!/TOKENXYZ|Street racing/.test(JSON.stringify(x)),name);
  }
 }
 const search=await fresh('read_life_history',{person:sentinel});
 assert.equal(search.result.events.length,0);
 assert.deepEqual((await fresh(restored.result.epoch,{revision:2},'save/export')).result,backup);
 assert.equal((await fresh(epoch,{revision:2},'save/export')).ok,false);
 const generation=restored.result.epoch;
 const paused=await fresh('new_life',{epoch:generation,seed:2,revision:2});
 assert.equal(paused.result.revision,3);
 const resumed=await fresh('resume_life',{epoch:generation,revision:3,slot:2},'mcp');
 assert.equal(resumed.result.revision,4);
 for(const output of [paused,resumed,await fresh('life_journal')]){
  assert.doesNotMatch(JSON.stringify(output),/TOKENXYZ|Street racing/);
 }
 console.log('PASS pause and resume legacy world without exposing labels');
 console.log('PASS legacy pending guard, explicit cancellation, restore, 14 projections, exact owner backup, wrong epoch');
}

async function adults(original,staged,DB){
 const call=client(staged,DB,'synthetic-adult');
 const file=fileURLToPath(new URL('audience-adults.py',import.meta.url));
 const sample=JSON.parse(execFileSync('python',[file],{timeout:3600000,maxBuffer:1500000}));
 const imported=await client(original,DB,'synthetic-adult')('initial',sample,'save/import');
 assert.equal(imported.ok,true,imported.error);
 const {epoch}=imported.result;
 const a=plan({...step('n','private_intimacy'),minutes:30});
 const q=(await call(preview,a,'mcp')).result;
 const description='Invite your adult partner to private intimacy · n. Accepted. Both adults agreed to private intimacy; details remain private. No future consent, pregnancy, or marriage is implied.';
 assert.equal(q.outcomes[0].description,description);
 const receipt=await call(commit,{...a,epoch,revision:1,offer_digest:q.offer_digest});
 assert.equal(receipt.result.revision,2);
 assert.ok(receipt.result.card.story.includes(description));
 const history=await call('read_life_history',{},'mcp');
 assert.ok(history.result.events.some(e=>e.description===description));
 const purchase=plan(step('laptop','buy_asset'));
 purchase.parameters.budget_cents=100000;
 const offer=(await call(preview,purchase)).result;
 assert.equal(offer.quoted_cents,100000);
 assert.equal(offer.simulation_notice,'In-game amounts only. No real payment, checkout or purchase.');
 assert.equal((await call('show_life_card')).result.card.revision,2);
 const choice={...purchase,epoch,revision:2,offer_digest:offer.offer_digest};
 const race=await Promise.all([call(commit,choice),call(commit,choice,'mcp')]);
 assert.ok(race.some(x=>x.result?.revision===3));
 assert.ok(race.every(x=>!x.ok||x.result.revision===3||x.result.status==='pending'));
 const observed=(await call('show_life_card')).result.card;
 assert.equal(observed.revision,3);
 assert.match(observed.story,/Purchase Laptop/);
 console.log('PASS adult independent response and exact discreet text, simulated purchase, concurrent revision');
}

async function teen(worker,DB){
 const call=client(worker,DB,'synthetic-teen');
 const {epoch}=(await call('start_life',{seed:1,epoch:'initial'})).result;
 for(let revision=1;revision<=12;revision++){
  const next=await call('play_one_year',{revision,epoch,choice_id:'drift'});
  assert.equal(next.result.revision,revision+1);
 }
 const before=(await call('show_life_card')).result.card;
 assert.equal(before.age,17);
 const catalog=(await call('life_action_catalog')).result;
 assert.doesNotMatch(JSON.stringify(catalog),/private_intimacy|pregnancy|marriage_talk|wedding/);
 const a=plan({...step('mother_of_prot_1','private_intimacy'),minutes:30});
 assert.match((await call(preview,a)).error,/requires adults/);
 assert.match((await call(commit,{...a,epoch,revision:13,offer_digest:'0'.repeat(64)},'mcp')).error,/requires adults/);
 assert.deepEqual((await call('show_life_card')).result.card,before);
 const next=(await call('play_one_year',{revision:13,epoch,choice_id:'drift'})).result;
 assert.equal(next.card.age,18);
 const adult=(await call('life_action_catalog')).result;
 assert.ok(adult.kinds[0].availability.contracts.rules.private_intimacy);
 console.log('PASS natural 17 to 18 boundary, child denial and adult catalog restoration');
}

async function sampleExport(original,DB){
 const call=client(original,DB,'synthetic-file');
 const {epoch}=(await call('start_life',{seed:1,epoch:'initial'})).result;
 const backup=(await call(epoch,{revision:1},'save/export')).result;
 const archive=JSON.parse(backup.checkpoint);
 const life=JSON.parse(archive.active);
 life.world.characters[life.world.protagonist_id].name='Sample Private Sentinel';
 archive.active=JSON.stringify(life);
 const checkpoint=JSON.stringify(archive);
 const edited={...backup,checkpoint,checkpoint_sha256:createHash('sha256').update(checkpoint).digest('hex')};
 return {backup,edited};
}

async function transferRequest(worker,env,owner,epoch,raw,origin='https://example.invalid'){
 const request=new Request('https://example.invalid/save/import',{method:'POST',body:raw,
  headers:{origin,'content-type':'application/json','oai-authenticated-user-id':owner,
   'x-aetherweave-epoch':epoch}});
 const response=await worker.fetch(request,env);
 assert.equal(request.bodyUsed,false);
 return {status:response.status,...await response.json()};
}

async function importChecks(original,staged,DB,db,interrupt){
 const {backup,edited}=await sampleExport(original,DB);
 const raw=JSON.stringify(edited);
 const waiting=client(staged,DB,'fixture-pending');
 interrupt();
 const pending=await waiting('start_life',{seed:42,epoch:'initial'});
 assert.equal(pending.result.status,'pending');
 const count=()=>db.prepare('SELECT total_changes() AS n').get().n;
 const before=count();
 const denied=async(owner,epoch,body)=>{
  const r=await transferRequest(staged,{DB},owner,epoch,body);
  assert.equal(r.status,403);
  assert.equal(r.ok,false);
  assert.equal(r.code,'PORTABLE_IMPORT_DISABLED');
  assert.match(r.error,/same account/);
  assert.ok(!JSON.stringify(r).includes('Sentinel'));
 };
 for(const [owner,generation,data] of [
  ['fresh','initial',raw],['fresh','initial',raw],['fresh','initial',JSON.stringify(backup)],
  ['synthetic-file','a'.repeat(32),raw],['fixture-pending',pending.result.epoch,raw],
  ['other-owner','initial','{"revision":1,"revision":2}'],['fresh','','{']
 ])await denied(owner,generation,data);
 const offline={get DB(){throw Error('Import attempted database access');}};
 assert.equal((await transferRequest(staged,offline,'fresh','initial',raw)).code,'PORTABLE_IMPORT_DISABLED');
 assert.equal((await transferRequest(staged,offline,'','initial',raw)).status,401);
 const badOrigin=await transferRequest(staged,offline,'fresh','initial',raw,'https://other.invalid');
 assert.equal(badOrigin.status,403);
 assert.match(badOrigin.error,/Same-origin/);
 assert.equal(count(),before);
 assert.equal(db.prepare("SELECT count(*) AS n FROM players WHERE owner='fresh'").get().n,0);
 const fresh=client(staged,DB,'fresh');
 const read=(await fresh('show_life_card',{},'mcp')).result;
 assert.equal(read.card.stage,'start');
 assert.equal(read.portable_import.available,false);
 assert.equal((await waiting('show_life_card')).result.pending.job_id,pending.result.job_id);
 const file=client(staged,DB,'synthetic-file');
 const source=(await file('show_life_card')).result;
 assert.deepEqual((await file(source.epoch,{revision:1},'save/export')).result,backup);
 assert.equal((await fresh(source.epoch,{revision:1},'save/export')).ok,false);
 await surfaceChecks(original,staged,DB);
 console.log('PASS staged import withheld before parsing or SQL, original/edited, duplicate, stale, pending, foreign, export isolation');
}

async function surfaceChecks(original,staged,DB){
 for(const worker of [original,staged]){
  const page=await (await worker.fetch(new Request('https://example.invalid/'),{DB})).text();
  assert.match(page,/adults 18\+/);
  assert.equal(page.includes('id="save-file"'),worker===original);
  assert.equal(page.includes('id="restore"'),worker===original);
  assert.equal(page.includes('File restore is unavailable'),worker===staged);
 }
 for(const mode of ['0','1']){
  const env={DB,AETHERWEAVE_MCP_READ_ONLY:mode};
  const rpc=async(method,params)=> (await (await staged.fetch(new Request('https://example.invalid/mcp',{
   method:'POST',headers:{'content-type':'application/json','oai-authenticated-user-id':'fresh'},
   body:JSON.stringify({jsonrpc:'2.0',id:1,method,params})}),env)).json()).result;
  const {tools}=await rpc('tools/list',{});
  assert.ok(!tools.some(t=>/restore|import/.test(t.name)));
  assert.match(tools.find(t=>t.name==='show_life_card').description,/File restore is unavailable/);
  const refused=await rpc('tools/call',{name:'import_save',arguments:{}});
  assert.equal(refused.isError,true);
  assert.match(refused.content[0].text,/File restore is unavailable/);
 }
 console.log('PASS web controls and age notice, MCP catalogs and refusal guidance in both chat modes');
}

async function childCare(original,staged,DB,db){
 const owner='synthetic-care-child';
 const call=client(original,DB,owner);
 const {epoch}= (await call('start_life',{seed:420819,epoch:'initial'})).result;
 const state=()=>db.prepare('SELECT * FROM players WHERE owner=?').get(owner);
 const before=state();
 assert.equal(before.revision,1);
 const request=plan(step('mother_of_prot_420819','care_visit'));
 for(const worker of [original,staged]){
  const read=client(worker,DB,owner);
  for(const route of ['play','mcp']){
   const catalog=(await read('life_action_catalog',{},route)).result;
   const v=catalog.kinds[0].availability;
   const q=(await read(preview,request,route)).result;
   assert.equal(q.status,'refused');
   assert.match(q.error,/care visit.*18/i);
   assert.doesNotMatch(q.error,/finances|employment|walk/i);
   assert.equal(catalog.grounding.support,q.error);
   if(worker===original){
    assert.equal(v.kind_blockers.care_visit,q.error);
    assert.deepEqual(v.contracts.rules.care_visit.subjects,[]);
   }else assert.equal(v.kinds.includes('care_visit'),false);
   assert.deepEqual(state(),before);
  }
  const forged={...request,epoch,revision:1,offer_digest:'0'.repeat(64)};
  const denied=await read(commit,forged);
  if(worker===original)assert.equal(denied.result.status,"refused");
  else assert.equal(denied.ok,false);
  assert.deepEqual(state(),before);
  assert.equal(db.prepare("SELECT count(*) n FROM jobs WHERE owner=? AND status='pending'").get(owner).n,0);
 }
 console.log('PASS child care age guidance, no offered recipients, no substitution or commit across profiles');
}
