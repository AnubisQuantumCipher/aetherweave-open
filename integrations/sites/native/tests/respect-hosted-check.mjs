import {Miniflare} from 'miniflare';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const dir='build/worker', priv=!!process.env.AETHERWEAVE_TEST_PRIVATE_INDEX;
const modules=['index.js','dashboard.mjs','web.mjs','pilot-limits.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>/\.(wasm|bin)$/.test(p)).map(p=>'assets/'+p)].map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(p==='index.js'&&priv?process.env.AETHERWEAVE_TEST_PRIVATE_INDEX:dir+'/'+p)}));
const mf=new Miniflare({modules,compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
const f=JSON.parse(fs.readFileSync(process.argv[2],'utf8')), owner='synthetic-respect-coffee',other='other-synthetic-respect',epoch='1234567890abcdef1234567890abcdef',sha=x=>createHash('sha256').update(x).digest('hex');
const db=await mf.getD1Database('DB');
const row=async who=>db.prepare('SELECT * FROM players WHERE owner=?').bind(who).first();
let seq=0;
async function rpc(name,args={},who=owner){const response=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers:{'Content-Type':'application/json','oai-authenticated-user-id':who},body:JSON.stringify({jsonrpc:'2.0',id:++seq,method:'tools/call',params:{name,arguments:args}})});assert.equal(response.status,200);return (await response.json()).result;}
async function web(name,args={}){const response=await mf.dispatchFetch('http://localhost/play',{method:'POST',headers:{'Content-Type':'application/json',Origin:'http://localhost','oai-authenticated-user-id':owner},body:JSON.stringify({name,args})});return await response.json();}
const val=r=>{assert.equal(r.isError,false,JSON.stringify(r));return r.structuredContent};
const ok=r=>{assert.equal(r.ok,true,JSON.stringify(r));return r.result};
const mut=args=>priv?args:{...args,epoch};
const refuse=r=>r.isError===true||!!r.structuredContent?.error||r.structuredContent?.status==='refused';
const world=r=>JSON.parse(JSON.parse(r.checkpoint).active).world;
const cash=(w,id)=>w.characters[id].finances.money_cents.liquid_savings;
try{
 const migrations=process.env.AETHERWEAVE_TEST_PRIVATE_MIGRATIONS??'source';
 for(const n of fs.readdirSync(migrations).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migrations+'/'+n,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 const rev=f.card.revision, action=f.action,target=action.target_id;
 await db.prepare('INSERT INTO players(owner,revision,card_json,checkpoint,checkpoint_sha256,last_job) VALUES(?,?,?,?,?,?)').bind(owner,rev,JSON.stringify(f.card),f.checkpoint,f.sha,sha('seeded-fixture')).run();
 if(!priv)await db.prepare('INSERT INTO owner_incarnations(owner,epoch) VALUES(?,?)').bind(owner,epoch).run();
 const legacy=JSON.parse(fs.readFileSync(process.argv[3],'utf8')),legacyOwner='synthetic-legacy-gift';
 await db.prepare('INSERT INTO players(owner,revision,card_json,checkpoint,checkpoint_sha256,last_job) VALUES(?,?,?,?,?,?)').bind(legacyOwner,legacy.card.revision,JSON.stringify(legacy.card),legacy.checkpoint,legacy.sha,sha('legacy-fixture')).run();
 if(!priv)await db.prepare('INSERT INTO owner_incarnations(owner,epoch) VALUES(?,?)').bind(legacyOwner,epoch).run();
 const legacyBefore=await row(legacyOwner);
 const legacyScene=val(await rpc('inspect_contact',{target_id:legacy.action.target_id},legacyOwner));
 assert(legacyScene.outing_boundary);assert.deepEqual(legacyScene.outing_options.modes,[]);
 assert.equal(val(await rpc('show_life_card',{},legacyOwner)).card.revision,legacy.card.revision);
 const legacyStatus=val(await rpc('living_moment_status',{},legacyOwner));
 assert(legacyStatus.recent.some(e=>e.response==='accept'&&Object.hasOwn(e.impacts,'spent_cents')));
 assert.deepEqual(await row(legacyOwner),legacyBefore);
 console.log('PASS legacy refusal + gift bonus + accepted outing preserved byte-for-byte, new boundary visible');
 const base=await row(owner);
 // Simulate an interrupted exact v031 pending coffee offer, not an actual owner action.
 const oldJob=sha('old-pending-coffee');const old={...action,revision:rev,offer_digest:f.old_offer.offer_digest};
 await db.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES (?,?,?,?,?,'pending')").bind(owner,oldJob,rev,'living_moment_decide',JSON.stringify(old)).run();
 const retry=await rpc('retry_pending',mut({job_id:oldJob}));assert.equal(val(retry).status,'refused',JSON.stringify(retry));assert.deepEqual(await row(owner),base);assert.equal(val(await rpc('show_life_card')).pending,null);
 console.log('PASS old pending offer rejected without state mutation or stranded reservation');
 const quote=val(await rpc('preview_living_moment',action));assert.equal(quote.quoted_cents,1200);assert.equal(quote.response,'decline');assert.equal(quote.reason,'relationship_boundary');assert.match(quote.feedback,/current relationship record/);assert.notEqual(quote.offer_digest,f.old_offer.offer_digest);
 if(!priv)assert.deepEqual(ok(await web('preview_living_moment',action)),quote);
 assert.deepEqual(await row(owner),base); // cancel/abandon means no write
 assert(refuse(await rpc('living_moment_decide',mut({...action,revision:rev,offer_digest:'0'.repeat(64)}))));assert.deepEqual(await row(owner),base);
 const args=mut({...action,revision:rev,offer_digest:quote.offer_digest});
 const race=await Promise.all([rpc('living_moment_decide',args),priv?rpc('living_moment_decide',args):web('living_moment_decide',args)]);
 const outcomes=[race[0].structuredContent,priv?race[1].structuredContent:race[1].result];const done=outcomes.find(x=>x?.status==='completed');assert(done,JSON.stringify(race));assert.equal(done.card.moment_receipt.response,'decline');assert.equal(done.card.revision,rev+1);assert.equal(done.card.year,f.card.year);
 const declined=await row(owner),w=world(declined),prior=world(base);assert.equal(declined.revision,rev+1);assert.equal(cash(w,w.protagonist_id),cash(prior,prior.protagonist_id));assert.equal(w.event_log.length,prior.event_log.length+2);
 const scene=val(await rpc('inspect_contact',{target_id:target}));assert.equal(scene.outing_boundary.event_index,done.card.moment_receipt.event_index);assert.deepEqual(scene.outing_options.modes,[]);assert(!scene.choices.some(c=>c.id==='make_promise'||c.id==='apologize'));assert.deepEqual(await row(owner),declined);
 assert(refuse(await rpc('preview_living_moment',{...action,activities:['walk'],budget_cents:0})));
 // Gift and appreciation are alternative actions under the one-action-per-person-year rule.
 const giver='synthetic-gift-branch';
 await db.prepare('INSERT INTO players(owner,revision,card_json,checkpoint,checkpoint_sha256,last_job) VALUES(?,?,?,?,?,?)').bind(giver,declined.revision,declined.card_json,declined.checkpoint,declined.checkpoint_sha256,declined.last_job).run();
 if(!priv)await db.prepare('INSERT INTO owner_incarnations(owner,epoch) VALUES(?,?)').bind(giver,epoch).run();
 const gift=val(await rpc('relationship_interact',mut({revision:rev+1,target_id:target,action:'gift_support',evidence:null}),giver));
 assert.equal(gift.card.relationship_receipt.impacts.trust_delta,0);assert.equal(gift.card.relationship_receipt.impacts.affection_delta,0);
 const giftRow=await row(giver),wg=world(giftRow);assert.equal(cash(wg,wg.protagonist_id),cash(w,w.protagonist_id)-5000);assert.equal(cash(wg,target),cash(w,target)+5000);assert.deepEqual(wg.graph,w.graph);
 assert(refuse(await rpc('preview_living_moment',action,giver)));assert.deepEqual(await row(giver),giftRow);
 assert(refuse(await rpc('relationship_interact',mut({revision:rev+2,target_id:target,action:'appreciate',evidence:null}),giver)));assert.deepEqual(await row(giver),giftRow);
 assert.deepEqual(await row(owner),declined);
 const appreciate=mut({revision:rev+1,target_id:target,action:'appreciate',evidence:null});
 const appreciation=val(await rpc('relationship_interact',appreciate));assert.equal(appreciation.card.relationship_receipt.impacts.trust_delta,1);assert.equal(appreciation.card.revision,rev+2);
 const after=await row(owner);assert(refuse(await rpc('relationship_interact',appreciate)));assert.deepEqual(await row(owner),after);
 assert.deepEqual(val(await rpc('inspect_contact',{target_id:target})).outing_boundary,scene.outing_boundary);
 assert.equal(val(await rpc('show_life_card',{},other)).card.stage,'start');assert.deepEqual(await row(owner),after);
 console.log('PASS natural age-19 $12 coffee boundary, exact no cost, concurrent one response, gift neutral graph, appreciation +1, stale and cross-owner refusal');
 if(!priv){const transfer=async(path,who,ep,body)=>ok(await(await mf.dispatchFetch('http://localhost/save/'+path,{method:'POST',headers:{'Content-Type':'application/json',Origin:'http://localhost','oai-authenticated-user-id':who,'x-aetherweave-epoch':ep},body:JSON.stringify(body)})).json());const save=await transfer('export',owner,epoch,{revision:rev+2});await transfer('import','restore-synthetic','initial',save);assert.equal((await row('restore-synthetic')).checkpoint_sha256,after.checkpoint_sha256);assert.deepEqual(val(await rpc('inspect_contact',{target_id:target},'restore-synthetic')).outing_boundary,scene.outing_boundary);}
 console.log('PASS exact checkpoint persistence and boundary readback',priv?'private':'shared');
}finally{await mf.dispose();}
