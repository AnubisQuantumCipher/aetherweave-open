// Disposable Worker. Read the same checkpoint through the Site and MCP.
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {script} from '../source/web.mjs';

const owner='synthetic-contact-lookup',target_id='peer_2013_0',contact_name='Haruki Yamamoto';
const objective='relationship',host='https://example.invalid';
function client(worker,DB){
 return async(name,args={},chat=false)=>{
  const body=chat?{jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}}:{name,args};
  const response=await worker.fetch(new Request(host+(chat?'/mcp':'/play'),{
   method:'POST',headers:{origin:host,'oai-authenticated-user-id':owner,'content-type':'application/json'},
   body:JSON.stringify(body)}),{DB});
  const data=await response.json();
  assert.equal(chat?data.result.isError:!data.ok,false,name+' '+(data.error??''));
  return chat?data.result.structuredContent:data.result;
 };
}
async function snapshot(DB){
 return DB.prepare('SELECT revision,checkpoint_sha256,last_job,card_json,(SELECT count(*) FROM jobs WHERE owner=?) AS jobs FROM players WHERE owner=?').bind(owner,owner).first();
}
async function adult(call){
 let turn=await call('start_life',{seed:826411,epoch:'initial'});
 const {epoch}=turn;
 const minor=await call('voice_plan',{objective:'dating',contact_name:'Freya'},true);
 assert.equal(minor.next_tool,null);
 assert.match(minor.blocker,/adult/);
 for(let revision=1;revision<=21;revision++){
  const card=turn.card??turn;
  turn=await call('play_one_year',{epoch,revision,choice_id:card.choices[0].id});
  assert.equal(turn.revision,revision+1);
 }
 return epoch;
}
export async function run(worker,DB){
 const call=client(worker,DB),epoch=await adult(call);
 const before=await snapshot(DB);
 assert.equal(before.checkpoint_sha256,'9b48a72e064120ac68c859c0f71f81d63f669285282c941125b412f8a6c2fc21');
 const shortlist=await call('relationship_contacts');
 assert.equal(shortlist.contacts.length,12);
 assert.ok(!shortlist.contacts.some(c=>c.id===target_id));
 const site=await call('voice_plan',{objective,contact_name});
 const voice=await call('voice_plan',{objective,target_id},true);
 assert.deepEqual(site.contact,voice.contact);
 assert.equal(voice.contact.target_id,target_id);
 assert.equal(voice.next_tool,'relationship_scene');
 assert.equal(voice.read_only,true);
 const missing=await call('voice_plan',{objective,contact_name:'Haruk'},true);
 assert.match(missing.blocker,/No existing contact/);
 assert.equal(missing.contact,null);
 const family=await call('voice_plan',{objective:'dating',contact_name:'Freya'});
 assert.match(family.blocker,/kinship/);
 assert.equal(family.next_tool,null);
 const scene=await call('relationship_scene',{target_id});
 assert.equal(scene.invitation_blocker,null);
 const args={target_id,step:'invite_date'};
 const preview=await call('preview_relationship_journey',args);
 assert.equal(preview.response,'refuse');
 assert.equal(preview.reason,'missing_positive_contact');
 assert.equal(preview.offer_digest,(await call('preview_relationship_journey',args,true)).offer_digest);
 const journey=await call('relationship_journey_status');
 assert.match(journey.note,/first 12/);
 assert.ok(!journey.invitation_contacts.some(c=>c.id===target_id));
 browser({epoch,revision:22,age:26},shortlist,site,missing,scene,journey);
 assert.deepEqual((await call('relationship_contacts',{},true)).contacts,shortlist.contacts);
 assert.deepEqual(await snapshot(DB),before);
 await pending(call,DB);
 console.log('PASS contact lookup',before.revision,before.jobs,before.checkpoint_sha256,preview.offer_digest);
}

async function pending(call,DB){
 const job='d'.repeat(64),args={target_id,action:'appreciate',evidence:null,revision:22};
 const result=await DB.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES(?,?,22,'relationship_interact',?,'pending')")
  .bind(owner,job,JSON.stringify(args)).run();
 assert.equal(result.meta.changes,1);
 const before=await snapshot(DB);
 for(const chat of [false,true]){
  const view=await call('voice_plan',{objective,contact_name},chat);
  assert.equal(view.pending.job_id,job);
  assert.equal(view.contact,undefined);
  assert.equal(view.next_tool,undefined);
  assert.deepEqual(view.choices,[]);
 }
 assert.deepEqual(await snapshot(DB),before);
}

// Run actual browser controls in a bounded DOM fixture. Responses above came from the Worker.
function browser(current,shortlist,site,missing,scene,journey){
 const nodes=new Map(),requests=[];
 const element=()=>({dataset:{},children:[],append(x){this.children.push(x);},
  replaceChildren(){this.children=[];},setAttribute(k,v){this[k]=v;}});
 const get=id=>{if(!nodes.has(id))nodes.set(id,element());return nodes.get(id);};
 const context=vm.createContext({document:{getElementById:get,querySelectorAll:()=>[],createElement:element},
  crypto,currentCard:current,shortlist,site,missing,scene,requests,journey});
 const run=code=>vm.runInContext(code,context,{timeout:3600000});
 const end=script.lastIndexOf("run('show_life_card');");
 assert.ok(end>0);
 run(script.slice(0,end));
 run(`current=currentCard;
  read=(name,args,draw)=>requests.push({name,args,draw});
  renderJourneyStatus(journey);`);
 assert.ok(get('choices').children.some(b=>b.textContent==='Find by name'));
 run('renderContacts(shortlist)');
 const buttons=()=>get('choices').children.filter(c=>c.onclick);
 const click=label=>buttons().find(b=>b.textContent===label).onclick();
 const type=value=>{get('choices').children.find(c=>c.children.length).children[0].value=value;};
 type('  ');click('Find by exact ID');
 type('x'.repeat(161));click('Find by name');
 assert.equal(requests.length,0);
 type(contact_name);click('Find by name');
 assert.equal(requests[0].name,'voice_plan');
 assert.equal(requests[0].args.contact_name,contact_name);
 requests[0].draw(site);
 click('View contact and options');
 assert.equal(requests[1].name,'relationship_scene');
 assert.equal(requests[1].args.target_id,target_id);
 requests[1].draw(scene);
 click('Preview inviting '+contact_name+' on a date');
 assert.equal(requests[2].name,'preview_relationship_journey');
 assert.equal(requests[2].args.target_id,target_id);
 requests[0].draw(missing);
 assert.match(get('story').textContent,/No existing contact/);
 type(target_id);click('Find by exact ID');
 assert.equal(requests[3].args.target_id,target_id);
 requests[3].draw({...site,contact:null,contact_matches:[site.contact,{...site.contact,target_id:'namesake'}]});
 assert.match(get('story').textContent,/Several contacts/);
 assert.deepEqual(buttons().map(b=>b.textContent),['Find by name','Find by exact ID']);
 requests[3].draw({pending:{}});
 assert.equal(buttons().length,0);
 run('renderContacts(shortlist);current={...current,epoch:"changed"}');
 click('Find by name');
 assert.match(get('status').textContent,/generation changed/);
 assert.equal(requests.length,4);
}
