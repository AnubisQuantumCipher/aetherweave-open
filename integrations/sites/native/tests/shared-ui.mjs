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
