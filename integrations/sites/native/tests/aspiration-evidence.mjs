// Exact disposable campaign. No network or external player.
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {script} from '../source/web.mjs';
import {createHash} from 'node:crypto';
const owner='synthetic-aspiration',sha=s=>createHash('sha256').update(s).digest('hex');
const hashes={16:'5a0863bac3395cb35158801e965f2a79d06bcf8eb77e87caa6a1527b4bac5279',
 17:'926cef87e655665463170f26066833366ce85527670932886b402df18ec63001'};
function client(worker,DB){
 return async(name,args={},chat=false)=>{
  const body=chat?{jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}}:{name,args};
  const r=await worker.fetch(new Request('https://example.invalid/'+(chat?'mcp':'play'),{
   method:'POST',headers:{origin:'https://example.invalid','oai-authenticated-user-id':owner,
    'content-type':'application/json'},body:JSON.stringify(body)}),{DB});
  const v=await r.json();
  assert.equal(chat?v.result.isError:!v.ok,false,name+' '+(v.error??''));
  return chat?v.result.structuredContent:v.result;
 };
}
async function play(call,revision,epoch){
 if(revision===2){
  const args={mode:'social',target_id:'friend_1_of_prot_678123',activities:['park','study'],budget_cents:0};
  const q=await call('preview_living_moment',args);
  return call('living_moment_decide',{...args,revision,epoch,offer_digest:q.offer_digest});
 }
 if([1,6,11].includes(revision)){
  const step={kind:revision===1?'study':'practice',subject:revision===1?'':'programming',
   minutes:revision===1?60:480,amount_cents:0};
  const args={kind:'everyday',parameters:{actions:[step],budget_cents:0}};
  const q=await call('preview_life_action',args,true);
  return call('life_action_decide',{...args,revision,epoch,offer_digest:q.offer_digest});
 }
 const plan_id=revision===3?'social_time':[4,5,7].includes(revision)?'health_focus':'practice:programming';
 return call('play_planned_year',{epoch,revision,plan_id},revision%2===0);
}
function browser(page,summary){
 const nodes=new Map();
 const get=id=>{
  if(!nodes.has(id))nodes.set(id,{dataset:{},append(){},replaceChildren(){}});
  return nodes.get(id);
 };
 const ctx=vm.createContext({document:{getElementById:get,querySelectorAll:()=>[],createElement:()=>({dataset:{}})},
  page,summary,crypto});
 const marker=script.lastIndexOf("run('show_life_card');");
 assert.ok(marker>0);
 vm.runInContext(script.slice(0,marker),ctx,{timeout:3600000});
 vm.runInContext('renderJournal(page)',ctx,{timeout:3600000});
 assert.match(get('story').textContent,/does not establish marriage/);
 assert.doesNotMatch(get('story').textContent,/Alex Rivera reaches a milestone/);
 assert.match(vm.runInContext('yearText(summary)',ctx,{timeout:3600000}),/Recorded aspiration label/);
}
async function inspect(call,card,epoch){
 assert.match(card.story,/Aspiration label/);
 const award=card.year_summary.events.find(e=>e.event_index===40);
 assert.equal(award.title,'Milestone: Married');
 assert.match(award.aspiration_notice,/world history/);
 for(const chat of [true,false]){
  assert.equal((await call('show_life_card',{},chat)).card.story,card.story);
  assert.equal((await call('recap_life',{},chat)).recap,card.story);
  const history=await call('read_life_history',{year:2011},chat);
  assert.equal(history.events.find(e=>e.event_index===40).aspiration_notice,award.aspiration_notice);
  const args={epoch,revision:17,protagonist_id:'prot_678123',event_index:40,event_year:2011,expected_title:award.title};
  const ev=await call('recorded_event_evidence',args,chat);
  assert.equal(ev.event.description,award.description);
  const review=ev.event.aspiration_review;
  assert.equal(review.status,'unsubstantiated');
  assert.deepEqual(review.npc_examples,[16,39]);
  assert.deepEqual(review.evidence_indices,[]);
  const updates=await call('life_recap',{opt_in:true},chat);
  assert.deepEqual(updates.events.find(e=>e.event_index===40).aspiration_review,review);
 }
 let cursor;
 for(let i=0;i<4;i++){
  const page=await call('life_journal',cursor?{cursor}:{});
  if(page.events.some(e=>e.event_index===40)){browser(page,card.year_summary);return;}
  cursor=page.next_cursor;
  assert.ok(cursor);
 }
 assert.fail('Expected event 40 by the fourth page');
}
export async function run(worker,DB){
 const call=client(worker,DB);
 const saved=()=>DB.prepare('SELECT checkpoint,card_json,last_job,revision FROM players WHERE owner=?').bind(owner).first();
 const {epoch}=await call('start_life',{epoch:'initial',seed:678123});
 for(let rev=1;rev<=16;rev++){
  const result=await play(call,rev,epoch);
  assert.equal(result.revision,rev+1);
  if(rev<15)continue;
  const before=await saved();
  assert.equal(sha(JSON.parse(before.checkpoint).active),hashes[rev+1]);
  if(rev===16){
   assert.match(JSON.parse(before.card_json).story,/Milestone: Married/);
   await inspect(call,result.card,epoch);
   const evArgs={epoch,revision:17,protagonist_id:'prot_678123',event_index:40,event_year:2011,expected_title:'Milestone: Married'};
   for(const [who,args] of [[owner,{...evArgs,epoch:'initial'}],[owner,{...evArgs,revision:16}],[owner,{...evArgs,protagonist_id:'wrong'}],['synthetic-unrelated',evArgs]]){
    const response=await worker.fetch(new Request('https://example.invalid/mcp',{
     method:'POST',headers:{origin:'https://example.invalid','oai-authenticated-user-id':who,'content-type':'application/json'},
     body:JSON.stringify({jsonrpc:'2.0',id:1,method:'tools/call',params:{name:'recorded_event_evidence',arguments:args}})}),{DB});
    const denied=await response.json();
    assert.ok(denied.error||denied.result?.isError||denied.result?.structuredContent?.error,JSON.stringify(denied));
   }
   async function transfer(route,who,generation,body){
    const r=await worker.fetch(new Request('https://example.invalid/save/'+route,{
     method:'POST',headers:{origin:'https://example.invalid','oai-authenticated-user-id':who,
      'content-type':'application/json','x-aetherweave-epoch':generation},body:JSON.stringify(body)}),{DB});
    return r.json();
   }
   const portable=await transfer('export',owner,epoch,{revision:17});
   assert.equal(portable.ok,true);
   assert.equal(portable.result.checkpoint,before.checkpoint);
   const restored=await transfer('import','synthetic-aspiration-restored','initial',portable.result);
   assert.equal(restored.ok,true,restored.error);
   assert.match(restored.result.card.story,/Aspiration label/);
   const exported=await transfer('export','synthetic-aspiration-restored',restored.result.epoch,{revision:17});
   assert.deepEqual(exported.result,portable.result);
   assert.deepEqual(await saved(),before);
  }
 }
 assert.equal((await play(call,17,epoch)).revision,18);
 const status=await call('relationship_journey_status');
 assert.equal(status.stage,'unstarted');
 assert.equal(status.journey,null);
 assert.deepEqual(status.recorded_commitments,[]);
 console.log('PASS synthetic aspiration, exact before/after, cached and direct reads, journal, browser and r18',hashes[17]);
}
