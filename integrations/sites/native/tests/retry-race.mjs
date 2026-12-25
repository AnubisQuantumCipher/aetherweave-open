// One injected scheduling point, no fake query results or edits to player data.
import assert from 'node:assert/strict';

function delayed(db,advance){
 let armed=true;
 return {...db,prepare(sql){
  const statement=db.prepare(sql);
  if(!armed||!sql.startsWith('SELECT job_id,base_revision,action,args_json,status,result_sha256'))return statement;
  armed=false;
  return {bind(...args){
   const query=statement.bind(...args);
   return {...query,async first(){
    const pending=await query.first();
    assert.equal(pending.status,'pending');
    await advance();
    return pending;
   }};
  }};
 }};
}

async function delayedCase(worker,DB,database,interrupt,advanceAgain){
 const owner=advanceAgain?'synthetic-delayed':'synthetic-same';
 const origin='https://example.invalid';
 async function play(name,args,db=DB){
  const r=await worker.fetch(new Request(origin+'/play',{method:'POST',
   headers:{origin,'content-type':'application/json','oai-authenticated-user-id':owner},
   body:JSON.stringify({name,args})}),{DB:db});
  return r.json();
 }
 const {epoch}=(await play('start_life',{seed:1,epoch:'initial'})).result;
 interrupt();
 const pending=(await play('play_one_year',{choice_id:'drift',revision:1,epoch})).result;
 assert.equal(pending.status,'pending');
 const retry={epoch,job_id:pending.job_id};
 let winner,later;
 const db=delayed(DB,async()=>{
  winner=(await play('retry_pending',retry)).result;
  if(advanceAgain)later=(await play('play_one_year',{choice_id:'drift',revision:2,epoch})).result;
 });
 const reply=await play('retry_pending',retry,db);
 assert.equal(winner.job_id,retry.job_id);
 assert.equal(winner.revision,2);
 if(!advanceAgain){
  assert.equal(reply.ok,true);
  assert.equal(reply.result.job_id,winner.job_id);
  assert.equal(reply.result.checkpoint_sha256,winner.checkpoint_sha256);
  assert.deepEqual(reply.result.card,winner.card);
  assert.deepEqual([reply.result.before_revision,reply.result.after_revision],[1,2]);
  console.log(JSON.stringify({sameJob:true,revision:reply.result.revision}));
  return;
 }
 assert.equal(later.revision,3);
 assert.notEqual(later.job_id,winner.job_id);
 const row=database.prepare('SELECT last_job,revision,checkpoint_sha256 FROM players WHERE owner=?').get(owner);
 assert.deepEqual([row.revision,row.last_job,row.checkpoint_sha256],[3,later.job_id,later.checkpoint_sha256]);
 console.log(JSON.stringify({race:{actual:winner.revision,reported:reply.result?.revision,
  originalJob:reply.result?.job_id===winner.job_id,laterHash:reply.result?.checkpoint_sha256===later.checkpoint_sha256,
  before:winner.before_revision,after:winner.after_revision,error:reply.error}}));
 assert.equal(reply.ok,false);
 assert.match(reply.error,/Read the current life/);
 assert.deepEqual([winner.before_revision,winner.after_revision],[1,2]);
}

export async function retryRace(worker,DB,database,interrupt){
 await delayedCase(worker,DB,database,interrupt,true);
 await delayedCase(worker,DB,database,interrupt,false);
}
