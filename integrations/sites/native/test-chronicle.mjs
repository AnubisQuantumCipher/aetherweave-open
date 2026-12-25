import {Miniflare} from 'miniflare';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {epochArgs} from './test-epoch-helper.mjs';

const dir='build/worker';
const names=['index.js','dashboard.mjs','web.mjs','pilot-limits.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>p.endsWith('.wasm')||p.endsWith('.bin')).map(p=>'assets/'+p)];
const modules=names.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(dir+'/'+p)}));
if(process.env.AETHERWEAVE_TEST_PRIVATE_INDEX) {
 const idx=modules.find(m=>m.path==='index.js');
 idx.contents=fs.readFileSync(process.env.AETHERWEAVE_TEST_PRIVATE_INDEX);
}
const mf=new Miniflare({modules,compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
const owner='synthetic-chronicle-a',other='synthetic-chronicle-b';
let seq=0;
async function rpc(method,params={},who=owner){
 const r=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers:{'Content-Type':'application/json',...(who?{'oai-authenticated-user-id':who}:{})},body:JSON.stringify({jsonrpc:'2.0',id:++seq,method,params})});
 return {http:r.status,body:await r.json()};
}
async function call(name,args={},who=owner){return rpc('tools/call',{name,arguments:process.env.AETHERWEAVE_TEST_PRIVATE_INDEX?args:await epochArgs(mf,who,name,args)},who);}
function ok(r){assert.equal(r.http,200);assert.equal(r.body.result.isError,false,JSON.stringify(r));const v=r.body.result.structuredContent;assert.deepEqual(JSON.parse(r.body.result.content[0].text),v);return v;}
try{
 const db=await mf.getD1Database('DB');
 const migrations=process.env.AETHERWEAVE_TEST_PRIVATE_MIGRATIONS??'source';
 for(const f of fs.readdirSync(migrations).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migrations+'/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 const tools=(await rpc('tools/list')).body.result.tools;
 for(const name of ['show_life_card','family_tree','relationship_contacts','relationship_scene','chronicle_summary'])assert.equal(tools.find(t=>t.name===name)._meta,undefined);
 assert.equal(tools.find(t=>t.name==='render_chronicle')._meta.ui.resourceUri,'ui://aetherweave/chronicle.html');
 assert.equal(ok(await call('render_chronicle',{view:'life'},other)).stage,'start');
 assert.equal((await call('render_chronicle',{view:'life'},null)).http,401);
 const started=ok(await call('start_life',{seed:42}));
 const contacts=ok(await call('relationship_contacts'));
 const target=contacts.contacts.find(c=>c.age>=5).id;
 const promised=ok(await call('relationship_interact',{revision:started.card.revision,target_id:target,action:'make_promise',evidence:null}));
 const before=await db.prepare('SELECT * FROM players WHERE owner=?').bind(owner).first();
 const jobs=await db.prepare('SELECT COUNT(*) AS n FROM jobs WHERE owner=?').bind(owner).first();
 for(const view of ['life','family','threads','finances']){
  const a=ok(await call('chronicle_summary',{view})),b=ok(await call('render_chronicle',{view}));
  assert.deepEqual(a,b);assert.equal(a.revision,promised.revision);assert.equal(a.read_only,true);
  if(view==='family'){const tree=ok(await call('family_tree'));assert.deepEqual(a.family.nodes,tree.nodes);assert.deepEqual(a.family.edges,tree.edges);}
  if(view==='threads')assert.equal(a.open_commitments[0].contact_id,target);
 }
 assert.deepEqual(ok(await call('show_life_card')),ok(await call('open_dashboard')));
 for(const args of [{view:'unknown'},{view:'life',owner:other},{view:false}]){
  assert.equal((await call('chronicle_summary',args)).body.result.isError,true);
 }
 assert.equal(ok(await call('chronicle_summary',{view:'family'},other)).revision,0);
 assert.deepEqual(await db.prepare('SELECT * FROM players WHERE owner=?').bind(owner).first(),before);
 assert.deepEqual(await db.prepare('SELECT COUNT(*) AS n FROM jobs WHERE owner=?').bind(owner).first(),jobs);
 console.log('NATIVE CHRONICLE PASS: four views, exact text/visual equality, owner separation, no new jobs or changed save bytes, unknown args refused');
}finally{await mf.dispose();}
