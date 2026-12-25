// See intent-protocol.md. Only wired to the local, in-memory shared-surfaces harness.
import {retryRace} from './retry-race.mjs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';

const host='https://example.invalid';
const owner='synthetic-intents';
const site='play', chat='mcp';
const emit=row=>console.log(JSON.stringify(row));
const digest=raw=>createHash('sha256').update(raw).digest('hex');

function harness(worker,DB,sql,interrupt){
 const player=sql.prepare('SELECT * FROM players WHERE owner=?');
 const jobs=sql.prepare('SELECT * FROM jobs WHERE owner=? ORDER BY base_revision');
 const state=()=>player.get(owner);
 const world=()=>JSON.parse(JSON.parse(state().checkpoint).active).world;
 const revision=()=>state()?.revision??0;
 let epoch='initial',intent=1,count=0;
 const begin=id=>{intent=id;};
 async function call(path,name,args={},mode='read',who=owner,origin=host){
  assert.ok(++count<=100);
  const before=state(),base=revision(),prior=jobs.all(owner);
  const foreign=who!==owner?player.get(who):null;
  const body=path===site?{name,args}:path!==chat?args:{
   jsonrpc:'2.0',id:count,...(name==='tools/list'?{method:name}:{method:'tools/call',params:{name,arguments:args}})};
  const start=performance.now();
  const res=await worker.fetch(new Request(host+'/'+path,{method:'POST',body:JSON.stringify(body),
   headers:{origin,'content-type':'application/json','oai-authenticated-user-id':who,
    'x-aetherweave-epoch':who===owner?epoch:'initial'}}),{DB});
  const raw=await res.json(),ms=Math.round(performance.now()-start);
  const ok=path===chat?raw.result?.isError===false||!!raw.result?.tools:raw.ok;
  const r=path===chat?raw.result?.structuredContent??raw.result:raw.result;
  const error=raw.error??raw.result?.content?.[0]?.text;
  const {worker_elapsed_ms,engine_ms,plan_check_ms}=r??{};
  emit({intent,path,name,mode,ms,worker_elapsed_ms,engine_ms,plan_check_ms,base,after:revision(),
   before_revision:r?.before_revision,after_revision:r?.after_revision,status:res.status,ok,error:ok?undefined:error,hash:state()?.checkpoint_sha256});
  if(mode!=='commit')assert.deepEqual(state(),before);
  if(!['commit','pending','cancel'].includes(mode))assert.deepEqual(jobs.all(owner),prior);
  if(mode==='deny'){
   assert.equal(ok,false);
   if(who!==owner)assert.deepEqual(player.get(who),foreign);
   assert.equal(raw.result?.structuredContent?.card,undefined);
   assert.ok(typeof error==='string'&&error.length<=500);
   assert.equal(r?.card??r?.checkpoint??r?.job,undefined);
   if(origin!==host)assert.equal(res.status,403);
   return {error,r};
  }
  assert.equal(ok,true,error);
  if(mode==='commit'){
   const row=state(),job=jobs.all(owner).at(-1);
   assert.equal(r.status,'completed');
   if(base>0&&name!=='retry_pending')assert.deepEqual([r.before_revision,r.after_revision],[base,base+1]);
   if(base>2)assert.equal(JSON.parse(row.checkpoint).paused,JSON.parse(before.checkpoint).paused);
   assert.deepEqual([revision(),r.revision,r.card.revision],[base+1,base+1,base+1]);
   assert.equal(digest(row.checkpoint),row.checkpoint_sha256);
   assert.equal(r.checkpoint_sha256,row.checkpoint_sha256);
   assert.deepEqual([job.status,job.base_revision,job.job_id,job.result_sha256],
    ['completed',base,r.job_id,r.checkpoint_sha256]);
   if(base===0)epoch=r.epoch;
   assert.equal(r.epoch,epoch);
  }
  return r;
 }
 const write=(path,name,args)=>call(path,name,{epoch,revision:revision(),...args},'commit');
 return {begin,call,write,revision,interrupt,epoch:()=>epoch,player,world};
}

async function setup(h){
 const {call,write,epoch}=h;
 const tools=(await call(chat,'tools/list')).tools.map(t=>t.name);
 emit({tools});
 for(const tool of ['start_life','new_life','resume_life','play_one_year','play_planned_year',
  'year_plan','life_action_catalog','preview_life_action','life_action_decide','show_life_card',
  'cancel_pending','retry_pending','poll_turn'])assert.ok(tools.includes(tool),tool);
 const first=(await call(site,'start_life',{seed:1,epoch:epoch()},'commit')).card;
 assert.equal(first.age,5);
 assert.equal(h.world().seed,1);
 h.begin(2);
 const paused=(await write(site,'new_life',{seed:3})).card.paused;
 assert.equal(paused.length,1);
 const back=(await write(chat,'resume_life',{slot:paused[0].slot})).card;
 assert.deepEqual([back.name,back.age,back.year],[first.name,first.age,first.year]);
 assert.equal(h.world().seed,1);
 emit({paused,identity:back.name});
 h.begin(3);
 for(let i=0;i<9;i++)await write(site,'play_one_year',{choice_id:'drift'});
 for(const action of ['learn','practice','practice','practice']){
  const plan_id=action+':negotiation';
  assert.ok((await call(chat,'year_plan')).choices.some(c=>c.id===plan_id));
  await write(site,'play_planned_year',{plan_id});
 }
}

function everyday(kind,subject,minutes,budget_cents=0){
 return {kind:'everyday',parameters:{actions:[{kind,subject,minutes,amount_cents:0}],budget_cents}};
}

async function catalog(h,cash){
 const c=await h.call(chat,'life_action_catalog');
 const a=c.kinds[0].availability;
 assert.equal(a.contracts.room_v1.cash_cents,cash);
 assert.ok(c.kinds.some(k=>k.kind==='journey'));
 return a;
}

async function settle(h,args){
 const q=await h.call(site,'preview_life_action',args);
 const {offer_digest}=q;
 assert.equal(q.revision,h.revision());
 const r=(await h.write(chat,'life_action_decide',{...args,offer_digest})).card.life_action_receipt;
 emit({action:args.parameters.actions[0].kind,quote:q,receipt:r});
 assert.ok(r.tags.includes(offer_digest));
 const world=h.world(),event=world.event_log[r.event_index];
 assert.equal(world.current_year,q.year);
 assert.equal(event.actor_id,q.actor_id);
 assert.deepEqual(event.tags,r.tags);
 assert.deepEqual(event.impacts,r.impacts);
 assert.equal(r.impacts.minutes,args.parameters.actions[0].minutes);
 assert.deepEqual(world.event_log[r.event_index-1].impacts,q.outcomes[0].impacts);
 assert.equal(r.impacts.spent_cents,q.quoted_cents);
 assert.equal(q.quoted_cents,args.parameters.budget_cents);
 return {q,r};
}

async function earning(h){
 const a=await catalog(h,0);
 emit({available:a});
 assert.ok(a.jobs.some(job=>job.id==='salesperson'&&job.blocker===null));
 assert.equal(a.kind_blockers.inventory_count_v1,null);
 assert.ok(a.contracts.rules.inventory_count_v1.subjects.some(s=>s.id==='inventory'));
 assert.ok(a.contracts.rules.course.subjects.some(s=>s.id==='kitchen'));
 for(const k of ['apply_job','work','course','rent_room_v1'])assert.ok(a.kinds.includes(k),k);
 const job=await settle(h,everyday('apply_job','salesperson',60));
 assert.equal(job.q.outcomes[0].impacts.accepted,1);
 assert.equal(job.q.outcomes[0].impacts.salary_quote_cents,4340000);
 const shift=await settle(h,everyday('work','',480));
 assert.ok(shift.q.outcomes[0].impacts.performance_delta>0);
 assert.match(shift.q.pay_timing,/No cash/);
 await catalog(h,0);
 const course=everyday('course','kitchen',60,2500);
 const refused=await h.call(site,'preview_life_action',course); emit({refused}); assert.equal(refused.status,'refused'); assert.ok(refused.read_only&&refused.error&&!refused.offer_digest);
 h.begin(4);
 const task=await settle(h,everyday('inventory_count_v1','inventory',120));
 const pay=task.r.inventory_count_v1;
 assert.deepEqual(pay,{...task.q.inventory_count_v1,settled:true});
 assert.deepEqual([pay.minutes,pay.task_gross_cents,pay.withheld_cents,pay.task_net_cents],[120,3200,640,2560]);
 await catalog(h,2560);
 h.begin(5);
 await settle(h,course);
 await catalog(h,60);
 const exact=await h.call(chat,'voice_plan',{plan_id:'financial_focus'});
 assert.ok(exact.selected.reason.includes('$0.60'),exact.selected.reason);
 h.begin(8);
 const plan_id='education_study';
 assert.ok((await h.call(site,'year_plan')).choices.some(c=>c.id===plan_id));
 const f=(await h.write(chat,'play_planned_year',{plan_id})).card.year_summary.finances;
 emit({finances:f});
 const b=f.budget;
 assert.equal(f.payroll.budget_event_index,b.event_index);
 assert.deepEqual([b.gross_cents,b.tax_cents,f.cash_open_cents,f.cash_close_cents,f.debt_close_cents],
  [3038000,607600,60,189180,0]);
 assert.equal(b.gross_cents-b.tax_cents-b.essential_cents-b.discretionary_cents,189180-60);
 assert.equal(f.prior_vocational_fees.paid_cents,2500);
 assert.equal(f.payroll.separate_tuition_debit_cents,0);
 assert.equal(f.inventory_count_v1.step_index,pay.step_index);
 assert.equal(f.inventory_count_v1.combined_net_earnings_cents,2430400+2560);
}

async function housing(h){
 const {call,epoch,write,revision}=h;
 h.begin(7);
 const a=await catalog(h,189180);
 const parameters={target_id:a.actor_id,mode:'solo',scope:'international',days:3,budget_cents:100000};
 const trip=await call(site,'preview_life_action',{kind:'journey',parameters});
 emit({trip});
 assert.deepEqual([trip.quoted_cents,trip.reason,trip.response],[131900,'budget_exceeded','decline']);
 h.begin(10);
 const old=await call(site,'year_plan');
 emit({plans:old.choices.map(c=>c.id)});
 const plan_id='health_focus';
 assert.ok(old.choices.some(c=>c.id===plan_id));
 h.begin(6);
 const room=a.contracts.room_v1;
 const lease=await settle(h,everyday('rent_room_v1',room.location_id,30,120000));
 assert.deepEqual(lease.r.room_v1,lease.q.room_v1);
 assert.equal((await catalog(h,69180)).contracts.room_v1.occupied,true);
 h.begin(10);
 const stale=await call(chat,'play_planned_year',{epoch:epoch(),revision:old.revision,plan_id},'deny');
 assert.match(stale.error,/REVISION_CONFLICT/);
 assert.deepEqual([stale.r.offered_revision,stale.r.current_revision],[old.revision,revision()]);
 const fresh=await call(chat,'year_plan');
 assert.equal(fresh.revision,revision());
 // Explicit classic fallback for drift. Never treat it as a contextual plan.
 emit({plannedDrift:fresh.choices.some(c=>c.id==='drift')});
 const turn=await write(site,'play_one_year',{choice_id:'drift'});
 const f=turn.card.year_summary.finances,b=f.budget;
 emit({afterLease:f});
 assert.equal(b.rent_step_index,lease.r.room_v1.step_index);
 assert.equal(b.essential_cents+120000,b.full_essential_cents);
 assert.equal(f.cash_open_cents,69180);
 assert.equal(f.cash_close_cents-f.cash_open_cents-(f.debt_close_cents-f.debt_open_cents),
  b.gross_cents-b.tax_cents-b.essential_cents-b.discretionary_cents);
 await call(chat,'play_one_year',{revision:fresh.revision,epoch:epoch(),choice_id:'drift'},'deny');
}

async function pending(h){
 const {call,revision,epoch,interrupt}=h;
 h.begin(9);
 const args={revision:revision(),epoch:epoch(),choice_id:'drift'};
 interrupt();
 const q=await call(chat,'play_one_year',args,'pending');
 assert.equal(q.status,'pending');
 const cancel={job_id:q.job_id,epoch:epoch(),base_revision:revision(),confirmed:true};
 await call(site,'cancel_pending',{...cancel,base_revision:revision()-1},'deny');
 assert.equal((await call(site,'cancel_pending',cancel,'cancel')).status,'cancelled');
 await call(chat,'retry_pending',{epoch:epoch(),job_id:q.job_id},'deny');
 h.begin(11);
 const web=await call(site,'show_life_card'),mcp=await call(chat,'show_life_card');
 for(const key of ['revision','year','age','name','paused'])assert.deepEqual(web.card[key],mcp.card[key]);
 assert.equal(mcp.pending,null);
 interrupt();
 const again=await call(site,'play_one_year',args,'pending');
 assert.equal(again.status,'pending');
 const recovered=await call(chat,'retry_pending',{job_id:again.job_id,epoch:epoch()},'commit');
 assert.equal(recovered.job_id,again.job_id);
 assert.notEqual(again.job_id,q.job_id);
 const save=await call('save/export','export',{revision:revision()});
 const other='synthetic-restore';
 const restored=await call('save/import','import',save,'restore',other);
 assert.notEqual(restored.epoch,epoch());
 assert.equal(h.player.get(other).checkpoint,save.checkpoint);
 h.begin(12);
 const outsider='synthetic-outsider';
 await call('save/export','export',{revision:revision()},'deny',outsider);
 await call(chat,'poll_turn',{job_id:again.job_id},'deny',other);
 const now={...args,revision:revision()};
 await call(site,'play_one_year',{...now,epoch:restored.epoch},'deny');
 await call(site,'play_one_year',now,'deny',owner,'https://foreign.invalid');
 assert.equal(h.player.get(outsider),undefined);
 assert.equal(h.player.get(other).checkpoint,save.checkpoint);
}

export async function run(...args){
 const h=harness(...args);
 await setup(h);
 await earning(h);
 await housing(h);
 await pending(h);
 await retryRace(...args);
 assert.equal(h.revision(),24);
 emit({completed:h.revision()});
}
