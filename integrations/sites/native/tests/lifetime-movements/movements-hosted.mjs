import {Miniflare} from 'miniflare';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import vm from 'node:vm';
import {pathToFileURL} from 'node:url';
const priv=!!process.env.AETHERWEAVE_TEST_PRIVATE_INDEX,dir='build/worker',mig=process.env.AETHERWEAVE_TEST_PRIVATE_MIGRATIONS??'source';
const names=['index.js','dashboard.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...(!priv?['web.mjs','pilot-limits.mjs']:[]),...fs.readdirSync(dir+'/assets').filter(p=>/\.(wasm|bin)$/.test(p)).map(p=>'assets/'+p)];
const mf=new Miniflare({modules:names.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(p==='index.js'&&priv?process.env.AETHERWEAVE_TEST_PRIVATE_INDEX:dir+'/'+p)})),compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
const f=JSON.parse(fs.readFileSync(process.argv[2]+'/movement-fixtures.json','utf8')),h=x=>createHash('sha256').update(x).digest('hex');
const db=await mf.getD1Database('DB'),row=who=>db.prepare('SELECT * FROM players WHERE owner=?').bind(who).first(),epochs=new Map();
let seq=0;
function args(who){return priv?{}:{epoch:epochs.get(who)??'initial'};}
async function request(who,path,body,ep=epochs.get(who)??'initial'){
 const r=await mf.dispatchFetch('http://localhost/'+path,{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':who,'x-aetherweave-epoch':ep},body:JSON.stringify(body)});const json=await r.json();return {status:r.status,bytes:Buffer.byteLength(JSON.stringify(json)),json};
}
async function rpc(who,name,a={}){return(await request(who,'mcp',{jsonrpc:'2.0',id:++seq,method:'tools/call',params:{name,arguments:a}})).json.result;}
const ok=r=>{assert.equal(r.isError,false,JSON.stringify(r));return r.structuredContent;};
const portable=c=>({format:'aetherweave-save',version:1,revision:c.card.revision,checkpoint:c.checkpoint,checkpoint_sha256:h(c.checkpoint)});
async function open(who,c){
 if(priv)await db.prepare('INSERT INTO players(owner,revision,card_json,checkpoint,checkpoint_sha256,last_job) VALUES(?,?,?,?,?,?)').bind(who,c.card.revision,JSON.stringify(c.card),c.checkpoint,h(c.checkpoint),h(who)).run();
 else{const i=(await request(who,'save/import',portable(c))).json;assert.equal(i.ok,true,JSON.stringify(i));epochs.set(who,i.result.epoch);const exported=(await request(who,'save/export',{revision:c.card.revision})).json;assert.deepEqual(exported.result,portable(c));}
 assert.equal((await row(who)).checkpoint_sha256,h(c.checkpoint));
}
const linesContext=vm.createContext({document:{getElementById:()=>({}),querySelectorAll:()=>[]},crypto});
const {script}=await import(pathToFileURL(process.cwd()+'/source/web.mjs'));
vm.runInContext(script.slice(0,script.lastIndexOf("run('show_life_card');")),linesContext,{timeout:1000});
const render=new vm.Script('annualMovementLines(summary)');
try{
 for(const n of fs.readdirSync(mig).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(mig+'/'+n,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 for(const [name,c] of Object.entries(f)){
  const who='movement-'+name;await open(who,c.prior);const prior=await row(who),expected=c.expected.card.year_summary;
  assert(expected.finances.movements_v1);assert.equal(ok(await rpc(who,'show_life_card')).card.year_summary?.finances?.movements_v1,undefined);
  const a={...c.args,...args(who)};
  let result,t0=performance.now();
  if(name==='transfer'){
   // Actual previously reserved job + exact caller retry, no approximate receipt.
   const id=h(who+'-pending');await db.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES(?,?,?,?,?,'pending')").bind(who,id,c.prior.card.revision,c.action,JSON.stringify(Object.fromEntries(Object.entries(c.args).sort(([a],[b])=>a.localeCompare(b))))).run();
   result=ok(await rpc(who,'retry_pending',{job_id:id,...args(who)}));assert.equal(result.job_id,id);assert.deepEqual([result.before_revision,result.after_revision],[c.prior.card.revision,c.expected.card.revision]);
   assert.equal((await rpc(who,'retry_pending',{job_id:id,...args(who)})).isError,true);
  }else if(name==='education'){
   const calls=await Promise.all([rpc(who,c.action,a),rpc(who,c.action,a)]);
   const completed=calls.filter(x=>x.structuredContent?.status==='completed');assert(completed.length>=1);
   result=completed[0].structuredContent;for(const x of completed)assert.deepEqual(x.structuredContent.card.year_summary,expected);
  }else result=ok(await rpc(who,c.action,a));
  const elapsed=Math.round(performance.now()-t0),after=await row(who);
  assert.equal(result.status,'completed',JSON.stringify(result));assert.equal(after.revision,c.expected.card.revision);assert.equal(result.checkpoint_sha256,c.expected.sha);assert.equal(after.checkpoint_sha256,c.expected.sha);assert.equal(after.checkpoint,c.expected.checkpoint);
  assert.deepEqual(result.card.year_summary,expected);assert.deepEqual(JSON.parse(after.card_json).year_summary,expected);
  const read=ok(await rpc(who,'show_life_card'));assert.deepEqual(read.card.year_summary,expected);assert.deepEqual(await row(who),after);
  const dup=await rpc(who,c.action,a);assert.equal(dup.isError,true);assert.deepEqual(await row(who),after);
  const m=expected.finances.movements_v1,bytes=Buffer.byteLength(JSON.stringify(m));assert(m.entries.length<=32&&bytes<=8192);linesContext.summary=result.card.year_summary;const lines=render.runInContext(linesContext);assert(!lines.join(' ').match(/unavailable|undefined|NaN/));assert.equal(lines.length,m.entries.length+(m.entries.length?1:0)+(m.income_cleared_at_close?1:0));
  // Fresh portable restore does not invent transient movement provenance.
  if(!priv){const exported=(await request(who,'save/export',{revision:after.revision})).json;assert.equal(exported.result.checkpoint,c.expected.checkpoint);const restore='restore-'+name;await open(restore,c.expected);const card=ok(await rpc(restore,'show_life_card')).card;assert.equal(card.year_summary?.finances?.movements_v1,undefined);assert.equal((await row(restore)).checkpoint_sha256,after.checkpoint_sha256);}
  console.log(JSON.stringify({name,profile:priv?'private':'shared',revision:after.revision,hash:after.checkpoint_sha256,entries:m.entries.length,movementBytes:bytes,localHostedElapsedMs:elapsed,cardBytes:Buffer.byteLength(after.card_json),receiptExact:true,storedReadExact:true,staleDuplicateRefused:true,renderLines:lines.length}));
 }
 const packed=JSON.parse(fs.readFileSync(process.argv[2]+'/packed-movement.json','utf8')),who='packed-movement';
 if(priv)await open(who,packed.renewed);
 else{
  await open(who,packed.packed);
  const priorEpoch=epochs.get(who),renewed=(await request(who,'save/renew',{revision:1000,confirmation:'RENEW'})).json;
  assert.equal(renewed.ok,true,JSON.stringify(renewed));assert.equal(renewed.result.revision,1);epochs.set(who,renewed.result.epoch);assert.notEqual(renewed.result.epoch,priorEpoch);
  assert.equal((await rpc(who,packed.action,{...packed.args,epoch:priorEpoch})).isError,true);
 }
 const reopened=await row(who);assert.equal(reopened.checkpoint_sha256,packed.renewed.sha);
 assert.equal(ok(await rpc(who,'show_life_card')).card.year_summary?.finances?.movements_v1,undefined);assert.deepEqual(await row(who),reopened);
 const advanced=ok(await rpc(who,packed.action,{...packed.args,...args(who)}));assert.equal(advanced.status,'completed');assert.equal(advanced.checkpoint_sha256,packed.expected.sha);assert.deepEqual(advanced.card.year_summary,packed.expected.card.year_summary);assert.equal((await row(who)).checkpoint_sha256,packed.expected.sha);
 console.log('PASS packed renewal/read/annual receipt exact '+(priv?'private':'shared'));
}finally{await mf.dispose();}
