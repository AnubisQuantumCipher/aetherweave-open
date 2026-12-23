import {epochFor,epochArgs,omitEpoch} from './test-epoch-helper.mjs';
import {Miniflare} from 'miniflare';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
const dir='build/worker';
const files=['index.js','dashboard.mjs','web.mjs','pilot-limits.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>p.endsWith('.wasm')||p.endsWith('.bin')).map(p=>'assets/'+p)];
const mf=new Miniflare({modules:files.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(dir+'/'+p)})),compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
let rpcId=0;const owner='synthetic-ambient-A',other='synthetic-ambient-B';
async function call(name,args={},who=owner){args=await epochArgs(mf,who,name,args);const r=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers:{'Content-Type':'application/json',...(who?{'oai-authenticated-user-id':who}:{})},body:JSON.stringify({jsonrpc:'2.0',id:++rpcId,method:'tools/call',params:{name,arguments:args}})});return {http:r.status,json:await r.json()}}
function ok(r){assert.equal(r.http,200);assert.equal(r.json.result.isError,false,JSON.stringify(r.json));return omitEpoch(r.json.result.structuredContent)}
function denied(r){assert.ok(r.http>=400||r.json.result?.isError===true)}
const sha=x=>crypto.createHash('sha256').update(x,'utf8').digest('hex');
try{
 const db=await mf.getD1Database('DB');for(const f of ['0000_players.sql','0001_pilot_limits.sql','0002_owner_incarnations.sql'])for(const q of fs.readFileSync('source/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 const snapshot=async()=>{const r=await db.prepare('SELECT checkpoint,revision FROM players WHERE owner=?').bind(owner).first();return {...r,active:JSON.parse(JSON.parse(r.checkpoint).active)}};
 assert.equal(ok(await call('start_life',{seed:42})).revision,1);
 assert.equal(ok(await call('ambient_status')).enabled,false);
 const initial=await snapshot();assert.equal(ok(await call('collect_ambient',{revision:1})).status,'no_change');
 assert.equal((await snapshot()).checkpoint,initial.checkpoint);
 denied(await call('configure_ambient',{revision:1,mode:'enable',authoritative_now:0}));
 denied(await call('ambient_transition',{revision:1,mode:'enable',authoritative_now:0}));
 const enable=ok(await call('configure_ambient',{revision:1,mode:'enable'}));assert.equal(enable.status,'completed');assert.equal(enable.revision,2);
 const current=await snapshot();assert.deepEqual(current.active.world,initial.active.world);
 assert.equal(ok(await call('collect_ambient',{revision:2})).status,'no_change');
 assert.equal(ok(await call('ambient_status',{},other)).cursor,0);denied(await call('collect_ambient',{revision:2},other));
 console.log('PASS opt-in, unchanged world, no-op, isolation, forged clock refusal');
 // Disposable D1 fixture advances only the clock anchor; no production route to do so.
 const envelope=JSON.parse(current.checkpoint);current.active.ambient.clock-=8*3600;envelope.active=JSON.stringify(current.active);const checkpoint=JSON.stringify(envelope);
 await db.prepare('UPDATE players SET checkpoint=?,checkpoint_sha256=? WHERE owner=?').bind(checkpoint,sha(checkpoint),owner).run();
 const collected=ok(await call('collect_ambient',{revision:2}));assert.equal(collected.status,'completed');assert.equal(collected.revision,3);
 const after=await snapshot();assert.deepEqual(after.active.world,initial.active.world);assert.equal(after.active.ambient.records.length,2);
 const recap=ok(await call('ambient_status',{after:0}));assert.equal(recap.moments.length,2);assert.equal(recap.cursor,2);
 assert.equal(ok(await call('ambient_status',{after:2})).moments.length,0);denied(await call('collect_ambient',{revision:2}));
 assert.equal(ok(await call('collect_ambient',{revision:3})).status,'no_change');
 const web=await mf.dispatchFetch('http://localhost/play',{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':owner},body:JSON.stringify({name:'ambient_status',args:{after:0}})});
 assert.equal(web.status,200);assert.deepEqual(omitEpoch((await web.json()).result),recap);
 console.log('PASS Wasm catch-up, no duplicate, cursor, browser transport, unchanged world');
 const save=async(operation,body,who)=>{const r=await mf.dispatchFetch('http://localhost/save/'+operation,{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':who,'X-AetherWeave-Epoch':await epochFor(mf,who)},body:JSON.stringify(body)});assert.equal(r.status,200);const v=await r.json();assert.equal(v.ok,true);return omitEpoch(v.result)};
 const exported=await save('export',{revision:3},owner);
 assert.equal(sha(exported.checkpoint),exported.checkpoint_sha256);
 const restored=await save('import',exported,'synthetic-ambient-restore');
 assert.equal(restored.status,'restored');
 assert.deepEqual(ok(await call('ambient_status',{},'synthetic-ambient-restore')),recap);
 assert.deepEqual(await save('export',{revision:3},'synthetic-ambient-restore'),exported);
 console.log('PASS exact portable restore of enabled life and recorded ambient journal');

 const pause=ok(await call('configure_ambient',{revision:3,mode:'pause'}));assert.equal(pause.revision,4);assert.equal(ok(await call('ambient_status')).enabled,false);
 assert.equal(ok(await call('collect_ambient',{revision:4})).status,'no_change');assert.deepEqual((await snapshot()).active.world,initial.active.world);
 console.log('PASS pause');
}finally{await mf.dispose()}
