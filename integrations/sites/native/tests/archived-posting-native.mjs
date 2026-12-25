// Actual packaged Worker, real Pyodide and D1 with disposable generated checkpoints.
import {Miniflare} from 'miniflare';
import fs from 'node:fs';
import {resolve} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const profile=process.env.AW_PRIVATE?'private':'shared';
const dir=process.env.AW_PRIVATE?resolve(process.env.AW_PRIVATE):resolve('build/worker');
const migrations=resolve(dir,'../drizzle');
const root=resolve(process.argv[2]);
const data=name=>fs.readFileSync(resolve(root,name),'utf8');
const exp=JSON.parse(data('expected.json'));
const {founder,heir}=exp;
const sha=s=>createHash('sha256').update(s).digest('hex');
const names=['index.js',...fs.readdirSync(dir).filter(p=>p!=='index.js'&&(p.endsWith('.js')||p.endsWith('.mjs'))),...fs.readdirSync(dir+'/assets').filter(p=>p.endsWith('.wasm')||p.endsWith('.bin')).map(p=>'assets/'+p)];
assert.equal(names.length,profile==='shared'?93:91);
const mf=new Miniflare({modules:names.map(p=>({path:p,contents:fs.readFileSync(dir+'/'+p),type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule'})),compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
const epoch='b'.repeat(32),shared=profile==='shared',known={};
try{
 const DB=await mf.getD1Database('DB');
 for(const f of fs.readdirSync(migrations).sort())for(const q of fs.readFileSync(resolve(migrations,f),'utf8').split('--> statement-breakpoint'))if(q.trim())await DB.prepare(q.trim()).run();
 async function seed(label,rev,packed=true,corrupt=false){
  const owner='synthetic-archive-'+label;let cp=data('s'+rev+(packed?'.cp':'.raw'));
  if(corrupt){const o=JSON.parse(cp);o.years['2013'].pop();cp=JSON.stringify(o)}
  const card=data('s'+rev+'.card');
  await DB.prepare('INSERT INTO players(owner,revision,card_json,checkpoint,checkpoint_sha256,last_job) VALUES(?,?,?,?,?,?)').bind(owner,rev,card,cp,sha(cp),'1'.repeat(64)).run();
  if(shared)await DB.prepare('INSERT INTO owner_incarnations VALUES(?,?)').bind(owner,epoch).run();
  return owner;
 }
 const row=owner=>DB.prepare('SELECT * FROM players WHERE owner=?').bind(owner).first();
 async function call(owner,name,args={},reject=false,who=owner,chat=true){
  const before=await row(owner);
  const body=chat?{jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}}:{name,args};
  const r=await mf.dispatchFetch('http://localhost/'+(chat?'mcp':'play'),{method:'POST',headers:{origin:'http://localhost','oai-authenticated-user-id':who,'content-type':'application/json'},body:JSON.stringify(body)});
  const v=await r.json();const x=chat?v.result?.structuredContent:v.result,failed=!!(chat?(v.error||v.result?.isError):!v.ok);
  assert.deepEqual(await row(owner),before);
  if(reject){assert.ok(failed||x?.error,name+' unexpectedly returned '+JSON.stringify(v).slice(0,250));assert.equal(x?.event,undefined);return}
  assert.ok(!failed&&!x?.error,name+' '+JSON.stringify(v).slice(0,450));return x;
 }
 const scope=(revision,protagonist_id,event_index,event_year,actor_id=founder,generation=epoch)=>({revision,protagonist_id,event_index,event_year,actor_id,...(shared?{epoch:generation}:{})});
 for(const rev of [82,83,84,85]){
  const who=rev===82?founder:heir,actorCurrent=rev===82;
  for(const packed of [false,true]){
   const owner=await seed(rev+'-'+packed,rev,packed);
   const read=async(i,y,actor=founder)=>call(owner,'recorded_event_evidence',scope(rev,who,i,y,actor));
   const first=await read(31,2013);const p=first.event.recorded_posting;
   assert.deepEqual(p.amounts,{minutes:60,spent_cents:2500,certified:0});
   assert.equal(p.actor_id,founder);assert.equal(p.current_protagonist,actorCurrent);
   const budget=(await read(36,2013)).event.recorded_posting;
   assert.equal(budget.current_protagonist,actorCurrent);
   assert.equal(budget.amounts.gross_cents,3038000);assert.equal(budget.amounts.tax_cents,607600);
   assert.equal(budget.amounts.cash_after_cents,189180);assert.equal(budget.amounts.cash_before_cents,60);
   assert.equal(budget.amounts.essential_cents,1800000);assert.equal(budget.amounts.discretionary_cents,441280);
   const inv=(await read(28,2013)).event.recorded_posting;assert.equal(inv.amounts.task_net_cents,2560);
   const rent=(await read(41,2014)).event.recorded_posting;assert.equal(rent.amounts.spent_cents,120000);
   const budget3=(await read(45,2014)).event.recorded_posting;assert.equal(budget3.amounts.rent_step_index,41);
   assert.equal(budget3.amounts.prepaid_rent_cents,120000);assert.equal(budget3.amounts.full_essential_cents,1800000);
   assert.equal(budget3.amounts.essential_cents,1680000);
   assert.equal((await read(32,2013)).event.recorded_posting,undefined);
   if(rev===85){const current=(await read(exp.heir_payment_event,2075,heir)).event.recorded_posting;assert.equal(current.actor_id,heir);assert.equal(current.current_protagonist,true);assert.deepEqual(current.amounts,{minutes:15,spent_cents:4500});await call(owner,'recorded_event_evidence',scope(rev,who,exp.heir_payment_event,2075),true)}
   const search=await call(owner,'read_life_history',{year:2013,person:'Alex Rivera'});
   assert.equal(search.events.length,6);assert.equal(search.earlier_events_unchecked,true);
   const fixture=JSON.parse(data('s'+rev+'.raw')), log=JSON.parse(fixture.active).world.event_log;
   const candidateOffsets=shared&&packed?JSON.parse(data('s'+rev+'.cp')).years['2013']:log.map((_,i)=>i);
   const last=search.events.at(-1).event_index;
   assert.ok(candidateOffsets.includes(last));
   assert.equal(search.searched_recent_events,candidateOffsets.length-candidateOffsets.indexOf(last));
   assert.ok(search.searched_recent_events<candidateOffsets.length);
   assert.equal((await call(owner,'read_life_history',{year:2013,person:'Samir Rivera'})).events.length,0);
   for(const delta of [{revision:rev-1},{actor_id:heir},{event_year:2014},...(rev>82?[{protagonist_id:founder}]:[]),...(shared?[{epoch:'initial'}]:[])])await call(owner,'recorded_event_evidence',{...scope(rev,who,31,2013),...delta},true);
   await call(owner,'recorded_event_evidence',scope(rev,who,31,2013),true,'unrelated');
   const vals={p,budget,inv,rent,budget3,events:search.events};
   if(!packed)known[rev]=vals;else assert.deepEqual(vals,known[rev]);
   console.log('PASS',profile,rev,packed?'packed':'plain',sha((await row(owner)).checkpoint));
  }
 }
 const invalid=await seed('invalid',84,true,true);await call(invalid,'recorded_event_evidence',scope(84,heir,31,2013),true);
 await call(invalid,'read_life_history',{year:2013},true);
 if(shared){
  const owner=await seed('renew',1000,true),before=await row(owner);
  const prior=(await call(owner,'recorded_event_evidence',scope(1000,heir,31,2013))).event.recorded_posting;
  const r=await mf.dispatchFetch('http://localhost/save/renew',{method:'POST',headers:{origin:'http://localhost','oai-authenticated-user-id':owner,'x-aetherweave-epoch':epoch,'content-type':'application/json'},body:JSON.stringify({revision:1000,confirmation:'RENEW'})});
  const v=await r.json();assert.equal(v.ok,true,v.error);const n=v.result;assert.equal(n.revision,1);assert.notEqual(n.epoch,epoch);
  const after=await row(owner);assert.notEqual(before.checkpoint_sha256,after.checkpoint_sha256);
  assert.equal(after.revision,1);
  const fresh=(await call(owner,'recorded_event_evidence',scope(1,heir,31,2013,founder,n.epoch))).event.recorded_posting;assert.deepEqual(fresh,prior);
  await call(owner,'recorded_event_evidence',scope(1000,heir,31,2013),true);
  console.log('PASS explicit synthetic Shared renewal preserves historical posting, new epoch and stale denial',after.checkpoint_sha256);
 }
 console.log('PASS',profile,'exact archived posting, inheritance attribution, invalid archive denial');
}finally{await mf.dispose()}
