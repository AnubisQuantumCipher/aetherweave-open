// Run with shared-surfaces or the packaged shared-native harness. Synthetic player only.
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {script} from '../source/web.mjs';
const owner='synthetic-career-path';
function client(worker,DB){
 return async(name,args={},chat=false,deny=false)=>{
  const body=chat?{jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}}:{name,args};
  const r=await worker.fetch(new Request('https://example.invalid/'+(chat?'mcp':'play'),{
   method:'POST',headers:{origin:'https://example.invalid','oai-authenticated-user-id':owner,
    'content-type':'application/json'},body:JSON.stringify(body)}),{DB});
  const result=await r.json();
  assert.equal(chat?result.result.isError:!result.ok,deny,name+' '+(result.error??''));
  return chat?result.result.structuredContent:result.result;
 };
}
function browser(x,expected){
 const nodes=new Map(),calls=[];
 const element=()=>({dataset:{},children:[],append(c){this.children.push(c);},replaceChildren(){this.children=[];}});
 const get=id=>{if(!nodes.has(id))nodes.set(id,element());return nodes.get(id);};
 const context=vm.createContext({document:{getElementById:get,querySelectorAll:()=>[],createElement:element},
  x,calls,crypto});
 const run=code=>vm.runInContext(code,context,{timeout:3600000});
 const end=script.lastIndexOf("run('show_life_card');");
 assert.ok(end>0);
 run(script.slice(0,end));
 run('current={revision:x.revision,epoch:x.epoch};read=(name,args)=>calls.push({name,args});renderLifeActionCatalog(x);');
 const buttons=()=>get('choices').children.filter(b=>b.onclick);
 buttons().find(b=>b.textContent==='Career paths and applications').onclick();
 assert.match(get('story').textContent,/refusal/);
 assert.ok(!buttons().some(b=>b.textContent.includes('Doctor')));
 const target=buttons().find(b=>b.textContent.includes('Salesperson'));
 assert.equal(calls.length,0);
 target.onclick();
 assert.equal(calls.length,1);
 assert.equal(calls[0].name,'preview_life_action');
 assert.deepEqual(JSON.parse(JSON.stringify(calls[0].args)),expected);
 run('current.revision++');
 target.onclick();
 assert.equal(calls.length,1);
}
async function prepare(call){
 const {epoch}=await call('start_life',{seed:6162,epoch:'initial'});
 const child=await call('life_action_catalog');
 assert.equal(child.kinds[0].availability.career_guide,undefined);
 for(let revision=1;revision<14;revision++){
  const turn=await call('play_planned_year',{revision,epoch,plan_id:'health_focus'});
  assert.equal(turn.revision,revision+1);
 }
 return epoch;
}
export async function run(worker,DB){
 const call=client(worker,DB),epoch=await prepare(call);
 const state=()=>DB.prepare('SELECT revision,checkpoint_sha256,last_job,(SELECT count(*) FROM jobs WHERE owner=?) AS jobs FROM players WHERE owner=?').bind(owner,owner).first();
 let last;
 for(let revision=14;revision<=22;revision++){
  const before=await state();
  const site=await call('life_action_catalog');
  const voice=await call('life_action_catalog',{},true);
  const rows=site.kinds[0].availability.jobs;
  assert.deepEqual(rows,voice.kinds[0].availability.jobs);
  const row=rows.find(j=>j.id==='salesperson');
  const action=revision===22?'apply_job':'practice';
  assert.equal(row.preview_step.kind,action);
  if(revision<22)assert.ok(row.path.includes((22-revision)+' × 480 min'));
  const args={kind:'everyday',parameters:{actions:[row.preview_step],budget_cents:0}};
  if(revision===14||revision===22)browser(site,args);
  const q=await call('preview_life_action',args,true);
  assert.equal(q.quoted_cents,0);
  assert.equal(q.minutes,revision===22?30:480);
  if(revision===22){
   assert.equal(q.outcomes[0].impacts.accepted,0);
   assert.equal(q.offer_digest,'aff1ddd94be38859e609ebea6a94a20f31daf874b3b080b8054bb16d777d30a6');
  }
  assert.deepEqual(await state(),before);
  last={...args,revision,epoch,offer_digest:q.offer_digest};
  const done=await call('life_action_decide',last,revision%2===1);
  assert.equal(done.revision,revision+1);
 }
 const after=await state();
 assert.equal(after.checkpoint_sha256,'588e1517de1bfef9f110c727daed8e7e793dea5095d2ca2ece0a5afdd445c559');
 await call('life_action_decide',last,false,true);
 assert.deepEqual(await state(),after);
 console.log('PASS career path, inert search and preview, explicit practice, refusal, stale duplicate',after.checkpoint_sha256);
}
