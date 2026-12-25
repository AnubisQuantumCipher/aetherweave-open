import assert from 'node:assert/strict';
import vm from 'node:vm';
import {gamePage,page,script} from './source/web.mjs';
// Browser-script contract test. No network, real sign-in, or live player data.
class El {
 constructor(tag='div'){this.dataset={};this.tagName=tag;this.children=[];this.hidden=false;this.disabled=false;this.value='';this.textContent='';this.files=[];}
 append(x){x.parentElement=this;this.children.push(x);}
 replaceChildren(){this.children=[];}
 setAttribute(){}
 checkValidity(){return this.value!==''&&Number.isInteger(+this.value)&&+this.value>=0&&+this.value<=999999;}
 reportValidity(){this.invalid=true;}
 click(){if(!this.disabled)this.onclick?.();}
}
const set=new Map();
for(const [,tag,id,attrs] of page.matchAll(/<(\w+)[^>]*\bid="([^"]+)"([^>]*)>/g)){const x=new El(tag);x.hidden=attrs.includes('hidden');set.set(id,x);}
const $=id=>set.get(id);
let requests=[],next=[],deferred,downloads=[],confirms=true;
const GAME_EPOCH='a'.repeat(32);
const flatten=x=>[x,...x.children.flatMap(flatten)];
const all=()=>[...set.values(),...$('choices').children.flatMap(flatten)];
const document={getElementById:$,querySelectorAll:()=>all().filter(x=>['button','input','select'].includes(x.tagName)),createElement:tag=>{const el=new El(tag);if(tag==='a')el.click=()=>downloads.push({href:el.href,name:el.download});return el;}};
const fetch=async(path,opts)=>{
 assert.equal(opts.credentials,'same-origin');assert.equal(opts.method,'POST');assert.equal(opts.headers['Content-Type'],'application/json');
 requests.push({path,body:JSON.parse(opts.body),epoch:opts.headers['X-AetherWeave-Epoch']});
 const n=next.shift();assert.ok(n,'Unexpected fetch: '+path);
 if(n.defer)await new Promise(r=>{deferred=r;});
 if(n.fail)throw Error('network offline');
 const r=n.result;const epoch=r?.card?.stage==='start'?'initial':GAME_EPOCH;const result=r&&r.format!=='aetherweave-save'?{...r,epoch,...(r.card?{card:{...r.card,epoch}}:{})}:r;
 return {status:n.status??200,ok:!n.status||n.status<400,json:async()=>n.json??{ok:true,result}};
};
const tick=()=>new Promise(r=>setImmediate(r));
const settle=async()=>{for(let i=0;i<4;i++)await tick();};
const first={card:{stage:'start',revision:0},pending:null};
const played={card:{stage:'playing',revision:1,name:'Synthetic',age:5,year:2000,story:'Started',choices:[{id:'family',label:'Invest in family'}],can_start_new:true},pending:null};
next.push({status:401,json:{ok:false,error:'Authentication required'}});
const context={TextDecoder,performance,setInterval,clearInterval,AbortSignal,document,fetch,crypto:{getRandomValues:a=>(a[0]=12345,a)},console,Blob,URL:{createObjectURL:()=> 'blob:fictional',revokeObjectURL(){}},setTimeout:()=>0,confirm:()=>confirms};
vm.runInNewContext(script,context);
await settle();assert.equal(requests[0].body.name,'show_life_card');assert.equal($('auth').hidden,false);assert.equal($('game').hidden,true);assert.equal($('retry-read').hidden,true);
console.log('PASS unsigned visit only reads current status; sign-in prompt');
next.push({result:first});$('retry-read').click();await settle();assert.equal($('welcome').hidden,false);assert.equal($('import-save').hidden,false);assert.equal($('export-save').hidden,true);
$('seed').value='';$('start-seed').click();assert.equal($('seed').invalid,true);
$('seed').value='1000000';$('start-seed').click();assert.equal(requests.length,2);
next.push({defer:true,result:{status:'completed'}},{result:played});
$('start').click();$('start').click();await tick();assert.equal(requests.length,3);assert.deepEqual(requests[2].body,{name:'start_life',args:{seed:12345,epoch:'initial'}});deferred();await settle();
assert.equal($('welcome').hidden,true);assert.equal($('name').textContent,'Synthetic · age 5 · 2000');assert.equal($('export-save').hidden,false);
console.log('PASS empty save starts in one tap, advanced seed validates, double-click blocked, committed read');
const pending={...played,pending:{job_id:'pending-1'}};
next.push({result:pending});$('refresh').click();await settle();assert.equal($('checkpoint').hidden,true);assert.equal($('choices').children.length,1);assert.match($('choices').children[0].textContent,/Retry pending/);
next.push({result:{status:'completed'}},{result:played});$('choices').children[0].click();await settle();assert.deepEqual(requests.at(-2).body,{name:'retry_pending',args:{job_id:'pending-1',epoch:GAME_EPOCH}});
console.log('PASS pending decision without a known base restricts actions to retry');
const exact={...played,pending:{job_id:'a'.repeat(64),base_revision:1}};
next.push({result:exact});$('refresh').click();await settle();
assert.equal($('choices').children.length,2);
const cancelButton=$('choices').children[1];
assert.match(cancelButton.textContent,/Cancel pending/);
const nBefore=requests.length;confirms=false;cancelButton.click();await settle();
assert.equal(requests.length,nBefore);
confirms=true;next.push({result:{status:'cancelled'}},{result:played});
cancelButton.click();await settle();
assert.deepEqual(requests.at(-2).body,{name:'cancel_pending',args:{job_id:exact.pending.job_id,base_revision:1,confirmed:true,epoch:GAME_EPOCH}});
assert.match($('status').textContent,/cancelled/);
console.log('PASS browser cancellation requires confirmation of the pending job and base');
next.push({result:{format:'aetherweave-save',version:1,revision:1,checkpoint:'synthetic'}});
$('export-save').click();await settle();assert.equal(requests.at(-1).path,'/save/export');assert.deepEqual(requests.at(-1).body,{revision:1});assert.equal(requests.at(-1).epoch,GAME_EPOCH);assert.equal(downloads[0].name,'aetherweave-save-r1.json');assert.equal($('story').textContent,'Started');
console.log('PASS player-owned download passes exact revision and keeps raw data out of the story');
next.push({fail:true});$('choices').children[0].click();await settle();assert.equal($('game').hidden,true);assert.equal($('retry-read').hidden,false);
next.push({result:first});$('retry-read').click();await settle();
let noRequest=requests.length;$('save-file').files=[{size:1500001}];$('restore').click();await settle();assert.equal(requests.length,noRequest);
for(const file of [new Blob(['private invalid example']),new Blob([new Uint8Array([0xff])])]){
 $('save-file').files=[file];$('restore').click();await settle();
 assert.equal(requests.length,noRequest);
 assert.match($('status').textContent,/No restore request was sent/);
 assert.doesNotMatch($('status').textContent,/private invalid example/);
 next.push({result:first});$('retry-read').click();await settle();
 noRequest=requests.length;
}
const envelope={format:'aetherweave-save',version:1,revision:1,checkpoint:'synthetic',checkpoint_sha256:'f'.repeat(64)};
$('save-file').files=[new Blob([JSON.stringify(envelope)])];confirms=false;$('restore').click();await settle();assert.equal(requests.length,noRequest);confirms=true;
next.push({result:{status:'restored',revision:1}},{result:played});$('restore').click();await settle();assert.equal(requests.at(-2).path,'/save/import');assert.deepEqual(requests.at(-2).body,envelope);assert.equal(requests.at(-2).epoch,'initial');assert.equal($('import-save').hidden,true);
console.log('PASS uncertain mutation forces reload; empty-only restore requires size cap and explicit consent');
next.push({result:{revision:1,life_path:{recent:[{year:2020,title:'Study decision',event_index:8,observed:{education_years:1,career_capital:3,stress:.03,cash:25,debt:0}}],ancestral_recent:[{name:'Parent',year:1999,title:'Family decision',event_index:2}]},choices:[{id:'sample-plan',label:'Build a skill',reason:'Fictional reason',tradeoff:'Fictional tradeoff'}]}});
$('plan').click();await settle();assert.equal(requests.at(-1).body.name,'year_plan');assert.match($('story').textContent,/Last recorded year 2020/);assert.match($('story').textContent,/Ancestor Parent/);
const pick=$('choices').children[0].children[1];assert.equal(pick.textContent,'Build a skill');confirms=false;const prior=requests.length;pick.click();await settle();assert.equal(requests.length,prior);confirms=true;
next.push({result:{status:'completed'}},{result:played});pick.click();await settle();assert.deepEqual(requests.at(-2).body,{name:'play_planned_year',args:{revision:1,plan_id:'sample-plan',epoch:GAME_EPOCH}});
console.log('PASS view a yearly plan without mutation; one explicitly confirmed offered plan uses exact revision');
// Guided view is a bounded read-only subset, not another turn.
const choices=Array.from({length:5},(_,i)=>({id:'p'+i,label:'Plan '+i,reason:'Recorded reason',tradeoff:'Known cost'}));
const guide={title:'Pick up your life',note:'Choose when ready.',recommended_choice_ids:['p0','p2','p4','forged'],memory_lead:{target_id:'friend-1',name:'Friend',year:2000,event_index:22}};
assert.equal($('quick-guide').hidden,false);
next.push({result:{revision:1,choices,guide}});
$('guided-open').click();await settle();assert.equal(requests.at(-1).body.name,'year_plan');
const labels=()=>flatten($('choices')).filter(x=>x.tagName==='button').map(x=>x.textContent);
assert.ok(labels().includes('Plan 0'));assert.ok(labels().includes('Plan 2'));assert.ok(labels().includes('Plan 4'));assert.ok(!labels().includes('Plan 1'));assert.ok(!labels().includes('forged'));
const readCount=requests.length;
flatten($('choices')).find(x=>x.textContent==='See all 5 plans').click();
assert.equal(requests.length,readCount);assert.ok(labels().includes('Plan 1'));
next.push({result:{contact_id:'friend-1',name:'Friend',revision:1,memories:[],choices:[]}});
flatten($('choices')).find(x=>x.tagName==='button'&&x.textContent.includes('Friend')).click();await settle();
assert.equal(requests.at(-1).body.name,'inspect_contact');assert.equal(requests.at(-1).body.args.target_id,'friend-1');assert.equal(requests.at(-1).body.args.memory_year,2000);
const journalPage={format:'aetherweave-life-journal-v1',revision:1,note:'Fictional recorded history',events:[{event_index:3,year:2020,title:'Recorded event',description:'Evidence',cause:{event_index:2,title:'Earlier event'}}],has_more:true,next_cursor:'journal:1:3:test'};
next.push({result:journalPage});$('journal').click();await settle();assert.equal(requests.at(-1).body.name,'life_journal');assert.match($('story').textContent,/Earlier evidence #2/);
flatten($('choices')).find(x=>x.textContent==='Download this journal page').click();assert.equal(downloads.at(-1).name,'aetherweave-journal-r1-from-3.json');
next.push({result:{...journalPage,has_more:false,next_cursor:null,events:[]}});flatten($('choices')).find(x=>x.textContent==='Next journal page').click();await settle();assert.equal(requests.at(-1).body.args.cursor,journalPage.next_cursor);
next.push({result:{revision:1,events:[],upcoming_commitments:[{contact_name:'Friend',due_year:2021,event_index:5}],has_more:false}});$('recap').click();await settle();assert.deepEqual(requests.at(-1).body,{name:'life_recap',args:{opt_in:true}});assert.match($('story').textContent,/Friend · due 2021/);
console.log('PASS journal evidence page download, explicit pagination and read-only briefing');
next.push({result:pending});$('refresh').click();await settle();assert.equal($('quick-guide').hidden,true);
console.log('PASS guided subset, local expand, recorded memory read, pending blocks guide');
assert.equal(next.length,0);console.log('ONBOARDING SCRIPT CONTRACT PASS');
assert.equal($('ambient').hidden,true);
next.push({result:played});$('refresh').click();await settle();assert.equal($('ambient').hidden,false);
const ambientOff={revision:1,enabled:false,cursor:0,moments:[]};
next.push({result:ambientOff});$('ambient').click();await settle();assert.equal(requests.at(-1).body.name,'ambient_status');
const enableMoment=flatten($('choices')).find(x=>x.textContent==='Enable ambient life for this year');
const beforeAmbient=requests.length;confirms=false;enableMoment.click();await settle();assert.equal(requests.length,beforeAmbient);
confirms=true;const enabledCard={...played,card:{...played.card,revision:2}};const ambientOn={revision:2,enabled:true,cursor:0,moments:[]};
next.push({result:{status:'completed'}},{result:enabledCard},{result:ambientOn});enableMoment.click();await settle();
assert.deepEqual(requests.at(-3).body,{name:'configure_ambient',args:{revision:1,mode:'enable',epoch:GAME_EPOCH}});
const collectMoment=flatten($('choices')).find(x=>x.textContent==='Collect available everyday moments');
next.push({result:{status:'no_change'}},{result:enabledCard},{result:ambientOn});collectMoment.click();await settle();assert.equal($('status').textContent,'No new everyday moments yet.');
assert.deepEqual(requests.at(-3).body,{name:'collect_ambient',args:{revision:2,epoch:GAME_EPOCH}});
assert.equal(next.length,0);console.log('PASS ambient read, explicit enable confirmation, collect no-op status and pending visibility');
// Shared ambition browser controls: exact displayed terms, refusal, explicit confirm.
const adult={card:{stage:'playing',revision:42,name:'Synthetic adult',year:2023,age:28,story:'Recorded contact',choices:[]},pending:null,capacity:{remaining_revision_writes:958,raw_checkpoint:{headroom_bytes:10000},portable_envelope:{headroom_bytes:9000},low_headroom:true}};
next.push({result:adult});$('refresh').click();await settle();assert.match($('save-note').textContent,/Low capacity/);
next.push({result:{revision:42,contacts:[{id:'peer_2020_0',name:'Eli Chen',alive:true}]}});$('contacts').click();await settle();
next.push({result:{revision:42,contact_id:'peer_2020_0',name:'Eli Chen',alive:true,invitation_blocker:null,shared_goal_participant_blocker:null,year:2023,reply:'Recorded contact',choices:[]}});flatten($('choices')).find(x=>x.textContent==='Eli Chen').click();await settle();
flatten($('choices')).find(x=>x.textContent==='Check eligibility and preview shared goal').click();await settle();
const field=flatten($('choices')).filter(x=>x.tagName==='input')[0];const noGoalSend=requests.length;field.value='5000.005';flatten($('choices')).find(x=>x.textContent==='Preview these terms (read only)').click();await settle();assert.equal(requests.length,noGoalSend);field.value='5000.01';
const goalTerms={participant_id:'peer_2020_0',protagonist_id:'p',version:1,protagonist_target_cents:500001,participant_target_cents:300000,protagonist_reserve_cents:100000,participant_reserve_cents:0,combined_target_cents:800001,review_year:2024,deadline_year:2026};const goalOffer='b'.repeat(64);next.push({result:{revision:42,terms:goalTerms,offer_digest:goalOffer,response:'accept',reason:'compatible',participant_name:'Eli Chen'}});flatten($('choices')).find(x=>x.textContent==='Preview these terms (read only)').click();await settle();assert.equal(requests.at(-1).body.name,'preview_shared_ambition');assert.equal(requests.at(-1).body.args.protagonist_target_cents,500001);assert.equal(requests.at(-1).body.args.epoch,undefined);assert.match($('story').textContent,/not an agreement/);
const goalButton=flatten($('choices')).find(x=>x.textContent==='Confirm this exact proposal');confirms=false;const noConfirm=requests.length;goalButton.click();await settle();assert.equal(requests.length,noConfirm);confirms=true;
const confirmedCard={...adult,card:{...adult.card,revision:43}};const statusGoal={stage:'active',revision:43,year:2023,goal:{status:'active',terms_history:[{terms:goalTerms,consents:[]}],measurements:[]},terms_digest:'c'.repeat(64),choices:['withdraw','preview_shared_ambition'],participant_name:'Eli Chen'};
next.push({result:{status:'completed'}},{result:confirmedCard},{result:statusGoal});goalButton.click();await settle();const goalWrite=requests.at(-3);assert.equal(goalWrite.body.name,'shared_ambition_propose');assert.equal(goalWrite.body.args.offer_digest,goalOffer);assert.equal(goalWrite.body.args.revision,42);assert.equal(goalWrite.body.args.epoch,GAME_EPOCH);assert.match($('story').textContent,/Recorded status: active/);
const withdraw=flatten($('choices')).find(x=>x.textContent==='Withdraw from this recorded agreement');confirms=false;const noWithdraw=requests.length;withdraw.click();await settle();assert.equal(requests.length,noWithdraw);confirms=true;next.push({result:{status:'completed'}},{result:{...confirmedCard,card:{...confirmedCard.card,revision:44}}},{result:{...statusGoal,revision:44,goal:{...statusGoal.goal,status:'withdrawn'},choices:[]}});withdraw.click();await settle();assert.equal(requests.at(-3).body.name,'shared_ambition_decide');assert.equal(requests.at(-3).body.args.terms_digest,statusGoal.terms_digest);assert.equal(requests.at(-3).body.args.revision,43);assert.match($('story').textContent,/withdrawn/);
assert.equal(next.length,0);console.log('PASS browser fictional goal exact cents, read-only preview, explicit confirm/withdraw and revision/epoch/terms digest');
// Actual browser UI protocol for relationship journey: previews are read-only,
// confirmation is bound to exact displayed revision/generation; refusal is inert.
const journeyTarget='peer_2008_0', journeyOffer='e'.repeat(64);
const journeyCard={...adult,card:{...adult.card,revision:50,year:2013,age:18}};
next.push({result:journeyCard});$('refresh').click();await settle();
next.push({result:{revision:50,contacts:[{id:journeyTarget,name:'Known contact',alive:true}]}});$('contacts').click();await settle();
next.push({result:{revision:50,contact_id:journeyTarget,name:'Known contact',alive:true,invitation_blocker:null,shared_goal_participant_blocker:null,year:2013,reply:'Recorded contact',choices:[]}});flatten($('choices')).find(x=>x.textContent==='Known contact').click();await settle();
const invitePreview={revision:50,year:2013,target_id:journeyTarget,participant_name:'Known contact',action:'invite_date',offer_digest:journeyOffer,response:'accept',reason:'recorded_readiness',evidence_index:8};
next.push({result:invitePreview});flatten($('choices')).find(x=>x.textContent==='Preview inviting Known contact on a date').click();await settle();assert.equal(requests.at(-1).body.name,'preview_relationship_journey');assert.equal(requests.at(-1).body.args.epoch,undefined);
const inviteButton=flatten($('choices')).find(x=>x.textContent.startsWith('Confirm exactly:'));confirms=false;const noInvite=requests.length;inviteButton.click();await settle();assert.equal(requests.length,noInvite);confirms=true;
const datingStatus={stage:'dating',journey:{participant_id:journeyTarget,steps:[{year:2013,action:'invite_date',response:'accept',event_index:9}]},revision:51,year:2013,participant_name:'Known contact',choices:['withdraw'],note:'Not marriage.'};
next.push({result:{status:'completed'}},{result:{...journeyCard,card:{...journeyCard.card,revision:51}}},{result:datingStatus});inviteButton.click();await settle();assert.deepEqual(requests.at(-3).body,{name:'relationship_journey_decide',args:{revision:50,target_id:journeyTarget,step:'invite_date',offer_digest:journeyOffer,epoch:GAME_EPOCH}});
assert.match($('story').textContent,/dating/);
next.push({result:{stage:'pending',revision:51,choices:[],pending:{job_id:'pending'}}});flatten($('choices')).find(x=>x.textContent==='Preview: End the relationship').click();await settle();assert.ok(!flatten($('choices')).some(x=>x.textContent.startsWith('Confirm exactly:')));
assert.equal(next.length,0);console.log('PASS browser actual journey controls, independent response, explicit confirm, exact digest/revision/epoch and pending suppression');
// Exact ordered outing controls; read, cancel, then explicit digest-bound commit.
next.push({result:{...journeyCard,card:{...journeyCard.card,revision:51}}});$('refresh').click();await settle();
next.push({result:{revision:51,contacts:[{id:journeyTarget,name:'Known contact',alive:true}]}});$('contacts').click();await settle();
next.push({result:{revision:51,outing_options:{modes:['social','date'],activities:['gym','healthy_dinner','movie']},contact_id:journeyTarget,name:'Known contact',alive:true,year:2013,reply:'Recorded contact',choices:[]}});flatten($('choices')).find(x=>x.textContent==='Known contact').click();await settle();
flatten($('choices')).find(x=>x.textContent==='Plan a shared outing').click();const picks=flatten($('choices')).filter(x=>x.tagName==='select');
['gym','healthy_dinner','movie','date'].forEach((v,i)=>picks[i].value=v);
const budget=flatten($('choices')).find(x=>x.tagName==='input');budget.value='100.001';const nInvalid=requests.length;flatten($('choices')).find(x=>x.textContent==='Preview exact outing').click();await settle();assert.equal(requests.length,nInvalid);budget.value='100';
const moment={revision:51,target_id:journeyTarget,participant_name:'Known contact',activities:['gym','healthy_dinner','movie'],labels:['Gym','Healthy dinner','Movie'],mode:'date',budget_cents:10000,quoted_cents:8900,minutes:255,response:'accept',reason:'ready',offer_digest:'a'.repeat(64)};
next.push({result:moment});flatten($('choices')).find(x=>x.textContent==='Preview exact outing').click();await settle();
assert.deepEqual(requests.at(-1).body,{name:'preview_living_moment',args:{target_id:journeyTarget,activities:moment.activities,mode:'date',budget_cents:10000}});
assert.match($('story').textContent,/89.00/);
const momentButton=flatten($('choices')).find(x=>x.textContent==='Confirm exact outing and response');confirms=false;const nMoment=requests.length;momentButton.click();await settle();assert.equal(requests.length,nMoment);confirms=true;
next.push({result:{status:'completed'}},{result:{...journeyCard,card:{...journeyCard.card,revision:52}}},{result:{revision:52,remaining_proposals:7,recent:[{year:2013,event_index:13,description:'Recorded outing',impacts:{spent_cents:8900,minutes:255}}]}});momentButton.click();await settle();
assert.deepEqual(requests.at(-3).body,{name:'living_moment_decide',args:{revision:51,target_id:journeyTarget,activities:moment.activities,mode:'date',budget_cents:10000,offer_digest:moment.offer_digest,epoch:GAME_EPOCH}});
assert.match($('story').textContent,/Recorded outing/);assert.equal(next.length,0);console.log('PASS browser ordered moment, exact fictional cost, cancel and digest-bound confirmation');
// Structured life-action browser: exact partner-chosen trip, cancel, confirmation.
next.push({result:{...journeyCard,card:{...journeyCard.card,revision:52}}});$('refresh').click();await settle();
next.push({result:{revision:52,contacts:[{id:journeyTarget,name:'Known contact',alive:true}]}});$('contacts').click();await settle();
next.push({result:{revision:52,social_blocker:null,date_blocker:null,contact_id:journeyTarget,name:'Known contact',alive:true,year:2013,reply:'Recorded contact',choices:[]}});flatten($('choices')).find(x=>x.textContent==='Known contact').click();await settle();
flatten($('choices')).find(x=>x.textContent==='Plan a journey together').click();
const travelParams={target_id:journeyTarget,days:30,scope:'international',mode:'date',budget_cents:1000000};
const travelOffer={kind:'journey',parameters:travelParams,revision:52,destination_name:'Lisbon, Portugal',experiences:['Art walk'],days:30,quoted_cents:974500,response:'alternative',reason:'companion_leave_denied',offer_digest:'f'.repeat(64)};
next.push({result:travelOffer});flatten($('choices')).find(x=>x.textContent==='Preview exact journey').click();await settle();
assert.deepEqual(requests.at(-1).body,{name:'preview_life_action',args:{kind:'journey',parameters:travelParams}});
assert.match($('story').textContent,/Lisbon/);assert.match($('story').textContent,/9745.00/);
assert.match($('story').textContent,/Trip status · alternative/);
assert.doesNotMatch($('story').textContent,/Predicted response/);
const exactTravel=flatten($('choices')).find(x=>x.textContent==='Record constraint only · no trip');
confirms=false;const nTravel=requests.length;exactTravel.click();await settle();assert.equal(requests.length,nTravel);confirms=true;
next.push({result:{status:'completed'}},{result:{...journeyCard,card:{...journeyCard.card,revision:53}}});exactTravel.click();await settle();
assert.deepEqual(requests.at(-2).body,{name:'life_action_decide',args:{revision:52,kind:'journey',parameters:travelParams,offer_digest:travelOffer.offer_digest,epoch:GAME_EPOCH}});
assert.equal(next.length,0);console.log('PASS browser shared journey exact quote, companion leave constraint, cancellation and confirmation');
// Exercise the generated browser handler, including a declined confirmation.
next.push({result:{...played,card:{...played.card,revision:1000}}});
$('refresh').click();await settle();
assert.equal($('renew-save').hidden,false);
const beforeRenew=requests.length;
confirms=false;$('renew-save').click();await settle();
assert.equal(requests.length,beforeRenew);
confirms=true;next.push({result:{status:'renewed'}},{result:played});
$('renew-save').click();await settle();
assert.deepEqual(requests[beforeRenew],{path:'/save/renew',body:{revision:1000,confirmation:'RENEW'},epoch:GAME_EPOCH});
assert.equal($('renew-save').hidden,true);
assert.equal(next.length,0);
console.log('PASS browser renewal requires confirmation, posts displayed epoch, refreshes and hides at new revision');

// Day and cents travel through the actual generated composer, preview and confirmation.
{
const agenda={day_used_through:6,plan_spending_cents:0,plan_limit_cents:null,
 invoice_remaining_cents:{utilities:12000},course_minutes:{},titles_by_location_event:{},
 rules:{pay_bill:{label:'Pay utilities',minimum_minutes:15,fixed_cents:null,subjects:[{id:'utilities',label:'Utilities'}]}}};
const available={kinds:['rest','pay_bill'],contracts:agenda,remaining_activity_minutes:9600};
const chooseText=t=>flatten($('choices')).find(e=>e.textContent===t);
next.push({result:{revision:1,kinds:[{kind:'everyday',availability:available}]}});
chooseText('Choose what to do today').click();await settle();
chooseText('Compose everyday actions').click();
const control=t=>flatten($('choices')).find(e=>e.tagName==='label'&&e.textContent.startsWith(t)).children[0];
const kind=control('Activity 1');
kind.value='pay_bill';kind.onchange();
control('Catalog subject 1').value='utilities';
control('Debt, gift, invoice or limit dollars 1').value='10.01';
const terms={actions:[{kind:'pay_bill',subject:'utilities',minutes:60,amount_cents:1001,day:7}],budget_cents:10000};
const offer={kind:'everyday',parameters:terms,revision:1,activity_day:7,minutes:60,quoted_cents:1001,offer_digest:'b'.repeat(64)};
next.push({result:offer});chooseText('Preview exact activities').click();await settle();
assert.deepEqual(requests.at(-1).body,{name:'preview_life_action',args:{kind:'everyday',parameters:terms}});
assert.match($('story').textContent,/Activity day 7/);
const confirmPlan=chooseText('Confirm exact displayed action'), prior=requests.length;
confirms=false;confirmPlan.click();await settle();assert.equal(requests.length,prior);
confirms=true;next.push({result:{status:'completed'}},{result:{...played,card:{...played.card,revision:2}}});
confirmPlan.click();await settle();
assert.deepEqual(requests[prior].body,{name:'life_action_decide',args:{revision:1,kind:'everyday',parameters:terms,offer_digest:offer.offer_digest,epoch:GAME_EPOCH}});
assert.equal(next.length,0);
console.log('PASS browser exact day, invoice cents, cancellation and epoch-bound commit');
}

// No file elements exist in the staged page. Exercise initialization and refresh.
set.clear();
for(const [,tag,id,attrs] of gamePage('File restore is unavailable.').matchAll(/<(\w+)[^>]*\bid="([^"]+)"([^>]*)>/g)){
 const x=new El(tag);x.hidden=attrs.includes('hidden');set.set(id,x);
}
for(const id of ['import-save','save-file','restore'])assert.equal($(id),undefined);
const stagedStart=requests.length;
next.push({result:first});
vm.runInNewContext(script,{...context});
await settle();
assert.equal($('welcome').hidden,false);
next.push({result:played});
$('refresh').click();
await settle();
assert.equal($('export-save').hidden,false);
assert.deepEqual(requests.slice(stagedStart).map(r=>r.body.name),['show_life_card','show_life_card']);
assert.equal(next.length,0);
console.log('PASS staged empty and active cards render without file controls or restore requests');
