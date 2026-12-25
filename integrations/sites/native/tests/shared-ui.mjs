// Execute the actual Site script with disposable DOM and network fixtures.
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {script} from '../source/web.mjs';

const nodes=new Map(),created=[],requests=[];
function element(tag){
 const node={tag,dataset:{},children:[],setAttribute(){},
  append(child){this.children.push(child);child.parentElement=this;},
  replaceChildren(){this.children=[];}};
 created.push(node);
 return node;
}
function get(id){
 if(!nodes.has(id))nodes.set(id,element(id));
 return nodes.get(id);
}
const epoch='a'.repeat(32);
const world={stage:'playing',revision:2,name:'Alex',year:2000,age:5,epoch};
let confirmed=false;
const context=vm.createContext({
 document:{getElementById:get,createElement:element,querySelectorAll:()=>created},
 crypto,performance,setInterval,clearInterval,AbortSignal,confirm:()=>confirmed,
 fetch:async(path,options)=>{
  assert.equal(path,'/play');
  const {name,args}=JSON.parse(options.body);
  requests.push(name);
  if(name==='play_planned_year'){
   assert.deepEqual(args,{revision:2,plan_id:'health_focus',epoch});
   return Response.json({ok:false,code:'REVISION_CONFLICT',error:'Stale plan'},{status:409});
  }
  if(name==='preview_life_action')return Response.json({ok:true,result:{error:'Ineligible',epoch}});
  assert.equal(name,'show_life_card');
  return Response.json({ok:true,result:{card:{...world,revision:3},epoch}});
 }
});
const run=code=>vm.runInContext(code,context,{timeout:3600000});
run(script.slice(0,script.lastIndexOf("run('show_life_card');")));
const labels=()=>get('choices').children.map(b=>b.textContent).join('|');
const scene={...world,contact_id:'mother',name:'Zara',alive:true,reply:'Hello',topic_note:'Journal #4'};
context.scene=scene;
context.world=world;
run('render(world);renderScene(scene,scene.contact_id)');
assert.doesNotMatch(labels(),/marriage proposal|journey together/);
scene.proposal_blocker='Family members cannot propose.';
run('renderScene(scene,scene.contact_id)');
assert.match(get('story').textContent,/Simulated reply.*Hello.*Journal #4.*Family members/s);
assert.doesNotMatch(labels(),/marriage proposal/);
run("renderScene({...scene,name:'Partner',contact_id:'partner',proposal_blocker:null},'partner')");
assert.match(labels(),/marriage proposal/);
await run("read('preview_life_action',{},renderLifeActionPreview)");
assert.equal(get('game').hidden,false);
assert.match(get('status').textContent,/Ineligible/);
run('renderJourneyForm({...world,contact_id:"player"},true)');
assert.doesNotMatch(labels()+get('story').textContent,/partner|independent|their/i);
context.offer={...world,kind:'journey',parameters:{mode:'solo',budget_cents:100000},quoted_cents:131900,
 response:'decline',reason:'budget_exceeded',leave:{player:{employed:false}},offer_digest:'x'};
run('renderLifeActionPreview(offer)');
assert.match(get('story').textContent,/Over cap by \$319.00/);
assert.doesNotMatch(get('story').textContent,/Independent|[{}]/);
assert.doesNotMatch(labels(),/Confirm/);
run("renderLifeActionPreview({...offer,response:'accept',reason:'ready',quoted_cents:43400})");
assert.match(labels(),/Confirm/);
run("renderLifeActionPreview({...world,kind:'everyday',quoted_cents:0,outcomes:[{description:'Rest',impacts:{stress_delta:0.1+0.2}}]})");
assert.match(get('story').textContent,/stress delta 0.3$/);
run("renderPlan({...world,choices:[{id:'health_focus',label:'Health'}]})");
const choose=get('choices').children[0].children[1];
choose.onclick();
assert.deepEqual(requests,['preview_life_action']);
confirmed=true;
choose.onclick();
choose.onclick();
await new Promise(resolve=>setImmediate(resolve));
assert.deepEqual(requests,['preview_life_action','play_planned_year','show_life_card']);
assert.equal(run('current.revision'),3);
assert.match(get('status').textContent,/Loaded revision 3/);
assert.equal(get('game').hidden,false);
console.log('PASS Site controls, preview recovery, solo cap, rounding, cancellation, double-click and conflict refresh');

// A confirmed response with a checked current card needs no second fetch.
const budget={gross_cents:3038000,tax_cents:607600,essential_cents:1800000,
 discretionary_cents:441280,savings_cents:189120,draw_cents:0,borrowing_cents:0,
 debt_service_cents:0,unmet_cents:0,event_index:12};
const summary={revision:4,events:[{event_index:11,event_year:2014,title:'Family event'}],
 finances:{cash_open_cents:0,cash_close_cents:189120,debt_open_cents:0,debt_close_cents:0,
 opening_annual_wage_cents:4340000,other_cash_change_cents:0,other_debt_change_cents:0,budget}};
const result={card:{...world,revision:4,year_summary:summary},capacity:{},pending:null,
 status:'completed',before_revision:3,after_revision:4,revision:4,epoch};
context.fetch=async(path,options)=>{
 assert.equal(path,'/play');
 requests.push(JSON.parse(options.body).name);
 return Response.json({ok:true,result});
};
await run("run('play_planned_year',{revision:3,plan_id:'education_study'})");
assert.equal(requests.length,4);
assert.equal(requests.at(-1),'play_planned_year');
assert.match(get('story').textContent,/#11 · 2014 · Family event/);
assert.match(get('story').textContent,/Cash \$0.00 → \$1891.20/);
assert.match(get('story').textContent,/tax \$6076.00/);
assert.match(get('status').textContent,/Revision 3 → 4/);
console.log('PASS checked commit avoids extra fetch and shows revision, events and allocation');

const buy={label:'Buy a studio title',minimum_minutes:90};
const move={label:'Move home',minimum_minutes:120,subjects:[{id:'ashford',label:'Ashford'}]};
const combined={steps:['buy_title','move_home'],cost_cents:3040000,minutes:210,
 cash_gap_cents:1,limit_gap_cents:0,blocker:null};
const moveOnly={steps:['move_home'],cost_cents:40000,minutes:120,cash_gap_cents:0,limit_gap_cents:0};
context.housing={contracts:{rules:{buy_title:buy,move_home:move},titles_by_location_event:{}},
 studio_comparison:{cash_cents:3039999,limit_remaining_cents:3040000,estimates:[combined,moveOnly]}};
const panel=()=>{
 run('renderStudio(current,housing)');
 return get('choices').children.find(el=>el.tag==='section').children;
};
assert.match(panel()[0].textContent,/Cash short by \$0.01/);
assert.equal(panel().length,1);
context.housing.studio_comparison.cash_cents=3040000;
combined.cash_gap_cents=0;
let requested;
context.fetch=async(path,options)=>{
 requested=JSON.parse(options.body);
 return Response.json({ok:true,result:{epoch,error:'Preview stopped by fixture'}});
};
panel()[1].onclick();
await new Promise(resolve=>setImmediate(resolve));
assert.deepEqual(requested,{name:'preview_life_action',args:{kind:'everyday',parameters:{
 budget_cents:3040000,actions:[{kind:'buy_title',subject:'ashford',minutes:90,amount_cents:0},
 {kind:'move_home',subject:'ashford',minutes:120,amount_cents:0}]}}});
context.housing.contracts.titles_by_location_event.ashford=14;
assert.match(panel()[0].textContent,/evidence #14/);
assert.match(panel()[2].textContent,/Preview Move home/);
moveOnly.blocker='A shared move requires a separate agreement.';
assert.equal(panel().length,2);
context.housing.contracts.occupied_studio='ashford';
assert.equal(panel().length,1);
console.log('PASS studio gaps, ordered preview only, ownership and shared move restrictions');

const place={id:'hometown',label:'Hometown'};
context.rooms={kind_blockers:{},contracts:{plan_limit_cents:null,plan_spending_cents:0,
 room_v1:{year:2013,location_id:place.id,occupied:false,terms:'No automatic renewal.',cash_cents:119999},
 rules:{rent_room_v1:{label:'Rent a local room',fixed_cents:120000,minimum_minutes:30,subjects:[place]},
 leave_room_v1:{label:'Leave rented room',fixed_cents:0,minimum_minutes:15,subjects:[place]}}}};
run('renderRoom(current,rooms)');
assert.match(get('story').textContent,/Cash short by \$0.01/);
assert.equal(get('choices').children.length,0);
context.rooms.contracts.room_v1.cash_cents=120000;
run('renderRoom(current,rooms)');
get('choices').children[0].onclick();
await new Promise(resolve=>setImmediate(resolve));
assert.deepEqual(requested,{name:'preview_life_action',args:{kind:'everyday',parameters:{
 budget_cents:120000,actions:[{kind:'rent_room_v1',subject:'hometown',minutes:30,amount_cents:0}]}}});
Object.assign(context.rooms.contracts.room_v1,{occupied:true,cash_cents:0,paid_cents:120000,step_index:24});
run('renderRoom(current,rooms)');
assert.match(get('story').textContent,/Occupied.*evidence #24/s);
assert.match(labels(),/Preview Leave rented room/);
console.log('PASS room affordability guard, preview only, occupancy and voluntary exit');

context.paySummary=structuredClone(summary);
context.paySummary.finances.payroll={budget_event_index:12,settlement_wage_cents:4340000,
 employed:true,sick_pay_percent:100,intensive_study_attended:true,study_pay_percent:70,
 wage_reduction_cents:1302000,separate_tuition_debit_cents:0,after_tax_cents:2430400};
const payText=run('yearText(paySummary)');
assert.match(payText,/Wage at settlement \$43400.00/);
assert.match(payText,/Attended intensive study · 70% pay/);
assert.match(payText,/Wage reduction \$13020.00 · Separate tuition debit \$0.00/);
assert.match(payText,/After tax \$24304.00/);
context.paySummary.finances.payroll.budget_event_index=11;
assert.doesNotMatch(run('yearText(paySummary)'),/Wage at settlement/);
console.log('PASS annual payroll reconciliation and mismatched evidence fallback');
context.paySummary.finances.prior_vocational_fees={paid_cents:5000,step_indices:[3,4],note:'Already reflected in cash.'};
assert.match(run('yearText(paySummary)'),/already paid \$50.00 · #3, #4/);

context.topic={...scene,topic_context:{event_index:4},topic_preview:{event_index:4,tool:'preview_living_moment',
 args:{activities:['walk'],mode:'social',target_id:'mother',budget_cents:0}}};
run('renderScene({...topic,revision:current.revision,epoch:current.epoch},"mother")');
get('choices').children.find(el=>el.textContent==='Preview a walk together').onclick();
await new Promise(resolve=>setImmediate(resolve));
assert.deepEqual(requested,{name:'preview_living_moment',args:context.topic.topic_preview.args});
run('renderScene({...topic,topic_context:{event_index:7}},"mother")');
assert.doesNotMatch(labels(),/Preview a walk/);
run('renderScene({...topic,pending:true},"mother")');
assert.equal(get('choices').children.length,0);
console.log('PASS topic evidence, read-only invitation and pending controls');

context.jobView={kind:'everyday',availability:{kind_blockers:{inventory_count_v1:null},
 contracts:{pay_timing:'Separate inventory job'}}};
run('renderLifeActionCatalog({...current,kinds:[jobView]})');
get('choices').children.find(el=>el.textContent.startsWith('Preview inventory')).onclick();
await new Promise(resolve=>setImmediate(resolve));
assert.deepEqual(requested,{name:'preview_life_action',args:{kind:'everyday',parameters:{
 budget_cents:0,actions:[{kind:'inventory_count_v1',subject:'inventory',minutes:120,amount_cents:0}]}}});
context.jobView.availability.kind_blockers.inventory_count_v1='Already paid';
run('renderLifeActionCatalog({...current,kinds:[jobView]})');
assert.doesNotMatch(labels(),/Preview inventory/);
run('renderLifeActionPreview({...current,kind:"everyday",quoted_cents:0,inventory_count_v1:{cash_before_cents:0,cash_after_cents:2560}})');
assert.match(get('story').textContent,/Projected cash \$0.00 → \$25.60/);
context.paySummary.finances.inventory_count_v1={step_index:10,task_net_cents:2560,withheld_cents:640,
 combined_net_earnings_cents:2432960,note:'Previously settled.'};
assert.match(run('yearText(paySummary)'),/Inventory job #10 · Already paid \$25.60.*Combined net earnings before expenses \$24329.60/s);
console.log('PASS inventory preview only, cap and separate annual earnings');

confirmed=false;
const priorCount=requests.length;
run(`renderMomentPreview({...current,target_id:"friend",participant_name:"Friend",labels:["walk"],
 quoted_cents:0,minutes:45,response:"decline",reason:"relationship_boundary",offer_digest:"test",
 feedback:"The current relationship record shows conflict is high."})`);
assert.match(get('story').textContent,/Predicted response.*decline.*conflict is high/s);
assert.doesNotMatch(get('story').textContent,/low trust|relationship boundary/i);
get('choices').children.find(el=>el.textContent==='Record response only').onclick();
assert.equal(requests.length,priorCount);
run(`renderMomentPreview({...current,target_id:"friend",participant_name:"Friend",labels:["museum"],
 quoted_cents:3000,minutes:90,response:"alternative",reason:"different_preference",offer_digest:"test",
 alternative_activities:["walk"]})`);
assert.match(get('story').textContent,/Quoted outing · \$30\.00.*If recorded · \$0\.00 spent · 0 minutes.*Suggested different outing: walk/s);
get('choices').children.find(el=>el.textContent==='Record response only').onclick();
assert.equal(requests.length,priorCount);
run(`renderMomentPreview({...current,target_id:"friend",participant_name:"Friend",labels:["walk"],
 quoted_cents:0,minutes:45,response:"accept",reason:"ready",offer_digest:"test"})`);
assert.match(labels(),/Confirm exact outing and response/);
assert.doesNotMatch(labels(),/Record response only/);
run("renderScene({...scene,outing_boundary:{note:'No more outings this year. Response #7.'}},'mother')");
assert.match(get('story').textContent,/Response #7/);
assert.doesNotMatch(labels(),/Plan a shared outing/);
run(`render({...world,relationship_receipt:{year:2000,event_index:8,
 impacts:{trust_delta:1,affection_delta:2.718281},note:'No agreement implied.'}})`);
assert.match(get('story').textContent,/Recorded #8.*Trust \+1.00.*Affection \+2.72.*No agreement implied/s);
console.log('PASS predicted refusal, cancellation, response evidence and rounded effects');

run(`renderMomentPreview({...current,target_id:"friend",participant_name:"Friend",labels:["coffee"],
 quoted_cents:1200,minutes:45,response:"decline",reason:"relationship_boundary",offer_digest:"fixture",
 feedback:"Trust is low.",contact_option:{tool:"inspect_contact",target_id:"friend",
 choice:{label:"Express appreciation"},note:"Separate free choice."}})`);
assert.match(get('story').textContent,/Quoted outing · \$12\.00.*If recorded · \$0\.00 spent · 0 minutes/s);
assert.match(labels(),/Review free option · Express appreciation/);
get('choices').children.find(el=>el.textContent.startsWith('Review free option')).onclick();
await new Promise(resolve=>setImmediate(resolve));
assert.deepEqual(requested,{name:'relationship_scene',args:{target_id:'friend',topic:''}});
console.log('PASS coffee preview opens a contact read only');

context.annualPeople={...context.paySummary,from_year:2013,participation:{
 rule:'annual_contact_v1',year:2013,event_index:22,contacts:[
  {name:'Alex',status:'participates',response_index:null},
  {name:'Sam',status:'prior_refusal',response_index:21},
  {name:'Lee',status:'not_willing',response_index:null}]}};
const participationText=run('yearText(annualPeople)');
assert.match(participationText,/Shared time #22 · Alex\nSam · respected response #21 · no further request/);
assert.doesNotMatch(participationText,/Shared time #22 · .*Lee/);
context.annualPeople.participation.year=2012;
assert.doesNotMatch(run('yearText(annualPeople)'),/Shared time #22/);
console.log('PASS annual participants, prior refusal evidence and mismatched year suppression');

run("renderLifeActionPreview({...offer,...current,parameters:{mode:'social',budget_cents:1}})");
assert.match(get('story').textContent,/Trip status · decline/);
assert.doesNotMatch(get('story').textContent,/Predicted response/);
assert.match(labels(),/Record constraint only/);
assert.equal(run("actionResponseText({activity:'care_visit',response_index:20,response:'decline',scheduled_minutes:60})"),
 'Care offer #20 · decline · 60 minutes scheduled · No shared visit');
assert.equal(run("actionResponseText({activity:'travel',response_index:8,response:'decline',reason:'budget_exceeded'})"),
 'Trip conditions #8 · decline · budget exceeded · No trip or spending');
assert.match(run("actionResponseText({activity:'travel',responder_id:'n',response_index:8,response:'accept',reason:'ready',completion_index:9})"),
 /Travel response #8.*Trip #9/);
console.log('PASS distinct trip conditions, recorded care time and linked trip response');

context.study={actor_id:'p',solo:{kind:'everyday'},contacts:[{name:'Rae',age:21,target_id:'n'}]};
const studyMenu=()=>run("renderLifeActionCatalog({...current,study_options_v1:study,kinds:[{kind:'everyday',availability:{actor_id:'p'}}]})");
const pickStudy=prefix=>get('choices').children.find(el=>el.textContent.startsWith(prefix)).onclick();
studyMenu();
pickStudy('Study alone or with someone');
assert.match(get('story').textContent,/Each person can decline/);
pickStudy('Preview studying with Rae');
await new Promise(resolve=>setImmediate(resolve));
assert.deepEqual(requested,{name:'preview_living_moment',args:{target_id:'n',activities:['study'],mode:'social',budget_cents:0}});
run(`renderMomentPreview({...current,participant_name:'Rae',target_id:'n',activities:['study'],labels:['study together'],
 mode:'social',minutes:60,quoted_cents:0,response:'decline',reason:'relationship_boundary',solo_study_v1:study.solo})`);
pickStudy('Leave this preview');
await new Promise(resolve=>setImmediate(resolve));
assert.deepEqual(requested,{name:'preview_life_action',args:{kind:'everyday',parameters:{
 actions:[{kind:'study',subject:'',minutes:60,amount_cents:0}],budget_cents:0}}});
studyMenu();
pickStudy('Study alone or with someone');
const lastRead=requested;
pickStudy('Leave without choosing');
assert.equal(requested,lastRead);
run("renderLifeActionCatalog({...current,pending:{job_id:'q'},study_options_v1:study})");
assert.doesNotMatch(labels(),/Study/);
console.log('PASS separate study previews, inert exit and pending suppression');

run(`renderLifeActionCatalog({...current,reading_hour_v1:{note:'Read for 60 minutes.'},
 kinds:[{kind:'everyday',availability:{kind_blockers:{reading_hour_v1:null}}}]})`);
get('choices').children.find(e=>e.textContent.startsWith('Preview a community reading hour')).onclick();
await new Promise(resolve=>setImmediate(resolve));
assert.deepEqual(requested,{name:'preview_life_action',args:{kind:'everyday',parameters:{budget_cents:0,
 actions:[{kind:'reading_hour_v1',subject:'reading',minutes:60,amount_cents:0}]}}});
assert.match(run("readingText({day:1,outcome:'withdrew',contact_minutes:30,discussion_minutes:0,settled:false})"),
 /Predicted.*leaves at halfway.*30 minutes for the other reader.*0 minutes together/);
assert.match(run("readingText({day:2,outcome:'discussed',contact_minutes:60,discussion_minutes:30,settled:true,step_index:7})"),
 /Recorded reading hour #7.*30 minutes together/);
console.log('PASS reading hour preview and settled attendance distinction');

context.annualExample={revision:44,protagonist_id:'p',from_year:2036,to_year:2037,events:[],
 finances:{cash_open_cents:9685596,cash_close_cents:9936876,debt_open_cents:0,debt_close_cents:0,
  budget:{event_index:183,gross_cents:3297000},movements_v1:{
   actor_id:'p',year:2036,revision:44,budget_event_index:183,income_open_cents:3261000,
   income_close_cents:0,income_cleared_at_close:'deceased',entries:[
    {index:0,account:'annual_income',source:'income_basis',before_cents:3261000,credit_cents:36000,debit_cents:0,after_cents:3297000},
    {index:1,account:'liquid_savings',source:'budget',before_cents:9685596,credit_cents:251280,debit_cents:0,after_cents:9936876},
    {index:2,account:'annual_income',source:'income_clear',before_cents:3297000,credit_cents:0,debit_cents:3297000,after_cents:0}]}}};
const movementText=()=>run("annualMovementLines(annualExample).join(' ')");
assert.match(movementText(),/cleared after death.*\$32970\.00.*No cash was taken back/);
const movement=context.annualExample.finances.movements_v1;
movement.income_cleared_at_close='incarcerated';
assert.match(movementText(),/after incarceration/);
movement.entries[1].source='transfer_in';
assert.match(movementText(),/Transfer received · purpose unclassified/);
movement.entries[1].source='unclassified';
assert.match(movementText(),/Unclassified movement/);
for(const key of ['actor_id','revision','year','budget_event_index']){
 const old=movement[key];
 movement[key]='unrelated';
 assert.match(movementText(),/unavailable/);
 movement[key]=old;
}
movement.entries[1].credit_cents++;
assert.match(movementText(),/unavailable/);
delete context.annualExample.finances.movements_v1;
assert.equal(movementText(),'');
console.log('PASS movement amounts, actor, period, budget, clearance and absent historical detail');

const priorRequest=requested;
run(`renderLifeActionCatalog({...current,everyday_only:true,kinds:[{kind:'everyday',
 availability:{kinds:['recreation'],recreation:{choices_v1:['Drawing','Puzzles']}}}]})`);
assert.doesNotMatch(labels(),/proposal|journey/i);
get('choices').children.find(e=>e.textContent==='Compose everyday actions').onclick();
const selector=get('choices').children.find(e=>e.textContent==='Choose recreation 1 ').children[0];
assert.equal(selector.tag,'select');
assert.deepEqual(selector.children.map(e=>e.value),['','Drawing','Puzzles']);
assert.equal(selector.value,'');
assert.equal(requested,priorRequest);
console.log('PASS staged recreation menu has no implicit choice or request');

const shownPrompts=[];
context.confirm=message=>{shownPrompts.push(message);return false;};
context.due=[{target_id:'mother',event_index:3,completion_index:9,name:'Meera',
 note:'Promise #3 is due. Confirm outing #9 separately before advancing.'}];
run("renderMomentStatus({...current,due_promises:due,remaining_proposals:1})");
assert.match(get('story').textContent,/Promise #3/);
get('choices').children.find(e=>e.textContent.startsWith('Acknowledge outing #9')).onclick();
assert.match(shownPrompts.pop(),/Meera.*promise #3/);
run("renderPlan({...current,due_promises:due,choices:[{id:'health_focus',label:'Health'}]})");
get('choices').children.find(e=>e.tag==='article').children[1].onclick();
assert.match(shownPrompts.pop(),/Promise #3.*before advancing/);
assert.equal(requested,priorRequest);
run("renderMomentStatus({...current,pending:{job_id:'test'},due_promises:due})");
assert.doesNotMatch(labels(),/Acknowledge/);
console.log('PASS explicit promise acknowledgment, annual warning, cancelled confirmations and pending guard');
