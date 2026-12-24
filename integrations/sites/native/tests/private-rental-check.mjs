// Run only against an explicitly supplied disposable candidate wrapper and migrations.
import {Miniflare} from 'miniflare';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const file=process.env.AETHERWEAVE_TEST_PRIVATE_INDEX;
const migrations=process.env.AETHERWEAVE_TEST_PRIVATE_MIGRATIONS;
assert.ok(file&&migrations,'Private candidate source and migrations required');
const dir='build/worker';
const names=['index.js','dashboard.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>p.endsWith('.wasm')||p.endsWith('.bin')).map(p=>'assets/'+p)];
const modules=names.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(p==='index.js'?file:dir+'/'+p)}));
const mf=new Miniflare({modules,compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const owner='synthetic-private-review';
async function request(name,args={},identity=owner){
 const r=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers:{'Content-Type':'application/json',...(identity?{'oai-authenticated-user-id':identity}:{})},body:JSON.stringify({jsonrpc:'2.0',id:1,method:'tools/call',params:{name,arguments:args}})});
 return {http:r.status,body:await r.json()};
}
function ok(x){assert.equal(x.http,200);assert.equal(x.body.result.isError,false,JSON.stringify(x.body));return x.body.result.structuredContent;}
try{
 const db=await mf.getD1Database('DB');
 for(const f of fs.readdirSync(migrations).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migrations+'/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 const before=await mf.dispatchFetch('http://localhost/build-info');
 assert.equal(before.status,200);const {build_id,...build}=await before.json();
 assert.equal(build_id,sha(JSON.stringify(build)));
 for(const [name,digest] of Object.entries(build.runtime_files))assert.equal(sha(fs.readFileSync(dir+'/'+name)),digest);
 assert.equal((await db.prepare('SELECT COUNT(*) n FROM players').first()).n,0);
 assert.equal((await request('show_life_card',{},null)).http,401);
 let card=ok(await request('start_life',{seed:376})).card;
 assert.equal(card.revision,1);
 const plan=ok(await request('year_plan'));
 assert.ok(plan.choices.some(c=>c.id==='health_focus'));
 card=ok(await request('play_planned_year',{revision:1,plan_id:'health_focus'})).card;
 assert.equal(card.revision,2);assert.equal(card.year,2001);
 assert.ok(card.year_summary.events.some(e=>e.title==='Zara Rivera married'));
 const checkpoint=await db.prepare('SELECT * FROM players WHERE owner=?').bind(owner).first();
 const stale=await request('play_planned_year',{revision:1,plan_id:'health_focus'});
 assert.equal(stale.body.result.isError,true);
 assert.deepEqual(stale.body.result.structuredContent,{code:'REVISION_CONFLICT',offered_revision:1,current_revision:2});
 assert.deepEqual(await db.prepare('SELECT * FROM players WHERE owner=?').bind(owner).first(),checkpoint);
 assert.equal(ok(await request('show_life_card',{},'other-synthetic-private')).card.stage,'start');
 const unsigned=await mf.dispatchFetch('http://localhost/runner',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({payload:JSON.stringify({method:'latest_checkpoint'}),signature:'AA=='})});
 assert.equal(unsigned.status,403);
 assert.deepEqual(await db.prepare('SELECT * FROM players WHERE owner=?').bind(owner).first(),checkpoint);
 const renter='synthetic-private-renter';
 const readState=()=>db.prepare('SELECT * FROM players WHERE owner=?').bind(renter).first();
 let life=ok(await request('start_life',{seed:1},renter)).card;
 for(let j=0;j<18;j++) life=ok(await request('play_one_year',{revision:life.revision,choice_id:'drift'},renter)).card;
 const catalog=ok(await request('life_action_catalog',{},renter));
 const room=catalog.kinds[0].availability.contracts.room_v1;
 assert.ok(room.cash_cents>=120000);
 const args={kind:'everyday',parameters:{budget_cents:120000,actions:[{kind:'rent_room_v1',subject:room.location_id,minutes:30,amount_cents:0}]}};
 const baseline=await readState();
 const offer=ok(await request('preview_life_action',args,renter));
 assert.equal(offer.quoted_cents,120000);assert.deepEqual(await readState(),baseline);
 const commit={...args,revision:life.revision,offer_digest:offer.offer_digest};
 const result=ok(await request('life_action_decide',commit,renter));
 assert.equal(result.card.revision,life.revision+1);assert.deepEqual(result.card.life_action_receipt.room_v1,offer.room_v1);
 const current=ok(await request('life_action_catalog',{},renter)).kinds[0].availability.contracts.room_v1;
 assert.equal(current.occupied,true);assert.equal(current.cash_cents,room.cash_cents-120000);
 const after=await readState();assert.equal((await request('life_action_decide',commit,renter)).body.result.isError,true);assert.deepEqual(await readState(),after);
 const settled=ok(await request('play_one_year',{revision:result.card.revision,choice_id:'drift'},renter));
 const b=settled.card.year_summary.finances.budget;
 assert.equal(b.rent_step_index,offer.room_v1.step_index);assert.equal(b.essential_cents+120000,b.full_essential_cents);
 assert.deepEqual(await db.prepare('SELECT * FROM players WHERE owner=?').bind(owner).first(),checkpoint);
 console.log('PRIVATE RENTAL PASS: read-only preview, exact payment and occupancy, stale replay refusal, annual offset, separate owner unchanged');
 console.log('PRIVATE REMEDIATION PASS: exact build identity, annual event receipt, structured stale rejection, unchanged state, owner isolation and unsigned runner refusal');
}finally{await mf.dispose();}
