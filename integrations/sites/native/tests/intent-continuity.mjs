// Native and reference Shared acceptance, using synthetic worlds only.
import assert from 'node:assert/strict';
const IRIS='friend_0_of_prot_6162',NOA='friend_1_of_prot_6162',ZARA='peer_2007_1';
const cases=[
 ['walk',IRIS,'walk',0,'accept','dec788dd1aebb8827cc69d9d06eb170ef09bc9129129310f3c5137b362d755dd'],
 ['decline',NOA,'coffee',1200,'decline','257af15e02e38f6237d3c6209c01ec4bde877c11a382ca03adf1c04eba7a70ae'],
 ['counter',ZARA,'museum',3000,'alternative','c9aa147ae79b89bfc861f8ff20896738e4bc4e7fab550c88840a0911e9f5b34e']
];
const agenda=(target_id,activity,budget_cents=0)=>({target_id,activities:[activity],mode:'social',budget_cents});
const work=minutes=>({kind:'everyday',parameters:{actions:[{kind:'work',subject:'',minutes,amount_cents:0},{kind:'pay_bill',subject:'utilities',minutes:15,amount_cents:12000}],budget_cents:12000}});
export async function run(worker,DB,profile='shared'){
 assert.ok(['shared','private'].includes(profile));
 for(const [label,person,activity,budget,response,expected] of cases){
  const owner='synthetic-intent-'+label;
  const state=()=>DB.prepare('SELECT revision,checkpoint_sha256,card_json,last_job,(SELECT count(*) FROM jobs WHERE owner=?) AS jobs FROM players WHERE owner=?').bind(owner,owner).first();
  const pending=async()=> (await DB.prepare("SELECT count(*) AS n FROM jobs WHERE owner=? AND status='pending'").bind(owner).first()).n;
  let epoch;
  async function raw(name,args={},chat=true,id=owner){
   assert.ok(chat||profile==='shared');
   const body=chat?{jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}}:{name,args};
   const r=await worker.fetch(new Request('https://example.invalid/'+(chat?'mcp':'play'),{
    method:'POST',headers:{origin:'https://example.invalid','oai-authenticated-user-id':id,'content-type':'application/json'},body:JSON.stringify(body)}),{DB});
   const v=await r.json(),value=chat?v.result?.structuredContent:v.result,error=chat?(v.error?.message??v.result?.content?.[0]?.text):v.error;
   return {value,error,failed:!!(chat?(v.error||v.result?.isError):!v.ok),raw:v};
  }
  async function call(name,args={},chat=true){const x=await raw(name,args,chat);assert.ok(!x.failed,name+' '+JSON.stringify(x.raw).slice(0,700));return x.value;}
  async function rejected(name,args={},chat=true,pattern=null,id=owner){
   const x=await raw(name,args,chat,id);assert.ok(x.failed||x.value?.status==='refused'||x.value?.error,name+' accepted unexpectedly '+JSON.stringify(x.raw).slice(0,500));
   if(pattern)assert.match(x.value?.error??x.error??JSON.stringify(x.raw),pattern);
   assert.equal(x.value?.offer_digest,undefined);return x;
  }
  const mut=(args,revision)=>({...args,revision,...(profile==='shared'?{epoch}:{})});
  const start=await call('start_life',{seed:6162,...(profile==='shared'?{epoch:'initial'}:{})});
  epoch=start.epoch;
  for(let r=1;r<14;r++){const x=await call('play_planned_year',mut({plan_id:'health_focus'},r));assert.equal(x.revision,r+1);}
  await call('play_planned_year',mut({plan_id:'career_push'},14));
  let before=await state();assert.equal(before.checkpoint_sha256,'a5c8a15d44bac334a900aee332ae9f822f782671fb2649bfdefa007f429471fa');
  const cat=await call('life_action_catalog');assert.match(cat.kinds[0].step_contract,/480 minutes/);
  assert.match(cat.kinds[0].step_contract,/preview_living_moment/);
  await rejected('preview_life_action',work(480),true,/480 minutes/);
  const mixed=work(240);mixed.parameters.actions.push({kind:'walk',subject:IRIS,minutes:45,amount_cents:0});
  await rejected('preview_life_action',mixed,true,/preview_living_moment/);
  const old=await call('preview_living_moment',agenda(IRIS,'walk'));
  const q=await call('preview_life_action',work(240));assert.equal(q.quoted_cents,12000);assert.match(q.pay_timing,/No cash/);
  assert.deepEqual(await state(),before);
  // Changing work minutes cannot use the old exact digest.
  await rejected('life_action_decide',mut({...work(180),offer_digest:q.offer_digest},15));
  assert.equal((await state()).checkpoint_sha256,before.checkpoint_sha256);
  assert.equal(await pending(),0);
  const done=await call('life_action_decide',mut({...work(240),offer_digest:q.offer_digest},15));
  assert.equal(done.revision,16);
  before=await state();assert.equal(before.checkpoint_sha256,'d29b2a13104d101a570974ea9401161920e29b05d2a27dc0844401f61704cdb6');
  assert.equal((await call('life_action_catalog')).kinds[0].availability.contracts.invoice_remaining_cents.utilities,0);
  // An insufficient budget did not invite the contact; previews/cancellation don't change a single row.
  for(const chat of profile==='shared'?[true,false]:[true]){
   await rejected('preview_living_moment',agenda(NOA,'coffee',1199),chat,/spending cap.*No invitation was sent/);
   const offer=await call('preview_living_moment',agenda(person,activity,budget),chat);
   assert.equal(offer.response,response);assert.equal(offer.quoted_cents,budget);
   if(response!=='accept'){assert.equal(offer.predicted_spend_cents,0);assert.equal(offer.predicted_outing_minutes,0);}
   if(response==='alternative'){assert.match(offer.note,/Neither outing happens/);assert.deepEqual(offer.alternative_activities,['walk']);}
  }
  assert.deepEqual(await state(),before);
  await rejected('living_moment_decide',mut({...agenda(IRIS,'walk'),offer_digest:old.offer_digest},16));
  assert.equal((await state()).checkpoint_sha256,before.checkpoint_sha256);assert.equal(await pending(),0);
  const offer=await call('preview_living_moment',agenda(person,activity,budget));
  if(label==='walk'){
   const original=await state(),job_id='b'.repeat(64);
   const args=mut({...agenda(person,activity,budget),offer_digest:offer.offer_digest},16);
   const inserted=await DB.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES(?,?,16,'living_moment_decide',?,'pending')").bind(owner,job_id,JSON.stringify(args)).run();
   assert.equal(inserted.meta.changes,1);
   const held=await call('preview_living_moment',agenda(person,activity,budget));assert.equal(held.pending.job_id,job_id);assert.equal(held.offer_digest,undefined);
   assert.equal((await state()).checkpoint_sha256,original.checkpoint_sha256);
   // Remove only the synthetic pending fixture; no actual job is committed.
   const removed=await DB.prepare("DELETE FROM jobs WHERE owner=? AND job_id=? AND status='pending'").bind(owner,job_id).run();assert.equal(removed.meta.changes,1);
   assert.deepEqual(await state(),original);
  }
  // An unauthenticated foreign owner's request cannot settle our preview.
  await rejected('living_moment_decide',mut({...agenda(person,activity,budget),offer_digest:offer.offer_digest},16),true,null,'synthetic-foreign');
  assert.equal((await state()).checkpoint_sha256,before.checkpoint_sha256);
  const result=await call('living_moment_decide',mut({...agenda(person,activity,budget),offer_digest:offer.offer_digest},16),profile==='private'||label!=='counter');
  assert.equal(result.revision,17);const after=await state();assert.equal(after.checkpoint_sha256,expected);assert.equal(await pending(),0);
  const receipt=JSON.parse(after.card_json).moment_receipt;assert.equal(receipt.response,response);assert.equal(receipt.phase,response==='accept'?'completed':'response');
  if(response==='decline'){
   await rejected('preview_living_moment',agenda(NOA,'walk'),true,/response #50.*No more outings/);
   assert.equal((await call('preview_living_moment',agenda(IRIS,'walk'))).response,'accept');
  }
  if(response==='alternative'){const fresh=await call('preview_living_moment',agenda(ZARA,'walk'));assert.equal(fresh.response,'accept');assert.notEqual(fresh.offer_digest,offer.offer_digest);}
  assert.deepEqual(await state(),after);
  await rejected('living_moment_decide',mut({...agenda(person,activity,budget),offer_digest:offer.offer_digest},16));
  assert.equal((await state()).checkpoint_sha256,expected);assert.equal(await pending(),0);
  console.log('PASS',profile,label,after.revision,expected,'receipt',response);
 }
}
