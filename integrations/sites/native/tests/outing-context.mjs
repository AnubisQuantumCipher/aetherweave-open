// Synthetic Worker and disposable database supplied by shared-{surfaces,native}.
import assert from 'node:assert/strict';
const owner='synthetic-outing-context';
const target_id='peer_2001_0';
const old='16f7f13343f2b6556caee1371d37ff28906541add15d3350c2a657cb23e57de7';
const agenda=(id,activity)=>({target_id:id,activities:[activity],mode:'social',budget_cents:0});
function client(worker,DB){
 return async(name,args={},chat=false)=>{
  const body=chat?{jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}}:{name,args};
  const r=await worker.fetch(new Request('https://example.invalid/'+(chat?'mcp':'play'),{
   method:'POST',headers:{origin:'https://example.invalid','oai-authenticated-user-id':owner,
    'content-type':'application/json'},body:JSON.stringify(body)}),{DB});
  const v=await r.json();
  // The reference harness returns an inert refusal value; the actual hosted
  // profile exposes the same refusal through the Site/MCP error envelope.
  const failed=chat?v.result.isError:!v.ok;
  if(failed&&name==='preview_living_moment'){
   const error=chat?v.result.content[0].text:v.error;
   assert.match(error,/A child and an adult need a recorded family, mentoring or childhood friendship connection for an outing/);
   assert.match(error,/No invitation was sent/);
   assert.equal(chat?v.result.structuredContent?.offer_digest:v.result?.offer_digest,undefined);
   return {error};
  }
  assert.equal(failed,false,name+' '+(v.error??''));
  return chat?v.result.structuredContent:v.result;
 };
}
async function childhood(call){
 const {epoch}=await call('start_life',{seed:714289,epoch:'initial'});
 let revision=1;
 for(const role of ['mother','father']){
  const id=role+'_of_prot_714289',args=agenda(id,'walk');
  const q=await call('preview_living_moment',args,true);
  assert.equal(q.response,'accept');
  const done=await call('living_moment_decide',{...args,revision,epoch,offer_digest:q.offer_digest});
  assert.equal(done.revision,++revision);
  const thank=await call('relationship_interact',{target_id:id,action:'appreciate',evidence:null,epoch,revision});
  assert.equal(thank.revision,++revision);
 }
 for(let i=0;i<3;i++){
  const year=await call('play_planned_year',{revision,epoch,plan_id:'health_focus'});
  assert.equal(year.revision,++revision);
 }
 assert.equal(revision,8);
 return epoch;
}
async function blocked(call){
 for(const id of [target_id,'peer_2002_0']){
  for(const chat of [false,true]){
   const scene=await call(chat?'inspect_contact':'relationship_scene',{target_id:id},chat);
   assert.deepEqual(scene.outing_options.modes,[]);
   assert.match(scene.outing_options.blocker,/recorded family/);
   assert.ok(!scene.choices.some(c=>c.id==='make_promise'));
   const q=await call('preview_living_moment',agenda(id,chat?'study':'park'),chat);
   assert.equal(q.offer_digest,undefined);
   assert.match(q.error,/No invitation was sent/);
  }
 }
}
export async function run(worker,DB){
 const call=client(worker,DB),epoch=await childhood(call);
 const saved=()=>DB.prepare('SELECT revision,checkpoint_sha256,card_json,last_job FROM players WHERE owner=?').bind(owner).first();
 const before=await saved();
 assert.equal(before.checkpoint_sha256,'8b4caca529983e7a262e6df122bb13a95df3146e3977fec865fc438ee03bb031');
 await blocked(call);
 const args={...agenda(target_id,'park'),offer_digest:old,revision:8};
 const deny=await call('living_moment_decide',{...args,epoch});
 assert.equal(deny.status,'refused');
 assert.deepEqual(await saved(),before);
 const job_id='a'.repeat(64);
 const ordered=Object.fromEntries(Object.entries(args).sort(([a],[b])=>a.localeCompare(b)));
 const insert=await DB.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES(?,?,8,'living_moment_decide',?,'pending')")
  .bind(owner,job_id,JSON.stringify(ordered)).run();
 assert.equal(insert.meta.changes,1);
 const held=await call('preview_living_moment',agenda(target_id,'park'),true);
 assert.equal(held.pending.job_id,job_id);
 assert.equal(held.offer_digest,undefined);
 const retry=await call('retry_pending',{job_id,epoch},true);
 assert.equal(retry.status,'refused');
 assert.deepEqual(await saved(),before);
 assert.equal((await call('show_life_card')).pending,null);
 const free=agenda('friend_0_of_prot_714289','park');
 const q=await call('preview_living_moment',free,true);
 assert.equal(q.response,'accept');
 const done=await call('living_moment_decide',{...free,revision:8,epoch,offer_digest:q.offer_digest});
 assert.equal(done.checkpoint_sha256,'50e0ce3b8b5980c11af6856407348bd5b6050bdbeaf29f50a91cb8b0cb4750bc');
 console.log('PASS childhood r8, four denied previews, old confirmation and pending retry refused, exact child park r9');
}
