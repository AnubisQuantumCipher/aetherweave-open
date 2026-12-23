import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const html = readFileSync(new URL("./turn.html", import.meta.url), "utf8");
const script = html.split("<script>")[1].split("</script>")[0];
const elements = new Map();
const messages = [];
const node = () => ({
  textContent:"", children:[],
  replaceChildren(){this.children=[];},
  append(item){this.children.push(item);},
  addEventListener(type, action){this[type]=action;}
});
const el = id => {
  if (!elements.has(id)) elements.set(id,node());
  return elements.get(id);
};
const parent = { postMessage: message => messages.push(message) };
let handle;
vm.runInNewContext(script,{
  document:{getElementById:el,createElement:node,documentElement:{scrollHeight:360}},
  window:{addEventListener:(_, listener) => {handle=listener;}},
  parent, setTimeout, clearTimeout,
});
const initial = messages.at(-1);
assert.equal(initial.method,"ui/initialize");
const reply = (result, id) => handle({source:parent,data:{jsonrpc:"2.0",id,result}});
const notify = structuredContent => handle({source:parent,data:{
  jsonrpc:"2.0",method:"ui/notifications/tool-result",params:{structuredContent},
}});
reply({},initial.id);
await new Promise(resolve=>setImmediate(resolve));
assert(messages.some(m=>m.method==="ui/notifications/initialized"));
notify({stage:"start"});
assert.equal(el("buttons").children[0].textContent,"Start a life");
const starting=el("buttons").children[0].click();
const start=messages.at(-1);
assert.equal(start.params.name,"start_life");
reply({structuredContent:{stage:"playing",revision:1,name:"Alex",year:2000,age:5,
  story:"<b>Literal text</b>",choices:[{id:"social",label:"Spend time with friends"}]}},start.id);
await starting;
assert.equal(el("story").textContent,"<b>Literal text</b>");
const playing=el("buttons").children[0].click();
const play=messages.at(-1);
assert.equal(play.params.arguments.choice_id,"social");
assert.equal(play.params.arguments.revision,1);
reply({structuredContent:{stage:"ended",revision:2,name:"Alex",year:2001,age:5,
  story:"A life ends.",heirs:[{id:"child-1",name:"Riley"}]}},play.id);
await playing;
const carrying=el("buttons").children[0].click();
const carry=messages.at(-1);
assert.equal(carry.params.name,"continue_as_heir");
assert.equal(carry.params.arguments.heir_id,"child-1");
reply({structuredContent:{stage:"legacy",revision:3,name:"Riley",year:2001,age:20,
  story:"The world continues.",choices:[],legacy:{parent_name:"Alex",death_year:2000,
  inherited_cents:24000,memory:{title:"A family dinner",year:1998},
  choices:[{id:"share",label:"Give my sibling a share"}]}}},carry.id);
await carrying;
assert.match(el("legacy").textContent,/A family dinner \(1998\)/);
const resolving=el("buttons").children[0].click();
const resolve=messages.at(-1);
assert.equal(resolve.params.name,"choose_legacy");
assert.equal(resolve.params.arguments.revision,3);
reply({structuredContent:{stage:"playing",revision:4,name:"Riley",year:2001,age:20,
  story:"The world continues.",choices:[]}},resolve.id);
await resolving;
assert.equal(el("title").textContent,"Riley");
assert.equal(el("story").textContent,"The world continues.");
notify({stage:"favor",revision:5,name:"Riley",year:2004,age:23,story:"A sibling remembers.",
  favor:{sibling:"Morgan",cents:30000,reason:{year:2001,description:"Riley shared the inheritance."},
    choices:[{id:"accept",label:"Accept the help"},{id:"decline",label:"Thank them and decline"}]}});
assert.match(el("legacy").textContent,/Morgan offers .*2001: Riley shared the inheritance/);
const answering=el("buttons").children[1].click();
const answer=messages.at(-1);
assert.equal(answer.params.name,"answer_family_offer");
assert.equal(answer.params.arguments.choice_id,"decline");
assert.equal(answer.params.arguments.revision,5);
reply({structuredContent:{stage:"playing",revision:6,name:"Riley",year:2004,age:23,
  story:"You thanked Morgan and declined the fictional offer.",choices:[]}},answer.id);
await answering;
assert.match(el("story").textContent,/declined/);
console.log("PASS: simulated host bridge, menu, heir and source-linked offer buttons.");
notify({stage:"playing",revision:12,name:"Riley",year:2048,age:31,choices:[],can_start_new:true});
const creating=el("buttons").children.at(-1).click();
const fresh=messages.at(-1);
assert.equal(fresh.params.name,"new_life");
assert.equal(fresh.params.arguments.revision,12);
reply({structuredContent:{stage:"playing",revision:13,name:"Kai",year:2000,age:5,choices:[],
  paused:[{slot:12,name:"Riley",year:2048}],can_start_new:true}},fresh.id);
await creating;
const resumeButton=el("buttons").children.at(-1);
assert.match(resumeButton.textContent,/Resume Riley/);
const resuming=resumeButton.click();
const resume=messages.at(-1);
assert.equal(resume.params.name,"resume_life");
assert.equal(resume.params.arguments.slot,12);
assert.equal(resume.params.arguments.revision,13);
reply({structuredContent:{stage:"playing",revision:14,name:"Riley",year:2048,age:31,choices:[]}},resume.id);
await resuming;
assert.equal(el("title").textContent,"Riley");
console.log("PASS: new and resume actions carry the displayed revision and slot.");
notify({card:{stage:"playing",revision:15,name:"Riley",year:2049,age:32,choices:[]},pending:null});
const contactsBtn=el("buttons").children.find(b=>b.textContent==="Relationships");
const openContacts=contactsBtn.click();const contactReq=messages.at(-1);
assert.equal(contactReq.params.name,"relationship_contacts");
reply({structuredContent:{revision:15,contacts:[{id:"fake-1",name:"Sam",alive:true}]}},contactReq.id);await openContacts;
const talk=el("buttons").children[0].click();const talkReq=messages.at(-1);
assert.equal(talkReq.params.name,"relationship_scene");assert.equal(talkReq.params.arguments.target_id,"fake-1");
reply({structuredContent:{contact_id:"fake-1",name:"Sam",revision:15,year:2049,reply:"I remember.",trust:60,affection:35,memories:[{year:2047,description:"<b>literal memory</b>",scope:"shared_event"}],choices:[{id:"keep_promise",label:"Keep promise",evidence:31}],reflection:{summary:"Recorded commitment."}}},talkReq.id);await talk;
assert.match(el("story").textContent,/<b>literal memory<\/b>/);
const keep=el("buttons").children[0].click();const keepReq=messages.at(-1);
assert.equal(keepReq.params.name,"relationship_interact");assert.equal(keepReq.params.arguments.revision,15);assert.equal(keepReq.params.arguments.evidence,31);
reply({structuredContent:{status:"completed",card:{stage:"playing",revision:16,name:"Riley",year:2049,age:32,choices:[]}}},keepReq.id);await keep;
const fam=el("buttons").children.find(b=>b.textContent==="Family tree").click();const famReq=messages.at(-1);
reply({structuredContent:{nodes:[{id:"r",name:"Riley",birth_year:2017,death_year:null,is_player:true,is_contact:false},{id:"s",name:"Sam",birth_year:2020,death_year:null,is_contact:true}],edges:[{parent:"r",child:"s"}],revision:16}},famReq.id);await fam;
assert.match(el("legacy").textContent,/Riley → Sam/);
console.log("PASS: hosted card, relationship selection, evidence-bearing action and family tree.");
notify({card:{stage:"playing",revision:16,name:"Riley",year:2049,age:32,choices:[]},pending:null});
const planning=el("buttons").children.find(b=>b.textContent==="Plan the year").click();const planRead=messages.at(-1);assert.equal(planRead.params.name,"year_plan");
reply({structuredContent:{revision:16,character_id:"r",name:"Riley",year:2049,age:32,status:"free",skill_limit:8,warning:"One year only.",life_path:{recent:[{year:2048,title:"Study decision",event_index:9,observed:{education_years:1,career_capital:2,stress:.03,cash:50}}],ancestral_recent:[{name:"Ancestor",year:2020,title:"Family decision",event_index:1}]},choices:[{id:"restore_balance",label:"Rest and recovery",reason:"Recorded stress 50%",tradeoff:"Up to 12 point initial relief"}]}},planRead.id);await planning;
assert.match(el("legacy").textContent,/Recorded stress 50%/);assert.match(el("story").textContent,/Last recorded year 2048/);assert.match(el("story").textContent,/Ancestor Ancestor/);
const planned=el("buttons").children[0].click();const planWrite=messages.at(-1);assert.equal(planWrite.params.name,"play_planned_year");assert.equal(planWrite.params.arguments.revision,16);assert.equal(planWrite.params.arguments.plan_id,"restore_balance");
reply({structuredContent:{status:"completed",card:{stage:"playing",name:"Riley",revision:17,year:2050,age:33,choices:[]}}},planWrite.id);await planned;
assert.match(el("when").textContent,/2050/);
console.log("PASS contextual plan reasons, explicit offered ID, and one committed year.");

notify({card:{stage:"playing",revision:17,name:"Riley",year:2050,age:33,choices:[]},pending:null});
const guideOpen=el("buttons").children.find(b=>b.textContent==="Plan the year").click();
const guideReq=messages.at(-1);
const options=Array.from({length:5},(_,i)=>({id:"p"+i,label:"Plan "+i,reason:"Known reason",tradeoff:"Known cost"}));
reply({structuredContent:{revision:17,character_id:"r",name:"Riley",year:2050,age:33,status:"free",skill_limit:8,choices:options,guide:{title:"Pick up your life",note:"Read only.",recommended_choice_ids:["p0","p2","p4","forged"],memory_lead:{name:"Sam",target_id:"fake-1",year:2049,event_index:41},moment:{headline:"A recorded promise is due.",contact:{name:"Sam",target_id:"fake-1"}}}}},guideReq.id);await guideOpen;
assert.equal(el("title").textContent,"Pick up your life");
const labels=()=>el("buttons").children.map(b=>b.textContent);
assert.ok(labels().includes("Plan 0 · advance one year"));assert.ok(labels().includes("Plan 2 · advance one year"));assert.ok(labels().includes("Plan 4 · advance one year"));assert.ok(!labels().includes("Plan 1 · advance one year"));
const beforeCalls=messages.filter(m=>m.method==="tools/call").length;
el("buttons").children.find(b=>b.textContent==="See all 5 plans").click();
assert.equal(messages.filter(m=>m.method==="tools/call").length,beforeCalls);assert.ok(labels().includes("Plan 1 · advance one year"));
const recall=el("buttons").children.find(b=>b.textContent.includes("Recall Sam")).click();const recallReq=messages.at(-1);
assert.equal(recallReq.params.name,"inspect_contact");assert.equal(recallReq.params.arguments.target_id,"fake-1");assert.equal(recallReq.params.arguments.memory_year,2049);assert.ok(labels().includes("Talk to Sam"));
reply({isError:true},recallReq.id);await recall;
assert.equal(el("title").textContent,"Refresh your saved life");assert.deepEqual(labels(),["Back to life"]);
console.log("PASS guided subset, local expansion, exact source-linked memory read and uncertain response recovery.");

const sharedEpoch='a'.repeat(32), offer='b'.repeat(64), digest='c'.repeat(64);
const terms={participant_id:'peer_2020_0',protagonist_id:'p',version:1,protagonist_target_cents:500000,participant_target_cents:300000,protagonist_reserve_cents:100000,participant_reserve_cents:0,combined_target_cents:800000,review_year:2024,deadline_year:2026};
const readyCard={stage:'playing',revision:42,epoch:sharedEpoch,name:'Test player',year:2023,age:28,choices:[]};
notify({card:readyCard,capacity:{remaining_revision_writes:40,raw_checkpoint:{headroom_bytes:10000},portable_envelope:{headroom_bytes:9000},low_headroom:true}});assert.match(el('guideHint').textContent,/Low capacity/);
notify({contact_id:'peer_2020_0',name:'Eli Chen',alive:true,invitation_blocker:null,shared_goal_participant_blocker:null,revision:42,epoch:sharedEpoch,year:2023,reply:'Hello',choices:[]});
el('buttons').children.find(b=>b.textContent==='Check eligibility and preview shared goal').click();
const beforePreview=messages.filter(m=>m.method==='tools/call').length;
el('buttons').children.filter(b=>b.children?.length)[0].children[0].value='5000.005';
el('buttons').children.find(b=>b.textContent==='Preview these terms (read only)').click();assert.equal(messages.filter(m=>m.method==='tools/call').length,beforePreview);
el('buttons').children.filter(b=>b.children?.length)[0].children[0].value='5000.01';
el('buttons').children.find(b=>b.textContent==='Preview these terms (read only)').click();const prev=messages.at(-1);assert.equal(prev.params.name,'preview_shared_ambition');assert.equal(prev.params.arguments.protagonist_target_cents,500001);assert.equal(prev.params.arguments.target_id,'peer_2020_0');assert.equal(prev.params.arguments.epoch,undefined);
reply({structuredContent:{terms:{...terms,protagonist_target_cents:500001,combined_target_cents:800001},offer_digest:offer,revision:42,epoch:sharedEpoch,response:'accept',reason:'compatible',participant_name:'Eli Chen'}},prev.id);await new Promise(r=>setImmediate(r));
assert.match(el('story').textContent,/\$5000[.]01/);assert.match(el('story').textContent,/not an agreement/);
const staleGoal=el('buttons').children.find(b=>b.textContent==='Confirm this exact proposal');notify({card:{...readyCard,revision:43,epoch:'d'.repeat(32)}});const n=messages.filter(m=>m.method==='tools/call').length;await staleGoal.click();assert.equal(messages.filter(m=>m.method==='tools/call').length,n);
notify({card:readyCard});notify({terms,offer_digest:offer,revision:42,epoch:sharedEpoch,response:'refuse',reason:'unknown_budget'});assert.ok(!labels().some(s=>s.startsWith('Confirm this exact')||s.startsWith('Record proposal')));
notify({terms,offer_digest:offer,revision:42,epoch:sharedEpoch,response:'counter',reason:'unreasonable_target',counter:{...terms,version:2,participant_target_cents:100000,combined_target_cents:600000}});assert.match(el('story').textContent,/Counteroffer/);
const submitGoal=el('buttons').children.find(b=>b.textContent==='Record proposal and NPC counteroffer').click();const pReq=messages.at(-1);assert.equal(pReq.params.name,'shared_ambition_propose');assert.equal(pReq.params.arguments.offer_digest,offer);assert.equal(pReq.params.arguments.epoch,sharedEpoch);assert.equal(pReq.params.arguments.revision,42);assert.equal(pReq.params.arguments.participant_target_cents,300000);
reply({structuredContent:{status:'completed',card:{...readyCard,revision:43}}},pReq.id);await submitGoal;
const goal={status:'countered',terms_history:[{terms:{...terms,version:2,participant_target_cents:100000,combined_target_cents:600000},consents:[]}],measurements:[]};
notify({stage:'countered',goal,terms_digest:digest,revision:43,epoch:sharedEpoch,choices:['confirm_counter','withdraw']});const counter=el('buttons').children.find(b=>b.textContent==='Confirm this exact counteroffer').click();const cReq=messages.at(-1);assert.equal(cReq.params.name,'shared_ambition_decide');assert.equal(cReq.params.arguments.terms_digest,digest);assert.equal(cReq.params.arguments.decision,'confirm_counter');assert.equal(cReq.params.arguments.epoch,sharedEpoch);reply({structuredContent:{status:'pending',pending:{job_id:'job'},epoch:sharedEpoch}},cReq.id);await counter;assert.ok(!labels().some(x=>x.includes('counteroffer')||x.includes('Withdraw')));
console.log('PASS shared goal exact fictional cents, offer/terms digests, stale generation refusal, read-only preview and pending suppression');

const journeyOffer='e'.repeat(64),journeyTarget='peer_2008_0';
const datingCard={...readyCard,revision:50,year:2013,age:18};
const invitation={revision:50,epoch:sharedEpoch,year:2013,target_id:journeyTarget,participant_name:'Known contact',action:'invite_date',offer_digest:journeyOffer,response:'accept',reason:'recorded_readiness',evidence_index:8};
notify({card:datingCard});
notify({...invitation,response:'refuse',reason:'missing_positive_contact',evidence_index:null});
assert.ok(!labels().some(x=>x.startsWith('Confirm exactly:')));
notify(invitation);assert.match(el('story').textContent,/No change until confirmed/);
const staleInvite=el('buttons').children.find(x=>x.textContent.startsWith('Confirm exactly:'));
notify({card:{...datingCard,revision:51}});const noStale=messages.filter(m=>m.method==='tools/call').length;await staleInvite.click();assert.equal(messages.filter(m=>m.method==='tools/call').length,noStale);
notify({card:datingCard});notify(invitation);
const invite=el('buttons').children.find(x=>x.textContent.startsWith('Confirm exactly:')).click();
const inviteReq=messages.at(-1);assert.equal(inviteReq.params.name,'relationship_journey_decide');assert.deepEqual(JSON.parse(JSON.stringify(inviteReq.params.arguments)),{revision:50,target_id:journeyTarget,step:'invite_date',offer_digest:journeyOffer,epoch:sharedEpoch});
reply({structuredContent:{status:'completed',card:{...datingCard,revision:51}}},inviteReq.id);await invite;
notify({stage:'dating',journey:{participant_id:journeyTarget,steps:[{year:2013,action:'invite_date',response:'accept',event_index:9}]},revision:51,epoch:sharedEpoch,participant_name:'Known contact',choices:['withdraw'],note:'Not marriage.'});assert.match(el('story').textContent,/dating/);
const endJourney=el('buttons').children.find(x=>x.textContent==='Preview: End the relationship').click();const endReq=messages.at(-1);assert.equal(endReq.params.name,'preview_relationship_journey');assert.equal(endReq.params.arguments.step,'withdraw');assert.equal(endReq.params.arguments.epoch,undefined);
reply({structuredContent:{stage:'pending',pending:{job_id:'pending'},revision:51,epoch:sharedEpoch,choices:[]}},endReq.id);await endJourney;
assert.ok(!labels().some(x=>x.startsWith('Confirm exactly:')||x.includes('End the relationship')));
console.log('PASS relationship preview refusal, exact revision/digest/epoch, stale controls and pending suppression');
