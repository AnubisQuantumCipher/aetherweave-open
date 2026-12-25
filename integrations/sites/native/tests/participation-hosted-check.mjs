import {Miniflare} from 'miniflare';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const dir='build/worker',priv=!!process.env.AETHERWEAVE_TEST_PRIVATE_INDEX;
const modules=['index.js','dashboard.mjs','web.mjs','pilot-limits.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>/\.(wasm|bin)$/.test(p)).map(p=>'assets/'+p)].map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(p==='index.js'&&priv?process.env.AETHERWEAVE_TEST_PRIVATE_INDEX:dir+'/'+p)}));
const mf=new Miniflare({modules,compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
const f=JSON.parse(fs.readFileSync(process.argv[2],'utf8')), epoch='1234567890abcdef1234567890abcdef',sha=x=>createHash('sha256').update(x).digest('hex');
const db=await mf.getD1Database('DB'), row=async who=>db.prepare('SELECT * FROM players WHERE owner=?').bind(who).first();
const mut=args=>priv?args:{...args,epoch},val=r=>{assert.equal(r.isError,false,JSON.stringify(r));return r.structuredContent},refuse=r=>r.isError===true||!!r.structuredContent?.error||r.structuredContent?.status==='refused';
let seq=0;
async function rpc(who,name,args={}){const r=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers:{'Content-Type':'application/json','oai-authenticated-user-id':who},body:JSON.stringify({jsonrpc:'2.0',id:++seq,method:'tools/call',params:{name,arguments:args}})});assert.equal(r.status,200);return(await r.json()).result;}
async function web(who,name,args={}){const r=await mf.dispatchFetch('http://localhost/play',{method:'POST',headers:{'Content-Type':'application/json',Origin:'http://localhost','oai-authenticated-user-id':who},body:JSON.stringify({name,args})});const j=await r.json();assert.equal(j.ok,true,JSON.stringify(j));return j.result;}
async function seed(who,c){await db.prepare('INSERT INTO players(owner,revision,card_json,checkpoint,checkpoint_sha256,last_job) VALUES(?,?,?,?,?,?)').bind(who,c.card.revision,JSON.stringify(c.card),c.checkpoint,c.sha,sha(who)).run();if(!priv)await db.prepare('INSERT INTO owner_incarnations(owner,epoch) VALUES(?,?)').bind(who,epoch).run();}
const target=f.target, plan='bond:'+target, world=r=>JSON.parse(JSON.parse(r.checkpoint).active).world;
try{
 const migrations=process.env.AETHERWEAVE_TEST_PRIVATE_MIGRATIONS??'source';
 for(const n of fs.readdirSync(migrations).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migrations+'/'+n,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 await seed('legacy',f.legacy);const legacy=await row('legacy');assert.equal(val(await rpc('legacy','show_life_card')).card.revision,16);val(await rpc('legacy','year_plan'));assert.deepEqual(await row('legacy'),legacy);
 await seed('positive',f.positive);const pos=await row('positive');val(await rpc('positive','year_plan'));assert.deepEqual(await row('positive'),pos);
 await seed('owner',f.refused);const base=await row('owner');
 const view=val(await rpc('owner','year_plan'));assert(!view.choices.some(c=>c.id===plan));assert(view.choices.some(c=>c.id==='family_time'));if(!priv)assert.deepEqual(await web('owner','year_plan'),view);assert.deepEqual(await row('owner'),base);
 const job=sha('old-annual-bond');const old={revision:15,plan_id:plan};await db.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES (?,?,?,?,?,'pending')").bind('owner',job,15,'play_planned_year',JSON.stringify(old)).run();
 assert.deepEqual(val(await rpc('owner','year_plan')).choices,[]);
 assert.equal(val(await rpc('owner','retry_pending',mut({job_id:job}))).status,'refused');assert.deepEqual(await row('owner'),base);assert.equal(val(await rpc('owner','show_life_card')).pending,null);
 assert(refuse(await rpc('owner','play_planned_year',mut(old))));assert.deepEqual(await row('owner'),base);
 console.log('PASS actual old annual refusal/pending released, positive and historically disputed checkpoints intact');
 const args=mut({revision:15,plan_id:'family_time'});
 const result=priv?val(await rpc('owner','play_planned_year',args)):await web('owner','play_planned_year',args);
 assert.equal(result.card.revision,16);assert.equal(result.card.year,2014);
 const i=result.card.year_summary.participation;assert.equal(i.rule,'annual_contact_v1');assert.equal(i.event_index,result.card.plan_receipt.path_evidence.event_index);
 assert.deepEqual(i.contacts.find(c=>c.target_id===target),{target_id:target,name:'Saki Rivera',status:'prior_refusal',response_index:f.refusal_index});
 const settled=await row('owner'),w=world(settled),event=w.event_log[i.event_index];
 assert(!event.involved.includes(target));assert.deepEqual(event.involved,i.contacts.filter(c=>c.status==='participates').map(c=>c.target_id));assert(!w.characters[target].memories.some(m=>m.tags.includes('annual_contact')&&m.tags.includes('event_index:'+i.event_index)));
 assert(refuse(await rpc('owner','play_planned_year',args)));assert.deepEqual(await row('owner'),settled);
 assert.equal(val(await rpc('other','show_life_card')).card.stage,'start');assert.deepEqual(await row('owner'),settled);
 if(!priv){async function backup(who,x,body,ep){const r=await mf.dispatchFetch('http://localhost/save/'+x,{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':who,'x-aetherweave-epoch':ep},body:JSON.stringify(body)});const j=await r.json();assert.equal(j.ok,true,JSON.stringify(j));return j.result;}
 const save=await backup('owner','export',{revision:16},epoch);await backup('restore','import',save,'initial');assert.equal((await row('restore')).checkpoint_sha256,settled.checkpoint_sha256);}
 console.log('PASS family priority remains, explicit refusal evidence, no false memory, stale and owner isolation, persistence',priv?'private':'shared');
}finally{await mf.dispose();}
