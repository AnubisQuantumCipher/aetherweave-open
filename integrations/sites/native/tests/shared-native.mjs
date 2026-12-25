import vm from 'node:vm';
import {script} from '../source/web.mjs';
import {roomRace} from './room-race.mjs';
// Full native Worker, pinned Pyodide and mandatory Wasm authority, isolated D1.
import {Miniflare} from 'miniflare';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
const source=new URL('../source/',import.meta.url);
const dir=fileURLToPath(new URL('../build/worker/',import.meta.url));
const names=['index.js','dashboard.mjs','web.mjs','pilot-limits.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>p.endsWith('.wasm')||p.endsWith('.bin')).map(p=>'assets/'+p)];
const modules=names.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(dir+'/'+p)}));
const mf=new Miniflare({modules,compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
const database=await mf.getD1Database('DB');
async function roundTrip(owner,epoch,revision){
 const fresh='synthetic-restore';
 async function transfer(action,player,generation,body){
  const r=await mf.dispatchFetch('http://localhost/save/'+action,{
   method:'POST',headers:{origin:'http://localhost','content-type':'application/json',
    'oai-authenticated-user-id':player,'x-aetherweave-epoch':generation},
   body:JSON.stringify(body)});
  return r.json();
 }
 const save=(await transfer('export',owner,epoch,{revision})).result;
 assert.equal(save.revision,revision);
 // Pass the actual browser handler through the native Worker, without
 // normalizing the selected file or using a live owner.
 const raw=JSON.stringify(save), marker=script.lastIndexOf("run('show_life_card');");
 assert.ok(marker>0);
 for(const [label,prefix] of [['literal','"revision":999,'],['escaped','"revi\\u0073ion":999,']]){
  const isolated='synthetic-ambiguous-'+label, nodes=new Map(), requests=[], replies=[];
  const get=id=>{if(!nodes.has(id))nodes.set(id,{dataset:{}});return nodes.get(id);};
  const context=vm.createContext({document:{getElementById:get,querySelectorAll:()=>[]},
   performance,setInterval,clearInterval,AbortSignal,crypto,TextDecoder,confirm:()=>true,
   fetch:async(p,opts)=>{requests.push(opts.body);assert.equal(p,'/save/import');
    const r=await mf.dispatchFetch('http://localhost'+p,{...opts,headers:{...opts.headers,
     origin:'http://localhost','oai-authenticated-user-id':isolated}});
    replies.push(await r.clone().json());return r;}});
  vm.runInContext(script.slice(0,marker),context,{timeout:10000});
  vm.runInContext("current={stage:'start',epoch:'initial'}",context);
  const ambiguous='{'+prefix+raw.slice(1);
  get('save-file').files=[new Blob([ambiguous])];
  await get('restore').onclick();
  assert.deepEqual(requests,[ambiguous]);
  assert.equal(replies.length,1);assert.equal(replies[0].ok,false);
  assert.match(replies[0].error,/Duplicate portable request key/);
  for(const table of ['players','jobs']){
   const r=await database.prepare('SELECT COUNT(*) n FROM '+table+' WHERE owner=?').bind(isolated).first();
   assert.equal(r.n,0);
  }
 }
 console.log('PASS exact browser envelope reaches native strict parser; no row or job for duplicate keys');

 const corrupt={...save,checkpoint_sha256:'0'.repeat(64)};
 assert.equal((await transfer('import',fresh,'initial',corrupt)).ok,false);
 assert.equal((await transfer('import',owner,epoch,save)).ok,false);
 const restored=await transfer('import',fresh,'initial',save);
 assert.equal(restored.ok,true,restored.error);
 assert.notEqual(restored.result.epoch,epoch);
 assert.equal((await transfer('export',fresh,epoch,{revision})).ok,false);
 const again=await transfer('export',fresh,restored.result.epoch,{revision});
 assert.deepEqual(again.result,save);
 console.log('PASS portable transfer, different owner and epoch, corruption and overwrite rejection');
}
async function exercise(){
 for(const f of ['0000_players','0001_pilot_limits','0002_owner_incarnations'])for(const q of fs.readFileSync(new URL(f+'.sql',source),'utf8').split('--> statement-breakpoint'))if(q.trim())await database.prepare(q.trim()).run();
 const buildRead=await mf.dispatchFetch('http://localhost/build-info');
 assert.equal(buildRead.status,200);
 const identity=await buildRead.json();
 assert.equal(identity.format,'aetherweave-build-v1');
 assert.match(identity.version,/^\d+\.\d+\.\d+$/);
 const {createHash}=await import('node:crypto');
 const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
 assert.equal(identity.wrapper_source_sha256,sha(fs.readFileSync(new URL('index.js',source))));
 for(const [file,digest] of Object.entries(identity.runtime_files))assert.equal(sha(fs.readFileSync(dir+file)),digest);
 const {build_id,...fields}=identity;
 assert.equal(build_id,sha(JSON.stringify(fields)));
 assert.ok(identity.runtime_files['assets/authority-m1.wasm']);
 assert.equal((await database.prepare("SELECT COUNT(*) n FROM players").first()).n,0);
 console.log("PASS exact public build identity and unauthenticated read with no player rows");
 if(process.argv[2]==='--contact-lookup'){
  const {run}=await import('./contact-lookup.mjs');
  return run({fetch:async r=>mf.dispatchFetch(r.url,{
   method:r.method,headers:Object.fromEntries(r.headers),body:await r.text()
  })},database);
 }
 if(process.argv[2]==='--intent-continuity'){
  const {run}=await import('./intent-continuity.mjs');
  return run({fetch:async r=>mf.dispatchFetch(r.url,{method:r.method,headers:Object.fromEntries(r.headers),body:await r.text()})},database);
 }
 if(process.argv[2]==='--career-guide'){
  const {run}=await import('./career-guide.mjs');
  return run({fetch:async r=>mf.dispatchFetch(r.url,{
   method:r.method,headers:Object.fromEntries(r.headers),body:await r.text()
  })},database);
 }
 if(process.argv[2]==='--aspiration-evidence'){
  const {run}=await import('./aspiration-evidence.mjs');
  return run({fetch:async r=>mf.dispatchFetch(r.url,{
   method:r.method,headers:Object.fromEntries(r.headers),body:await r.text()
  })},database);
 }
 if(process.argv[2]==='--outing-context'){
  const {run}=await import('./outing-context.mjs');
  return run({fetch:async r=>mf.dispatchFetch(r.url,{
   method:r.method,headers:Object.fromEntries(r.headers),body:await r.text()
  })},database);
 }
 if(process.argv[2]==='--pending-only'){
  const {pendingProjection}=await import('./promise-guidance.mjs');
  return pendingProjection({fetch:async r=>mf.dispatchFetch(r.url,{
   method:r.method,headers:Object.fromEntries(r.headers),body:await r.text()
  })},database);
 }
 const owner='synthetic-shared';
 const state=()=>database.prepare('SELECT revision,checkpoint_sha256 FROM players WHERE owner=?').bind(owner).first();
 async function request(site,name,args={}){
  const start=performance.now();
  const body=site?{name,args}:{jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}};
  const r=await mf.dispatchFetch('http://localhost/'+(site?'play':'mcp'),{
   method:'POST',headers:{origin:'http://localhost','oai-authenticated-user-id':owner,'content-type':'application/json'},
   body:JSON.stringify(body)});
  const value=await r.json();
  console.log(site?'Site':'MCP',name,r.status,Math.round(performance.now()-start)+'ms',(await state())?.revision);
  return site?value:value.result;
 }
 const initial=(await request(true,'start_life',{epoch:'initial',seed:1})).result;
 assert.equal(initial.revision,1);
 assert.ok(initial.capacity);
 assert.equal(initial.pending,null);
 const {epoch}=initial;
 await interleave(request,state,epoch);
 await race(request,state,epoch);
 await roundTrip(owner,epoch,5);
 await roomRace(request,state,epoch,database,owner);
}

async function interleave(request,state,epoch){
 const target_id='mother_of_prot_1';
 const original=await state();
 const scene=(await request(true,'relationship_scene',{target_id})).result;
 assert.match(scene.proposal_blocker,/18/);
 const bad=await request(true,'preview_life_action',{kind:'proposal',parameters:{target_id}});assert.equal(bad.ok,false);
 assert.equal(bad.error,scene.proposal_blocker);
 assert.deepEqual(await state(),original);
 const enabled=(await request(true,'configure_ambient',{epoch,revision:1,mode:'enable'})).result;
 assert.equal(enabled.revision,2);
 const plan=(await request(true,'year_plan')).result;
 const plan_id=plan.choices.find(c=>c.id==='health_focus').id;
 const walk={target_id,activities:['walk'],mode:'social',budget_cents:0};
 const q=(await request(false,'preview_living_moment',walk)).structuredContent;
 assert.equal(q.quoted_cents,0);
 const walkDone=(await request(false,'living_moment_decide',{...walk,epoch,revision:2,offer_digest:q.offer_digest})).structuredContent;
 assert.equal(walkDone.card.moment_receipt.impacts.spent_cents,0);
 assert.equal(walkDone.revision,3);
 const walked=await state();
 const site=await request(true,'play_planned_year',{revision:plan.revision,plan_id,epoch});
 assert.equal(site.code,'REVISION_CONFLICT');
 assert.deepEqual([site.offered_revision,site.current_revision],[2,3]);
 assert.deepEqual(await state(),walked);
 const old=(await request(false,'year_plan')).structuredContent;
 const rest={kind:'everyday',parameters:{actions:[{kind:'rest',subject:'',minutes:60,amount_cents:0}],budget_cents:0}};
 const preview=(await request(true,'preview_life_action',rest)).result;
 assert.equal(preview.revision,3);
 const write={...rest,epoch,revision:3,offer_digest:preview.offer_digest};
 const done=(await request(true,'life_action_decide',write)).result;
 assert.deepEqual([done.before_revision,done.after_revision],[3,4]);
 assert.ok(done.worker_elapsed_ms>=0);
 const before=await state();
 const chat=await request(false,'play_planned_year',{revision:old.revision,plan_id,epoch});
 assert.equal(chat.isError,true);
 assert.match(chat.content[0].text,/REVISION_CONFLICT/);
 assert.equal(chat.structuredContent.current_revision,4);
 assert.equal(chat.structuredContent.offered_revision,3);
 assert.equal((await request(true,'life_action_decide',write)).ok,false);
 const invalid=await request(true,'play_planned_year',{revision:4,epoch,plan_id:'nonexistent'});
 assert.equal(invalid.ok,false);
 assert.equal(invalid.code,undefined);
 assert.deepEqual(await state(),before);
}

async function race(request,state,epoch){
 const plan_id='health_focus';
 const fresh=(await request(false,'year_plan')).structuredContent;
 assert.ok(fresh.choices.some(c=>c.id===plan_id));
 const args={epoch,revision:fresh.revision,plan_id};
 const races=await Promise.all([request(true,'play_planned_year',args),request(false,'play_planned_year',args)]);
 const winner=[races[0].result,races[1].structuredContent].find(r=>r?.card?.year_summary);
 assert.equal(winner.after_revision,5);
 assert.equal(winner.before_revision,4);
 assert.ok(winner.engine_ms>=0&&winner.plan_check_ms>=0);
 console.log('Annual native D1/Pyodide timing (ms)',winner.plan_check_ms,winner.engine_ms,winner.worker_elapsed_ms);
 assert.equal((await state()).revision,5);
 assert.equal((await database.prepare("SELECT COUNT(*) n FROM jobs WHERE status='completed'").first()).n,5);
 const card=(await request(true,'show_life_card')).result.card;
 assert.equal(card.year,2001);
 assert.equal(card.year_summary.revision,5);
 assert.ok(card.year_summary.events.some(e=>e.title.startsWith('Achievement:')));
 assert.equal((await request(false,'play_planned_year',args)).isError,true);
 assert.equal((await state()).revision,5);
}
try{await exercise();}finally{await mf.dispose();}
