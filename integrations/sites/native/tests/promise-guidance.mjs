// Actual Worker routes with the shared-surfaces in-memory reference adapter.
import assert from 'node:assert/strict';
const target_id='mother_of_prot_83721';
function client(worker,DB,owner){
 return async (name,args={},chat=false,refuse=false)=>{
  const body=chat?{jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}}:{name,args};
  const r=await worker.fetch(new Request('https://example.invalid/'+(chat?'mcp':'play'),{
   method:'POST',headers:{origin:'https://example.invalid','oai-authenticated-user-id':owner,
    'content-type':'application/json'},body:JSON.stringify(body)}),{DB});
  const v=await r.json();
  assert.equal(chat?v.result.isError:!v.ok,refuse,name);
  return chat?v.result.structuredContent:v.result;
 };
}
async function outing(call,epoch,revision,activity){
 const args={target_id,activities:[activity],mode:'social',budget_cents:0};
 const preview=await call('preview_living_moment',args,true);
 assert.equal(preview.quoted_cents,0);
 assert.equal(preview.response,'accept');
 const result=await call('living_moment_decide',{...args,revision,epoch,offer_digest:preview.offer_digest});
 assert.match(result.promise_review,/living_moment_status/);
 return result;
}
async function due(call){
 const {epoch}=await call('start_life',{seed:83721,epoch:'initial'});
 assert.equal((await outing(call,epoch,1,'walk')).revision,2);
 const made=await call('relationship_interact',{revision:2,epoch,target_id,action:'make_promise',evidence:null},true);
 assert.equal(made.card.relationship_receipt.event_index,3);
 assert.equal((await call('year_plan')).due_promises,undefined);
 await call('play_planned_year',{revision:3,epoch,plan_id:'health_focus'});
 return epoch;
}
async function reads(call){
 const annual=await call('year_plan');
 const id='bond:'+target_id;
 assert.match(annual.choices.find(c=>c.id===id).tradeoff,/Annual bonding cannot keep/);
 for(const args of [{target_id},{target_id,focus:'family'},{plan_id:id},
   {target_id,objective:'relationship'},{contact_name:'Meera Rivera',objective:'family'}]){
  const v=await call('voice_plan',args,true);
  assert.equal(v.moment.evidence.event_index,3);
  assert.match(v.spoken_summary,/separately acknowledge/);
  if(!args.objective)assert.equal(v.contact_context.plan_targets_contact,true);
 }
 const other=await call('voice_plan',{target_id,plan_id:'health_focus'});
 assert.equal(other.contact_context.plan_targets_contact,false);
 assert.match(other.spoken_summary,/Promise #3/);
 assert.equal((await call('show_life_card')).card.revision,4);
}
async function acknowledge(call,epoch,interrupt){
 const args={revision:5,epoch,target_id,action:'keep_promise',evidence:3};
 const view=await call('living_moment_status',{},true);
 assert.equal(view.due_promises[0].completion_index,9);
 const offer=await call('relationship_scene',{target_id});
 assert.equal(offer.choices.find(c=>c.id==='keep_promise').completion_index,9);
 await call('relationship_interact',{...args,evidence:9},false,true);
 interrupt();
 const queued=await call('relationship_interact',args);
 assert.equal(queued.status,'pending');
 assert.ok((await call('living_moment_status')).pending);
 const retry={epoch,job_id:queued.job_id};
 assert.equal((await call('retry_pending',retry,true)).revision,6);
 await call('retry_pending',retry,false,true);
 await call('relationship_interact',args,true,true);
 assert.equal((await call('year_plan')).due_promises,undefined);
}
export async function run(worker,DB,db,interrupt){
 await pendingProjection(worker,DB);
 await contextChecks(worker,DB,db);
 for(const path of ['bond','park','keep','close']){
  const owner='promises-'+path,call=client(worker,DB,owner);
  const epoch=await due(call);
  if(path==='bond')await reads(call);
  let revision=4;
  if(path==='park'||path==='keep'){
   await outing(call,epoch,revision++,'park');
   const v=await call('voice_plan',{target_id},true);
   assert.match(v.spoken_summary,/Outing #9 is complete/);
   if(path==='keep'){await acknowledge(call,epoch,interrupt);revision++;}
  }
  if(path==='close')await call('relationship_interact',{epoch,target_id,action:'close_promise',revision:revision++,evidence:3});
  const result=await call('play_planned_year',{epoch,revision,plan_id:path==='bond'?'bond:'+target_id:'health_focus'});
  assert.equal(result.revision,revision+1);
  const raw=db.prepare('SELECT checkpoint FROM players WHERE owner=?').get(owner).checkpoint;
  const events=JSON.parse(JSON.parse(raw).active).world.event_log;
  const links=events.filter(e=>e.cause_id===3&&e.tags[0]==='living_relationship');
  assert.equal(links.length,1);
  assert.equal(links[0].tags[1],({keep:'kept',close:'cancelled'})[path]??'missed');
  if(path==='keep'){
   assert.equal(links[0].impacts.social_completion_index,9);
   assert.equal(links[0].impacts.trust_delta,8);
  }
  console.log('PASS',path,'revision',result.revision,links[0].tags[1]);
 }
}

async function contextChecks(worker,DB,db){
 const owner='context-9037',call=client(worker,DB,owner);
 const {epoch}=await call('start_life',{seed:9037,epoch:'initial'});
 const child=await call('relationship_scene',{target_id:'mother_of_prot_9037'});
 assert.match(child.social_blocker,/local outings separately/);
 assert.ok(child.outing_options.activities.includes('walk'));
 const laptop=await call('preview_life_action',{kind:'everyday',parameters:{budget_cents:100000,
  actions:[{kind:'buy_asset',subject:'laptop',minutes:60,amount_cents:0}]}},true);
 assert.match(laptop.error,/age 18/);
 for(let revision=1;revision<=15;revision++){
  await call('play_planned_year',{epoch,revision,plan_id:revision===14?'education_study':'health_focus'});
  if(revision===14){
   const now=await call('recap_life',{},true);
   assert.equal(now.story_period,'Now 2014, age 19. The following recap describes 2013.');
   const raw=db.prepare('SELECT checkpoint FROM players WHERE owner=?').get(owner).checkpoint;
   const events=JSON.parse(JSON.parse(raw).active).world.event_log;
   assert.deepEqual(events.slice(36,38).map(e=>[e.origin,e.title]),[
    ['agent:dating','Started dating Haruki Bukharin'],['agent:religion','Embraced Hinduism']]);
  }
 }
 const target_id='sibling_0_of_prot_9037';
 const scene=()=>call('relationship_scene',{target_id});
 const canPromise=x=>x.choices.some(c=>c.id==='make_promise');
 assert.ok(canPromise(await scene()));
 await call('relationship_interact',{epoch,revision:16,target_id,action:'appreciate',evidence:null});
 const args={target_id,activities:['walk'],mode:'social',budget_cents:0};
 const q=await call('preview_living_moment',args);
 assert.equal(q.response,'accept');
 await call('living_moment_decide',{...args,epoch,revision:17,offer_digest:q.offer_digest});
 const spent=await scene();
 assert.equal(canPromise(spent),false);
 assert.match(spent.promise_note,/used in 2015/);
 await call('play_planned_year',{epoch,revision:18,plan_id:'health_focus'});
 assert.ok(canPromise(await scene()));
 console.log('PASS seed 9037 child restrictions, prior-year recap, automatic identity control and spent interaction');
}

// Run only in the disposable reference or Miniflare database.
export async function pendingProjection(worker,DB){
 const owner='synthetic-promise-pending',call=client(worker,DB,owner);
 const epoch=await due(call);
 await outing(call,epoch,4,'park');
 const state=id=>DB.prepare('SELECT * FROM players WHERE owner=?').bind(id).first();
 const job=()=>DB.prepare('SELECT * FROM jobs WHERE owner=? AND base_revision=5').bind(owner).first();
 const before=await state(owner);
 assert.equal(before.revision,5);
 const args={action:'keep_promise',evidence:3,revision:5,target_id};
 const job_id='b'.repeat(64);
 const inserted=await DB.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES(?,?,5,'relationship_interact',?,'pending')")
  .bind(owner,job_id,JSON.stringify(args)).run();
 assert.equal(inserted.meta.changes,1);
 const reserved=await job();
 for(const name of ['living_moment_status','year_plan']){
  for(const chat of [false,true]){
   const result=await call(name,{},chat);
   assert.equal(result.pending.job_id,job_id);
   assert.deepEqual(result.choices,[]);
   assert.equal(Object.hasOwn(result,'due_promises'),false,name);
   assert.doesNotMatch(JSON.stringify(result),/keep_promise/);
  }
 }
 assert.deepEqual(await state(owner),before);
 assert.deepEqual(await job(),reserved);
 assert.equal((await call('retry_pending',{epoch,job_id},true)).revision,6);
 const after=await state(owner),done=await job();
 assert.equal(done.result_sha256,after.checkpoint_sha256);
 assert.equal(done.status,'completed');
 await call('retry_pending',{epoch,job_id},false,true);
 await call('relationship_interact',{epoch,...args},true,true);
 assert.deepEqual(await state(owner),after);
 assert.deepEqual(await job(),done);
 const control='synthetic-promise-direct',direct=client(worker,DB,control);
 const generation=await due(direct);
 await outing(direct,generation,4,'park');
 assert.equal((await state(control)).checkpoint,before.checkpoint);
 await direct('relationship_interact',{epoch:generation,...args});
 assert.equal((await state(control)).checkpoint,after.checkpoint);
 const events=JSON.parse(JSON.parse(after.checkpoint).active).world.event_log;
 const kept=events.filter(e=>e.cause_id===3&&e.tags.includes('kept'));
 assert.equal(kept.length,1);
 assert.equal(kept[0].impacts.social_completion_index,9);
 console.log('PASS pending projections and exact retry',after.checkpoint_sha256);
}
