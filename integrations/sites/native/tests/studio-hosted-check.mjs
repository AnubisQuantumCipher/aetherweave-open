import {Miniflare} from 'miniflare';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const dir='build/worker';
const names=['index.js','dashboard.mjs','web.mjs','pilot-limits.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>/\.(wasm|bin)$/.test(p)).map(p=>'assets/'+p)];
const modules=names.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(dir+'/'+p)}));
const mf=new Miniflare({modules,compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
const base='http://localhost';
const fixture=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const db=await mf.getD1Database('DB');
const action={kind:'everyday',parameters:{actions:[
 {kind:'buy_title',subject:'ashford',minutes:90,amount_cents:0},
 {kind:'move_home',subject:'ashford',minutes:120,amount_cents:0}],budget_cents:3040000}};
async function web(who,name,args={}){
 const r=await mf.dispatchFetch(base+'/play',{method:'POST',headers:{'Content-Type':'application/json','Origin':base,'oai-authenticated-user-id':who},body:JSON.stringify({name,args})});
 return {status:r.status,...await r.json()};
}
async function rpc(who,name,args={}){
 const r=await mf.dispatchFetch(base+'/mcp',{method:'POST',headers:{'Content-Type':'application/json','oai-authenticated-user-id':who},body:JSON.stringify({jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}})});
 return (await r.json()).result;
}
function value(r){assert.equal(r.isError,false,JSON.stringify(r));return r.structuredContent;}
function ok(r){assert.equal(r.ok,true,JSON.stringify(r));return r.result;}
async function transfer(op,who,epoch,body){
 const r=await mf.dispatchFetch(base+'/save/'+op,{method:'POST',headers:{'Content-Type':'application/json','Origin':base,'X-AetherWeave-Epoch':epoch,'oai-authenticated-user-id':who},body:JSON.stringify(body)});
 return ok(await r.json());
}
const row=who=>db.prepare("SELECT revision,checkpoint_sha256,checkpoint FROM players WHERE owner=?").bind(who).first();
const view=cat=>cat.kinds.find(k=>k.kind==='everyday').availability.studio_comparison;
const catalog=async who=>value(await rpc(who,'life_action_catalog'));
try{
 for(const f of ['0000_players.sql','0001_pilot_limits.sql','0002_owner_incarnations.sql'])for(const q of fs.readFileSync('source/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 for(const who of ['short','exact']){
  const imported=await transfer('import',who,'initial',fixture[who]);const {epoch,revision}=imported.card;
  const before=await row(who);
  const cat=await catalog(who),site=ok(await web(who,'life_action_catalog'));
  assert.deepEqual(cat,site);const compare=view(cat),combined=compare.estimates[1];
  assert.equal(compare.cash_cents,who==='short'?3039999:3040000);
  assert.equal(combined.cost_cents,3040000);assert.equal(combined.minutes,210);
  assert.equal(combined.cash_gap_cents,who==='short'?1:0);
  assert.deepEqual(await row(who),before);
  const q=await rpc(who,'preview_life_action',action);
  if(who==='short'){assert.equal(q.isError,true);assert.deepEqual(await row(who),before);continue;}
  const quote=value(q);const siteQuote=ok(await web(who,'preview_life_action',action));
  assert.deepEqual(quote,siteQuote);assert.equal(quote.quoted_cents,3040000);
  assert.deepEqual(await row(who),before); // cancel/abandon preview has no write.
  const forged=await rpc(who,'life_action_decide',{...action,revision,epoch,offer_digest:'0'.repeat(64)});
  assert.ok(forged.isError||forged.structuredContent?.status==='refused'||forged.structuredContent?.error,JSON.stringify(forged));assert.deepEqual(await row(who),before);
  const args={...action,revision,epoch,offer_digest:quote.offer_digest};
  const race=await Promise.all([web(who,'life_action_decide',args),rpc(who,'life_action_decide',args)]);
  const responses=[race[0].result,race[1].structuredContent];
  assert.ok(responses.some(r=>r?.status==='completed'));
  const final=await row(who);assert.equal(final.revision,revision+1);
  const card=value(await rpc(who,'show_life_card')).card;
  const after=(await catalog(who)).kinds.find(k=>k.kind==='everyday').availability;
  assert.equal(after.studio_comparison.cash_cents,0);
  assert.equal(after.contracts.occupied_studio,'ashford');
  assert.ok(Object.hasOwn(after.contracts.titles_by_location_event,'ashford'));
  const receipt=responses.find(r=>r?.card?.life_action_receipt)?.card.life_action_receipt;
  assert.equal(receipt.impacts.spent_cents,3040000);assert.equal(card.year,imported.card.year);
  assert.equal((await rpc(who,'life_action_decide',args)).isError,true);
  assert.deepEqual(await row(who),final);
  const saved=await transfer('export',who,epoch,{revision:final.revision});
  const {epoch:ignored,...portable}=saved;
  await transfer('import','restored','initial',portable);
  const restored=(await catalog('restored')).kinds.find(k=>k.kind==='everyday').availability;
  assert.equal(restored.contracts.occupied_studio,'ashford');
  assert.equal(restored.studio_comparison.cash_cents,0);
  assert.equal((await row('restored')).checkpoint_sha256,final.checkpoint_sha256);
 }
 console.log('PASS actual D1/Pyodide/WASM studio comparison, one-cent shortfall, exact funding, abandoned preview, forged and stale refusal, cross-surface concurrent one debit/revision, ownership/occupancy and exact restore');
}finally{await mf.dispose();}
