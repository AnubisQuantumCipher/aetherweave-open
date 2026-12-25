// Fresh requests against the reference Worker's isolated SQLite database.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const owner='synthetic-resume';
function client(worker,DB,who=owner){
 return async(name,args={},chat=false)=>{
  const body=chat?{jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}}:{name,args};
  const r=await worker.fetch(new Request('https://example.invalid/'+(chat?'mcp':'play'),{
   method:'POST',headers:{origin:'https://example.invalid','oai-authenticated-user-id':who,
    'content-type':'application/json'},body:JSON.stringify(body)}),{DB});
  const v=await r.json();
  assert.equal(chat?v.result.isError:!v.ok,false,name+' '+(v.error??''));
  return chat?v.result.structuredContent:v.result;
 };
}

async function prepare(call){
 const {epoch}=await call('start_life',{epoch:'initial',seed:6162});
 for(let revision=1;revision<=14;revision++){
  const r=await call('play_planned_year',{epoch,revision,plan_id:revision===14?'career_push':'health_focus'});
  assert.equal(r.revision,revision+1);
 }
 const action={kind:'course',subject:'bookkeeping',minutes:480,amount_cents:0};
 const args={kind:'everyday',parameters:{actions:[action],budget_cents:2500}};
 const q=await call('preview_life_action',args,true);
 const course=await call('life_action_decide',{epoch,revision:15,...args,offer_digest:q.offer_digest});
 assert.equal(course.card.life_action_receipt.event_index,47);
 for(const [revision,target_id,activity,budget_cents,response] of [
  [16,'friend_1_of_prot_6162','park',0,'decline'],
  [17,'peer_2007_1','museum',3000,'alternative'],
  [18,'friend_0_of_prot_6162','study',0,'accept']]){
  const plan={target_id,activities:[activity],mode:'social',budget_cents};
  const offer=await call('preview_living_moment',plan,true);
  assert.equal(offer.response,response);
  const result=await call('living_moment_decide',{...plan,epoch,revision,offer_digest:offer.offer_digest});
  assert.equal(result.card.moment_receipt.response,response);
 }
 return epoch;
}

async function checkReads(call){
 for(const chat of [true,false]){
  const h=await call('read_life_history',{year:2014},chat);
  assert.deepEqual(h.events.map(e=>e.event_index),[54,53,52,51,50,49]);
  assert.equal(h.searched_recent_events,6);
  assert.equal(h.earlier_events_unchecked,true);
  assert.match(h.history_note,/life_journal/);
  const absent=await call('read_life_history',{person:'Nobody Here'},chat);
  assert.deepEqual(absent.events,[]);
  assert.equal(absent.searched_recent_events,55);
  assert.equal(absent.earlier_events_unchecked,false);
 }
 let cursor;
 for(let i=0;i<5;i++){
  const page=await call('life_journal',cursor?{cursor}:{},true);
  assert.equal(page.revision,19);
  const course=page.events.find(e=>e.event_index===46);
  if(course){
   assert.match(course.description,/bookkeeping/);
   return;
  }
  cursor=page.next_cursor;
  assert.ok(cursor);
 }
 assert.fail('Missing course');
}

async function legacy(DB){
 // Exercise only the legacy template's read code. Never create a signing key.
 const file=new URL('../../worker/index.template.js',import.meta.url);
 const source=readFileSync(file,'utf8').replace('__PUBLIC_JWK__','null');
 const {callTool}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
 const history=await callTool(DB,owner,'read_life_history',{year:2014});
 assert.equal(history.searched_recent_events,6);
 assert.equal(history.earlier_events_unchecked,true);
 assert.doesNotMatch(history.history_note,/life_journal/);
}

export async function run(worker,DB,interrupt){
 const epoch=await prepare(client(worker,DB));
 const call=client(worker,DB);
 const saved=()=>DB.prepare('SELECT revision,checkpoint,checkpoint_sha256,card_json,last_job FROM players WHERE owner=?').bind(owner).first();
 const before=await saved();
 assert.equal(before.revision,19);
 await checkReads(call);
 await legacy(DB);
 assert.deepEqual(await saved(),before);
 assert.deepEqual((await client(worker,DB,'other-user')('read_life_history',{},true)).events,[]);
 const args={kind:'everyday',parameters:{actions:[{kind:'pay_bill',subject:'communications',
   minutes:15,amount_cents:4500}],budget_cents:4500}};
 const q=await call('preview_life_action',args);
 assert.equal(q.revision,19);
 // Separate intervention control. Only after an explicit new choice.
 interrupt();
 const job=await call('life_action_decide',{...args,revision:19,offer_digest:q.offer_digest,epoch});
 assert.equal(job.status,'pending');
 const recap=await call('recap_life',{},true);
 assert.match(recap.resume_note,/Pending work is not proof of completion/);
 assert.equal(recap.pending.job_id,job.job_id);
 assert.equal(recap.revision,19);
 const h=await call('read_life_history',{},true);
 assert.equal(h.events[0].event_index,54);
 assert.deepEqual(await saved(),before);
 const r=await call('cancel_pending',{epoch,job_id:job.job_id,base_revision:19,confirmed:true});
 assert.equal(r.status,'cancelled');
 assert.equal((await call('recap_life',{},true)).pending,null);
 assert.deepEqual(await saved(),before);
 console.log('PASS resume, older evidence, owner isolation, pending and cancel',before.checkpoint_sha256);
}
