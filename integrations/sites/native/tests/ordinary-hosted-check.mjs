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
const target=f.args.target_id, world=r=>JSON.parse(JSON.parse(r.checkpoint).active).world;
try{
 const migrations=process.env.AETHERWEAVE_TEST_PRIVATE_MIGRATIONS??'source';
 for(const n of fs.readdirSync(migrations).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migrations+'/'+n,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 await seed('legacy',f.kept);const legacy=await row('legacy');assert.equal(val(await rpc('legacy','show_life_card')).card.revision,4);val(await rpc('legacy','relationship_scene',{target_id:target}));assert.deepEqual(await row('legacy'),legacy);
 await seed('owner',f.pending);await seed('close',f.pending);const base=await row('owner');
 const job=sha('old-promise');await db.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES (?,?,?,?,?,'pending')").bind('owner',job,3,'relationship_interact',JSON.stringify(f.args)).run();
 const pending=val(await rpc('owner','relationship_scene',{target_id:target}));assert.deepEqual(pending.choices,[]);
 assert.equal(val(await rpc('owner','retry_pending',mut({job_id:job}))).status,'refused');assert.deepEqual(await row('owner'),base);assert.equal(val(await rpc('owner','show_life_card')).pending,null);
 const scene=val(await rpc('owner','relationship_scene',{target_id:target}));assert(!scene.choices.some(c=>c.id==='keep_promise'));const close=scene.choices.find(c=>c.id==='close_promise');assert(close);assert(refuse(await rpc('owner','relationship_interact',mut(f.args))));assert.deepEqual(await row('owner'),base);
 const closeBase=await row('close');const closed=val(await rpc('close','relationship_interact',mut({...f.args,action:'close_promise',evidence:close.evidence})));assert.equal(closed.card.revision,4);assert.equal(closed.card.relationship_receipt.impacts.trust_delta??0,0);assert.equal(closed.card.relationship_receipt.impacts.affection_delta??0,0);assert.deepEqual(world(await row('close')).graph,world(closeBase).graph);
 console.log('PASS legacy kept checkpoint unchanged, old pending clears without mutation, no unsupported reward, neutral closure');
 const args={target_id:target,activities:['walk'],mode:'social',budget_cents:0};const q=val(await rpc('owner','preview_living_moment',args));assert.equal(q.response,'accept');assert.deepEqual(await row('owner'),base);
 const commit=mut({...args,revision:3,offer_digest:q.offer_digest});const after=priv?val(await rpc('owner','living_moment_decide',commit)):await web('owner','living_moment_decide',commit);assert.equal(after.card.revision,4);const receipt=after.card.moment_receipt;assert.equal(receipt.response,'accept');assert.equal(receipt.phase,'completed');assert.equal(receipt.impacts.minutes,45);assert.equal(receipt.impacts.spent_cents,0);
 const beforeKeep=await row('owner');const offer=val(await rpc('owner','relationship_scene',{target_id:target}));const k=offer.choices.find(c=>c.id==='keep_promise');assert(k);assert.deepEqual(await row('owner'),beforeKeep);
 const confirm=mut({target_id:target,action:'keep_promise',evidence:k.evidence,revision:4});const result=val(await rpc('owner','relationship_interact',confirm));assert.equal(result.card.revision,5);assert.equal(result.card.relationship_receipt.impacts.social_completion_index,receipt.event_index);assert.equal(result.card.relationship_receipt.impacts.trust_delta,8);
 const settled=await row('owner');assert(refuse(await rpc('owner','relationship_interact',confirm)));assert.deepEqual(await row('owner'),settled);
 const unlinked=world(beforeKeep),linked=world(settled);assert.deepEqual(unlinked.characters[unlinked.protagonist_id].finances,linked.characters[linked.protagonist_id].finances);
 assert.equal(val(await rpc('other','show_life_card')).card.stage,'start');assert.deepEqual(await row('owner'),settled);
 console.log('PASS actual accepted meeting, evidence-linked reward, no duplicate charge, stale refusal, cross-owner isolation',priv?'private':'shared');
}finally{await mf.dispose();}
