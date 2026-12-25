import vm from 'node:vm';
import {script} from '../source/web.mjs';
import {roomRace} from './room-race.mjs';
// Node 22.15+ and the local Python reference engine. No network or persistent saves.
// Exercise the Worker handlers and SQL. D1/Pyodide qualification remains separate.
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {registerHooks} from 'node:module';

const source=new URL('../source/',import.meta.url);
const read=name=>readFileSync(new URL(name,source),'utf8');
const database=new DatabaseSync(':memory:');
for(const file of ['0000_players','0001_pilot_limits','0002_owner_incarnations']){
 database.exec(read(file+'.sql'));
}
const DB={
 prepare(sql){
  const query=database.prepare(sql);
  return {bind(...args){return {
   first:()=>query.get(...args)??null,run:()=>({meta:query.run(...args)})
  };}};
 },
 batch(queries){
  database.exec('BEGIN');
  try{const results=queries.map(q=>q.run());database.exec('COMMIT');return results;}
  catch(error){database.exec('ROLLBACK');throw error;}
 }
};
const bridge=`
import json, sys, engine_case as engine
size=int(sys.argv[1])
if not 0 < size <= 3000000:
    raise ValueError('invalid fixture length')
payload=sys.stdin.buffer.read(size)
if len(payload)!=size:
    raise ValueError('truncated fixture')
mode, args=json.loads(payload.decode('utf-8'))
if mode=='apply':
    result=engine.apply(args, report_refusal=True)
    result.update(job_id=args['job_id'],base_revision=args['base_revision'])
elif mode=='inspect':
    result=engine.inspect(*args)
elif mode=='portable':
    result=engine.validate_portable(*args)
else:
    raise ValueError('unsupported test operation')
print(json.dumps(result,allow_nan=False))
`;
const path=['../../../../src/','../../../chatgpt/','./'].map(x=>fileURLToPath(new URL(x,source))).join(':');
function invoke(mode,args){
 // A synchronous child must not depend on the parent closing a large stdin pipe.
 const input=Buffer.from(JSON.stringify([mode,args]),'utf8');
 assert.ok(input.length<=3000000);
 const output=execFileSync('python',['-c',bridge,String(input.length)],{input,
  env:{...process.env,PYTHONPATH:path},timeout:3600000,maxBuffer:1500000});
 return JSON.parse(output);
}
// Only replace generated bindings. This test never loads a remote or built Worker.
let interruptNext=false;
export function executeNative(job){
 if(interruptNext){interruptNext=false;throw Error('Synthetic interruption before simulation');}
 return invoke('apply',job);
}
export function inspectNative(...args){return invoke('inspect',args);}
export function validatePortable(...args){return invoke('portable',args);}
export function archiveBytes(raw){assert.ok(!raw.includes('"archive":"aw-pages-1"'));return raw;}
export const dashboard='',chronicle='';
const hooks=registerHooks({
 resolve(spec,ctx,next){
  if((ctx.parentURL===source.href+'index.js'||ctx.parentURL===source.href+'index.js?audience')&&['./native-engine.mjs','./dashboard.mjs'].includes(spec)){
   return {url:import.meta.url,shortCircuit:true};
  }
  return next(spec,ctx);
 },
 load(url,ctx,next){
  if(url===source.href+'index.js?audience'){
   const code=read('index.js');
   assert.equal(code.split('const stagedAudience = false;').length,2);
   return {format:'module',source:code.replace('const stagedAudience = false;','const stagedAudience = true;'),shortCircuit:true};
  }
  if(url===source.href+'index.js')return {format:'module',source:read('index.js'),shortCircuit:true};
  return next(url,ctx);
 }
});
async function roundTrip(worker,owner,epoch,revision){
 const fresh='synthetic-restore';
 async function transfer(action,player,generation,body){
  const r=await worker.fetch(new Request('https://example.invalid/save/'+action,{
   method:'POST',headers:{origin:'https://example.invalid','content-type':'application/json',
    'oai-authenticated-user-id':player,'x-aetherweave-epoch':generation},
   body:JSON.stringify(body)}),{DB});
  return r.json();
 }
 const save=(await transfer('export',owner,epoch,{revision})).result;
 assert.equal(save.revision,revision);
 await ambiguousRestore(worker,save);
 const corrupt={...save,checkpoint_sha256:'0'.repeat(64)};
 assert.equal((await transfer('import',fresh,'initial',corrupt)).ok,false);
 assert.equal((await transfer('import',owner,epoch,save)).ok,false);
 const restored=await transfer('import',fresh,'initial',save);
 assert.equal(restored.ok,true,restored.error);
 assert.notEqual(restored.result.epoch,epoch);
 assert.equal((await transfer('export',fresh,epoch,{revision})).ok,false);
 const again=await transfer('export',fresh,restored.result.epoch,{revision});
 assert.deepEqual(again.result,save);
 console.log('PASS portable transfer, different owner and epoch, corruption and overwrite rejection');
}
async function exercise(){
 const {default:worker}=await import('../source/index.js');
 if(process.argv[2]==="--audience"){
  const {default:staged}=await import('../source/index.js?audience');
  hooks.deregister();
  const {run}=await import('./audience.mjs');
  return run(worker,staged,DB,database,()=>{interruptNext=true;});
 }
 hooks.deregister();
 if(process.argv[2]==='--resume-evidence'){
  const {run}=await import('./resume-evidence.mjs');
  return run(worker,DB,()=>{interruptNext=true;});
 }
 if(process.argv[2]==='--contact-lookup'){
  const {run}=await import('./contact-lookup.mjs');
  return run(worker,DB);
 }
 if(process.argv[2]==='--intent-continuity'){
  const {run}=await import('./intent-continuity.mjs');
  return run(worker,DB);
 }
 if(process.argv[2]==='--career-guide'){
  const {run}=await import('./career-guide.mjs');
  return run(worker,DB);
 }
 if(process.argv[2]==='--aspiration-evidence'){
  const {run}=await import('./aspiration-evidence.mjs');
  return run(worker,DB);
 }
 if(process.argv[2]==='--outing-context'){
  const {run}=await import('./outing-context.mjs');
  return run(worker,DB);
 }
 if(process.argv[2]==="--intents"){
  const {run}=await import("./product-intents.mjs");
  return run(worker,DB,database,()=>{interruptNext=true;});
 }
 const owner='synthetic-shared';
 const state=()=>database.prepare('SELECT revision,checkpoint_sha256 FROM players WHERE owner=?').get(owner);
 async function request(site,name,args={}){
  const start=performance.now();
  const body=site?{name,args}:{jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}};
  const r=await worker.fetch(new Request('https://example.invalid/'+(site?'play':'mcp'),{
   method:'POST',headers:{origin:'https://example.invalid','oai-authenticated-user-id':owner,'content-type':'application/json'},
   body:JSON.stringify(body)}),{DB});
  const value=await r.json();
  console.log(site?'Site':'MCP',name,r.status,Math.round(performance.now()-start)+'ms',state()?.revision);
  return site?value:value.result;
 }
 const initial=(await request(true,'start_life',{epoch:'initial',seed:1})).result;
 assert.equal(initial.revision,1);
 assert.ok(initial.capacity);
 assert.equal(initial.pending,null);
 const {epoch}=initial;
 if(process.argv[2]==="--promises"){
  const {run}=await import("./promise-guidance.mjs");
  return run(worker,DB,database,()=>{interruptNext=true;});
 }
 await recoveryHints(request,state,epoch,owner);
 await reviewOnly(worker,owner,state,epoch);
 await interleave(request,state,epoch);
 await race(request,state,epoch);
 await roundTrip(worker,owner,epoch,5);
 await cancelPending(request,state,epoch);
 await roomRace(request,state,epoch,DB,owner);
 await schoolRead(request,state,epoch);
 await respectRefusal(request,state,epoch);
 await careBoundary(request,state,epoch,owner);
 await annualRefusal(request,state,epoch,owner);
 await studyChoice(request,state,epoch,owner);
 await readingHour(request,state,epoch,owner);
 await pendingKeep(request,state,epoch,owner);
}

async function schoolRead(request,state,epoch){
 const created=(await request(true,'new_life',{epoch,revision:state().revision,seed:3})).result;
 assert.equal(created.status,'completed');
 for(let i=0;i<5;i++){
  const turn=(await request(true,'play_one_year',{epoch,revision:state().revision,choice_id:'drift'})).result;
  assert.equal(turn.status,'completed');
 }
 const before=state();
 const args={target_id:'father_of_prot_3',topic:'Dad, can we talk about your coaching and the bullying at school?'};
 const site=(await request(true,'relationship_scene',args)).result;
 const chat=(await request(false,'inspect_contact',args)).structuredContent;
 assert.deepEqual(site.topic_evidence,chat.topic_evidence);
 assert.deepEqual(site.topic_evidence.map(r=>r.event_index),[4,3]);
 assert.equal(site.topic_preview.tool,'preview_living_moment');
 assert.deepEqual(state(),before);
 interruptNext=true;
 const job=(await request(true,'play_one_year',{epoch,revision:before.revision,choice_id:'drift'})).result;
 for(const surface of [true,false]){
  const pending=await request(surface,'relationship_scene',args);
  const scene=surface?pending.result:pending.structuredContent;
  assert.equal(scene.pending.job_id,job.job_id);
  assert.deepEqual(scene.choices,[]);
  assert.equal(scene.topic_preview,undefined);
 }
 const cancel=(await request(true,'cancel_pending',{epoch,job_id:job.job_id,base_revision:before.revision,confirmed:true})).result;
 assert.equal(cancel.status,'cancelled');
 assert.deepEqual(state(),before);
 console.log('PASS separate coaching and school evidence, cross-surface pending and cancellation');
}

async function cancelPending(request,state,epoch){
 const before=state();
 interruptNext=true;
 const args={epoch,revision:5,choice_id:'drift'};
 const queued=(await request(false,'play_one_year',args)).structuredContent;
 assert.equal(queued.status,'pending');
 const exact={job_id:queued.job_id,base_revision:5,epoch,confirmed:true};
 const wrong=await request(true,'cancel_pending',{...exact,base_revision:4});
 assert.equal(wrong.ok,false);
 const blocked=(await request(true,'year_plan')).result;
 assert.equal(blocked.pending.job_id,queued.job_id);
 assert.deepEqual(blocked.choices,[]);
 for(const site of [true,false]){
  const pending=await request(site,'relationship_scene',{target_id:'mother_of_prot_1',topic:'bullying'});
  const scene=site?pending.result:pending.structuredContent;
  assert.equal(scene.pending.job_id,queued.job_id);
  assert.deepEqual(scene.choices,[]);
  assert.equal(scene.topic_preview,undefined);
 }
 const cancelled=(await request(true,'cancel_pending',exact)).result;
 assert.equal(cancelled.status,'cancelled');
 const retry=await request(false,'retry_pending',{job_id:queued.job_id,epoch});
 assert.equal(retry.isError,true);
 assert.equal((await request(true,'show_life_card')).result.pending,null);
 assert.deepEqual(before,state());
 console.log('PASS interrupted job, wrong-base rejection, cancellation and late retry');
}

async function recoveryHints(request,state,epoch,owner){
 const before=state(),current={epoch,revision:before.revision},unknown='unsupported_sentinel';
 const jobs=()=>database.prepare('SELECT * FROM jobs WHERE owner=? ORDER BY job_id').all(owner);
 const prior=jobs();
 for(const site of [true,false]){
  for(const [name,args,hint] of [
   [unknown,{},/life_action_catalog.*year_plan/],
   ['preview_life_action',{kind:unknown,parameters:{}},/life_action_catalog/],
   ['play_planned_year',{...current,plan_id:unknown},/year_plan/],
   ['play_planned_year',{...current,plan_id:'drift'},/year_plan/],
   ['play_one_year',{...current,choice_id:unknown},/year_plan/],
  ]){
   const denied=await request(site,name,args);
   assert.equal(site?denied.ok:!denied.isError,false);
   const message=site?denied.error:denied.content[0].text;
   assert.match(message,hint);
   assert.ok(message.length<=500&&!message.includes(unknown)&&!message.includes(owner));
   assert.deepEqual(state(),before);
   assert.deepEqual(jobs(),prior);
  }
 }
 const plans=(await request(false,'year_plan')).structuredContent;
 assert.equal(plans.revision,before.revision);
 assert.ok(plans.choices.length&&!plans.choices.some(c=>c.id==='drift'));
 assert.deepEqual(state(),before);
 console.log('PASS unavailable choices guide fresh reads without substitution, write or job');
}

async function interleave(request,state,epoch){
 const target_id='mother_of_prot_1';
 const original=state();
 const scene=(await request(true,'relationship_scene',{target_id})).result;
 assert.match(scene.proposal_blocker,/18/);
 const question={target_id,topic:'How is baby Nori doing?'};
 const unknown=(await request(true,'relationship_scene',question)).result;
 const brief=(await request(false,'inspect_contact',question)).structuredContent;
 assert.equal(unknown.reply,brief.reply);
 assert.match(brief.reply,/can’t confirm/);
 assert.equal(brief.topic_context,null);
 assert.equal(brief.next_step,null);
 assert.equal(unknown.topic_preview,undefined);
 assert.deepEqual(state(),original);
 const bad=(await request(true,'preview_life_action',{kind:'proposal',parameters:{target_id}})).result;
 assert.equal(bad.error,scene.proposal_blocker);
 assert.deepEqual(state(),original);
 const enabled=(await request(true,'configure_ambient',{epoch,revision:1,mode:'enable'})).result;
 assert.equal(enabled.revision,2);
 const plan=(await request(true,'year_plan')).result;
 const plan_id=plan.choices.find(c=>c.id==='health_focus').id;
 const walk={target_id,activities:['walk'],mode:'social',budget_cents:0};
 const q=(await request(false,'preview_living_moment',walk)).structuredContent;
 assert.equal(q.quoted_cents,0);
 const walkDone=(await request(false,'living_moment_decide',{...walk,epoch,revision:2,offer_digest:q.offer_digest})).structuredContent;
 assert.equal(walkDone.card.moment_receipt.impacts.spent_cents,0);
 assert.equal(walkDone.revision,3);
 const walked=state();
 const evidence={target_id,topic:'walk'};
 const seen=(await request(true,'inspect_contact',evidence)).result;
 const recalled=(await request(false,'relationship_scene',evidence)).structuredContent;
 assert.equal(seen.topic_context.scope,'shared_event');
 assert.deepEqual(seen.topic_context,recalled.topic_context);
 assert.equal(recalled.revision,3);
 assert.deepEqual(state(),walked);
 const site=await request(true,'play_planned_year',{revision:plan.revision,plan_id,epoch});
 assert.equal(site.code,'REVISION_CONFLICT');
 assert.deepEqual([site.offered_revision,site.current_revision],[2,3]);
 assert.deepEqual(state(),walked);
 const old=(await request(false,'year_plan')).structuredContent;
 const rest={kind:'everyday',parameters:{actions:[{kind:'rest',subject:'',minutes:60,amount_cents:0}],budget_cents:0}};
 const preview=(await request(true,'preview_life_action',rest)).result;
 assert.equal(preview.revision,3);
 const write={...rest,epoch,revision:3,offer_digest:preview.offer_digest};
 const done=(await request(true,'life_action_decide',write)).result;
 assert.deepEqual([done.before_revision,done.after_revision],[3,4]);
 assert.ok(done.worker_elapsed_ms>=0);
 const before=state();
 const chat=await request(false,'play_planned_year',{revision:old.revision,plan_id,epoch});
 assert.equal(chat.isError,true);
 assert.match(chat.content[0].text,/REVISION_CONFLICT/);
 assert.equal(chat.structuredContent.current_revision,4);
 assert.equal(chat.structuredContent.offered_revision,3);
 assert.equal((await request(true,'life_action_decide',write)).ok,false);
 const invalid=await request(true,'play_planned_year',{revision:4,epoch,plan_id:'nonexistent'});
 assert.equal(invalid.ok,false);
 assert.equal(invalid.code,undefined);
 assert.deepEqual(state(),before);
}

async function race(request,state,epoch){
 const plan_id='health_focus';
 const fresh=(await request(false,'year_plan')).structuredContent;
 assert.ok(fresh.choices.some(c=>c.id===plan_id));
 const args={epoch,revision:fresh.revision,plan_id};
 const races=await Promise.all([request(true,'play_planned_year',args),request(false,'play_planned_year',args)]);
 const winner=[races[0].result,races[1].structuredContent].find(r=>r?.card?.year_summary);
 assert.equal(winner.after_revision,5);
 assert.equal(winner.before_revision,4);
 assert.ok(winner.engine_ms>=0&&winner.plan_check_ms>=0);
 console.log('Annual local adapter timing (ms)',winner.plan_check_ms,winner.engine_ms,winner.worker_elapsed_ms);
 assert.equal(state().revision,5);
 assert.equal(database.prepare("SELECT COUNT(*) n FROM jobs WHERE status='completed'").get().n,5);
 const card=(await request(true,'show_life_card')).result.card;
 assert.equal(card.year,2001);
 assert.equal(card.year_summary.revision,5);
 assert.ok(card.year_summary.events.some(e=>e.title.startsWith('Achievement:')));
 assert.equal((await request(false,'play_planned_year',args)).isError,true);
 assert.equal(state().revision,5);
}
setImmediate(()=>exercise().finally(()=>database.close()));

async function respectRefusal(request,state,epoch){
 // Continue the same disposable seed 3 from age 10 to the observed adult refusal.
 for(let i=0;i<8;i++){
  const turn=(await request(true,'play_one_year',{epoch,revision:state().revision,choice_id:'drift'})).result;
  assert.equal(turn.card.age,11+i);
 }
 const before=state();
 const walk={target_id:'friend_0_of_prot_3',mode:'social',activities:['walk'],budget_cents:0};
 const quote=(await request(false,'preview_living_moment',walk)).structuredContent;
 assert.equal(quote.response,'decline');
 assert.match(quote.feedback,/current relationship record/);
 assert.deepEqual(state(),before);
 const write={...walk,epoch,revision:before.revision,offer_digest:quote.offer_digest};
 const declined=(await request(true,'living_moment_decide',write)).result;
 assert.equal(declined.card.moment_receipt.response,'decline');
 const saved=state();
 assert.equal(saved.revision,before.revision+1);
 const {target_id}=walk;
 const contact=(await request(false,'inspect_contact',{target_id})).structuredContent;
 assert.equal(contact.outing_boundary.event_index,declined.card.moment_receipt.event_index);
 assert.deepEqual(contact.outing_options.modes,[]);
 assert.equal((await request(false,'living_moment_decide',write)).isError,true);
 assert.deepEqual(state(),saved);
 const args={epoch,revision:saved.revision,target_id,action:'appreciate',evidence:null};
 const result=(await request(false,'relationship_interact',args)).structuredContent;
 assert.equal(result.card.relationship_receipt.impacts.trust_delta,1);
 const final=state();
 assert.equal(final.revision,saved.revision+1);
 assert.equal((await request(true,'relationship_interact',args)).ok,false);
 assert.deepEqual((await request(true,'relationship_scene',{target_id})).result.outing_boundary,contact.outing_boundary);
 assert.deepEqual(state(),final);
 console.log('PASS cross-surface refusal, appreciation, stale retry and boundary persistence');
}

async function pendingKeep(request,state,epoch,owner){
 const start=(await request(true,'new_life',{epoch,revision:state().revision,seed:42})).result;
 assert.equal(start.card.age,5);
 const target_id='mother_of_prot_42';
 const promise=(await request(true,'relationship_interact',{epoch,revision:start.revision,target_id,action:'make_promise',evidence:null})).result;
 const evidence=promise.card.relationship_receipt.event_index;
 const year=(await request(true,'play_one_year',{epoch,revision:promise.revision,choice_id:'drift'})).result;
 const before=state(), job_id='d'.repeat(64);
 const args={revision:year.revision,target_id,action:'keep_promise',evidence};
 database.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES (?,?,?,?,?,'pending')")
  .run(owner,job_id,before.revision,'relationship_interact',JSON.stringify(args));
 const pending=(await request(false,'relationship_scene',{target_id})).structuredContent;
 assert.equal(pending.pending.job_id,job_id);
 assert.deepEqual(pending.choices,[]);
 assert.equal((await request(true,'retry_pending',{epoch,job_id})).result.status,'refused');
 assert.deepEqual(state(),before);
 assert.equal(database.prepare("SELECT COUNT(*) n FROM jobs WHERE owner=? AND status='pending'").get(owner).n,0);
 const walk={target_id,activities:['walk'],mode:'social',budget_cents:0};
 const q=(await request(false,'preview_living_moment',walk)).structuredContent;
 assert.equal(q.response,'accept');
 const done=(await request(true,'living_moment_decide',{epoch,...walk,revision:before.revision,offer_digest:q.offer_digest})).result;
 const fresh={...args,revision:done.revision,epoch};
 const kept=(await request(false,'relationship_interact',fresh)).structuredContent;
 assert.equal(kept.card.relationship_receipt.impacts.social_completion_index,done.card.moment_receipt.event_index);
 const final=state();
 assert.equal(final.revision,before.revision+2);
 assert.equal((await request(true,'relationship_interact',fresh)).ok,false);
 assert.deepEqual(state(),final);
 console.log('PASS old pending keep refused and released, fresh consent, exact acknowledgement and stale replay');
}

async function annualRefusal(request,state,epoch,owner){
 const before=state(),plan_id='bond:friend_0_of_prot_3';
 const site=(await request(true,'year_plan')).result;
 const chat=(await request(false,'year_plan')).structuredContent;
 for(const view of [site,chat])assert.equal(view.choices.some(c=>c.id===plan_id),false);
 assert.deepEqual(state(),before);
 const job_id='e'.repeat(64),args={revision:before.revision,plan_id};
 database.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES (?,?,?,?,?,'pending')")
  .run(owner,job_id,before.revision,'play_planned_year',JSON.stringify(args));
 assert.equal((await request(true,'retry_pending',{epoch,job_id})).result.status,'refused');
 assert.deepEqual(state(),before);
 assert.equal(database.prepare("SELECT COUNT(*) n FROM jobs WHERE owner=? AND status='pending'").get(owner).n,0);
 const replacement={epoch,revision:before.revision,plan_id:'family_time'};
 const turn=(await request(false,'play_planned_year',replacement)).structuredContent;
 const info=turn.card.year_summary.participation;
 assert.equal(info.rule,'annual_contact_v1');
 assert.equal(info.event_index,turn.card.plan_receipt.path_evidence.event_index);
 assert.equal(state().revision,before.revision+1);
 const after=state();
 assert.equal((await request(true,'play_planned_year',replacement)).ok,false);
 assert.deepEqual(state(),after);
 console.log('PASS unavailable legacy annual bond released, unrelated family choice and stale replay');
}

async function careBoundary(request,state,epoch,owner){
 const before=state(),subject='friend_0_of_prot_3';
 const plan={kind:'everyday',parameters:{actions:[{kind:'care_visit',subject,minutes:60,amount_cents:0}],budget_cents:0}};
 const q=(await request(true,'preview_life_action',plan)).result;
 assert.equal(q.outcomes[0].response,'decline');
 assert.match(q.note,/scheduled time/);
 assert.deepEqual(state(),before);
 const write={...plan,revision:q.revision,offer_digest:q.offer_digest,epoch};
 interruptNext=true;
 const pending=(await request(true,'life_action_decide',write)).result;
 assert.equal(pending.status,'pending');
 assert.deepEqual(state(),before);
 const cancelled=(await request(true,'cancel_pending',{epoch,job_id:pending.job_id,base_revision:q.revision,confirmed:true})).result;
 assert.equal(cancelled.status,'cancelled');
 assert.deepEqual(state(),before);
 const done=(await request(false,'life_action_decide',write)).structuredContent;
 const receipt=done.card.life_action_receipt;
 assert.deepEqual(receipt.responses,[{activity:'care_visit',request_index:19,response_index:20,
  recipient_id:subject,scheduled_minutes:60,response:'decline'}]);
 const saved=state();
 assert.equal(saved.revision,before.revision+1);
 assert.equal((await request(true,'life_action_decide',write)).ok,false);
 const refused=(await request(false,'preview_life_action',plan)).structuredContent;
 assert.equal(refused.status,'refused');
 assert.equal(refused.read_only,true);
 assert.match(refused.error,/declined at event #20/);
 assert.equal(refused.offer_digest,undefined);
 // Exact parent preview for seed 3 after the first offer. See natural.py.
 const job_id='b'.repeat(64),offer_digest='1586c6d03f1e9515fb97cc96db3a1bdeb6e19b46505b8f20a948faec21aac156';
 const args={...plan,revision:saved.revision,offer_digest};
 database.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES (?,?,?,?,?,'pending')")
  .run(owner,job_id,saved.revision,'life_action_decide',JSON.stringify(args));
 assert.equal((await request(true,'retry_pending',{epoch,job_id})).result.status,'refused');
 assert.equal(database.prepare("SELECT COUNT(*) n FROM jobs WHERE owner=? AND status='pending'").get(owner).n,0);
 assert.deepEqual(state(),saved);
 console.log('PASS cancelled care, one refusal, replay and old pending released');
}

async function studyChoice(request,state,epoch,owner){
 const before=state();
 const routes=(await request(true,'life_action_catalog')).result.study_options_v1;
 assert.deepEqual((await request(false,'life_action_catalog')).structuredContent.study_options_v1,routes);
 const shared={...routes.social,target_id:routes.contacts[0].target_id};
 const q=(await request(false,'preview_living_moment',shared)).structuredContent;
 assert.deepEqual(q.solo_study_v1,routes.solo);
 const preview=(await request(true,'preview_life_action',routes.solo)).result;
 assert.equal(preview.minutes,60);
 assert.equal(preview.quoted_cents,0);
 assert.deepEqual(state(),before);
 const write={epoch,revision:before.revision,...routes.solo,offer_digest:preview.offer_digest};
 assert.equal((await request(true,'life_action_decide',{...write,epoch:'0'.repeat(32)})).ok,false);
 assert.deepEqual(state(),before);
 interruptNext=true;
 const saved=(await request(true,'living_moment_decide',{...shared,epoch,revision:before.revision,
  offer_digest:q.offer_digest})).result;
 assert.equal(saved.status,'pending');
 for(const site of [true,false]){
  const reply=await request(site,'life_action_catalog');
  const catalog=site?reply.result:reply.structuredContent;
  assert.equal(catalog.pending.job_id,saved.job_id);
  assert.equal(catalog.study_options_v1,undefined);
 }
 const cancel=(await request(true,'cancel_pending',{epoch,job_id:saved.job_id,base_revision:before.revision,confirmed:true})).result;
 assert.equal(cancel.status,'cancelled');
 assert.deepEqual(state(),before);
 const [web,chat]=await Promise.all([request(true,'life_action_decide',write),request(false,'life_action_decide',write)]);
 const receipts=[web.result,chat.structuredContent].filter(r=>r?.card?.life_action_receipt);
 assert.ok(receipts.length>=1);
 for(const item of receipts){
  assert.equal(item.card.life_action_receipt.impacts.minutes,60);
  assert.equal(item.card.life_action_receipt.impacts.spent_cents,0);
 }
 const after=state();
 assert.equal(after.revision,before.revision+1);
 assert.equal(database.prepare("SELECT COUNT(*) n FROM jobs WHERE owner=? AND base_revision=? AND status='completed'")
  .get(owner,before.revision).n,1);
 assert.equal((await request(true,'living_moment_decide',{...shared,epoch,revision:before.revision,
  offer_digest:q.offer_digest})).ok,false);
 assert.deepEqual(state(),after);
 console.log('PASS study catalog, stale epoch, pending suppression, cancellation, solo race and stale social token');
}

async function readingHour(request,state,epoch,owner){
 const before=state();
 const option=(await request(true,'life_action_catalog')).result.reading_hour_v1;
 const plan={kind:option.kind,parameters:option.parameters};
 const q=(await request(false,'preview_life_action',plan)).structuredContent;
 assert.equal(q.reading_hour_v1.settled,false);
 assert.equal(q.minutes,60);
 assert.equal(q.quoted_cents,0);
 assert.deepEqual(state(),before);
 const write={epoch,...plan,revision:before.revision,offer_digest:q.offer_digest};
 assert.equal((await request(true,'life_action_decide',{...write,epoch:'0'.repeat(32)})).ok,false);
 interruptNext=true;
 const job=(await request(true,'life_action_decide',write)).result;
 assert.equal(job.status,'pending');
 const blocked=(await request(false,'life_action_catalog')).structuredContent;
 assert.equal(blocked.pending.job_id,job.job_id);
 assert.equal(blocked.reading_hour_v1,undefined);
 assert.equal((await request(true,'preview_life_action',plan)).result.pending.job_id,job.job_id);
 const result=(await request(true,'cancel_pending',{epoch,job_id:job.job_id,base_revision:before.revision,confirmed:true})).result;
 assert.equal(result.status,'cancelled');
 assert.deepEqual(state(),before);
 const pair=await Promise.all([request(true,'life_action_decide',write),request(false,'life_action_decide',write)]);
 const receipts=[pair[0].result,pair[1].structuredContent].filter(r=>r?.card?.life_action_receipt);
 assert.ok(receipts.length>=1);
 for(const item of receipts){
  const r=item.card.life_action_receipt.reading_hour_v1;
  assert.equal(r.outcome,q.reading_hour_v1.outcome);
  assert.equal(r.settled,true);
  assert.equal(r.completion_index,r.step_index+1);
  assert.equal(r.cost_cents,0);
  assert.equal(r.minutes,60);
 }
 const after=state();
 assert.equal(after.revision,before.revision+1);
 assert.equal(database.prepare("SELECT COUNT(*) n FROM jobs WHERE owner=? AND base_revision=? AND status='completed'")
  .get(owner,before.revision).n,1);
 assert.equal((await request(true,'life_action_catalog')).result.reading_hour_v1,undefined);
 assert.equal((await request(true,'life_action_decide',write)).ok,false);
 assert.deepEqual(state(),after);
 console.log('PASS reading hour epoch, pending, cancellation, one settlement, retry and cap');
}


async function reviewOnly(worker,owner,state,epoch){
 const before=state(),host='https://example.invalid';
 async function read(name,args={}){
  const body={jsonrpc:'2.0',id:1,...(name==='tools/list'?{method:name}:
   {method:'tools/call',params:{name,arguments:args}})};
  const res=await worker.fetch(new Request(host+'/mcp',{method:'POST',
   headers:{origin:host,'content-type':'application/json','oai-authenticated-user-id':owner},
   body:JSON.stringify(body)}),{DB,AETHERWEAVE_MCP_READ_ONLY:'1'});
  const {result}=await res.json();
  assert.deepEqual(state(),before);
  if(name==='tools/list')return result.tools.map(t=>t.name);
  if(name==='play_planned_year'){
   assert.equal(result.isError,true);
   assert.match(result.content[0].text,/Browser review required/);
   return;
  }
  const view=result.structuredContent;
  assert.equal(view.mcp_write_policy,'browser_review_only');
  assert.deepEqual(JSON.parse(result.content[0].text),view);
  return view;
 }
 const names=await read('tools/list');
 assert.ok(!names.includes('play_planned_year'));
 for(const name of ['show_life_card','recap_life','open_dashboard']){
  const view=await read(name),guide=(view.card??view).next_year;
  assert.ok(names.includes(guide.shortlist_tool)&&names.includes(guide.all_plans_tool));
  assert.equal(guide.commit_tool,undefined);
  assert.match(guide.instruction,/same signed-in Site/);
 }
 const voice=await read('voice_plan');
 assert.match(voice.commit_instruction,/same signed-in Site/);
 const catalog=await read('life_action_catalog');
 assert.ok(catalog.existing_routes.length&&catalog.existing_routes.every(r=>r.preview&&!r.commit));
 const contact=(await read('relationship_contacts')).contacts[0];
 assert.match((await read('inspect_contact',{target_id:contact.id})).commit_instruction,/Read-only chat/);
 await read('play_planned_year',{epoch,revision:before.revision,plan_id:voice.choices[0].id});
 assert.equal(database.prepare("SELECT COUNT(*) n FROM jobs WHERE owner=? AND status='pending'").get(owner).n,0);
 console.log('PASS review-only MCP guidance matches visible tools and refuses writes');
}

// Drive the actual browser handler through the Worker, including its raw JSON parser.
async function ambiguousRestore(worker,save){
 const nodes=new Map(),host='https://example.invalid',owner='synthetic-ambiguous';
 const get=id=>{
  if(!nodes.has(id))nodes.set(id,{dataset:{}});
  return nodes.get(id);
 };
 const replies=[];
 const context=vm.createContext({document:{getElementById:get,querySelectorAll:()=>[]},
  performance,setInterval,clearInterval,AbortSignal,crypto,TextDecoder,confirm:()=>true,
  fetch:async(path,opts)=>{
   assert.equal(path,'/save/import');
   const request=new Request(host+path,{...opts,headers:{...opts.headers,origin:host,
    'oai-authenticated-user-id':owner}});
   const r=await worker.fetch(request,{DB});
   replies.push(await r.clone().json());
   return r;
  }});
 const marker=script.lastIndexOf("run('show_life_card');");
 assert.ok(marker>0);
 vm.runInContext(script.slice(0,marker),context,{timeout:3600000});
 const checkpoint=JSON.stringify(save);
 for(const prefix of ['"revision":999,','"revi\\u0073ion":999,']){
  vm.runInContext("current={stage:'start',epoch:'initial'}",context);
  get('save-file').files=[new Blob(['{'+prefix+checkpoint.slice(1)])];
  await get('restore').onclick();
  const result=replies.at(-1);
  assert.equal(result?.ok,false,'An ambiguous selected file reached restore as valid');
  assert.match(result.error,/Duplicate portable request key/);
  assert.equal(database.prepare('SELECT revision FROM players WHERE owner=?').get(owner),undefined);
 }
 assert.equal(replies.length,2);
 console.log('PASS browser preserves literal and escaped duplicate keys for Worker rejection');
}
