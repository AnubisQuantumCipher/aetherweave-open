import {Miniflare} from 'miniflare';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
const sha=x=>createHash('sha256').update(x).digest('hex');
const [scratch,mode]=process.argv.slice(2); assert(scratch&&['writable','strict'].includes(mode)); const priv=!!process.env.AETHERWEAVE_TEST_PRIVATE_INDEX,variant=priv?'private':'shared',stage='candidate',strict=mode==='strict';
const dir='build/worker';
const migration=process.env.AETHERWEAVE_TEST_PRIVATE_MIGRATIONS??'source',owner='synthetic-guidance-owner',foreign='synthetic-foreign',sentinel='unsupported_sentinel',epoch='1234567890abcdef1234567890abcdef';
const filenames=['index.js','dashboard.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...(!priv?['web.mjs','pilot-limits.mjs']:[]),...fs.readdirSync(dir+'/assets').filter(p=>/\.(wasm|bin)$/.test(p)).map(p=>'assets/'+p)];
const mf=new Miniflare({modules:filenames.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(p==='index.js'&&priv?process.env.AETHERWEAVE_TEST_PRIVATE_INDEX:dir+'/'+p)})),compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB'],bindings:strict?{AETHERWEAVE_MCP_READ_ONLY:'1'}:{}});
const db=await mf.getD1Database('DB'),row=o=>db.prepare('SELECT * FROM players WHERE owner=?').bind(o).first(),all=async()=>({players:(await db.prepare('SELECT * FROM players ORDER BY owner').all()).results,jobs:(await db.prepare('SELECT * FROM jobs ORDER BY owner,base_revision').all()).results});
let seq=0; const traces=[];
const build=await (await mf.dispatchFetch('http://localhost/build-info')).json();
const {build_id,...identity}=build;
assert.equal(sha(JSON.stringify(identity)),build_id);
for(const [name,digest] of Object.entries(identity.runtime_files))assert.equal(sha(fs.readFileSync(dir+'/'+name)),digest);

async function request(name,args={},who=owner,surface='chat'){
 const body=surface==='site'?{name,args}:name==='tools/list'?{jsonrpc:'2.0',id:++seq,method:name}:{jsonrpc:'2.0',id:++seq,method:'tools/call',params:{name,arguments:args}};
 const r=await mf.dispatchFetch('http://localhost/'+(surface==='site'?'play':'mcp'),{method:'POST',headers:{'Content-Type':'application/json','Origin':'http://localhost','oai-authenticated-user-id':who},body:JSON.stringify(body)});
 const j=await r.json();return surface==='site'?j:j.result;
}
const ok=r=>{assert.equal(r.isError,false,JSON.stringify(r));return r.structuredContent};
const d=(r,s)=>{assert.equal(s==='site'?r.ok===false:r.isError===true,true,JSON.stringify(r));return s==='site'?r.error:r.content[0].text};
const mut=(args,ep)=>priv?args:{...args,epoch:ep};
async function deny(name,args,s,expected,who=owner){
 const before=await all(),r=await request(name,args,who,s),msg=d(r,s);
 assert(!msg.includes(sentinel)&&!msg.includes(owner)&&!msg.includes(foreign)&&msg.length<550,msg);
 if(expected)assert.match(msg,expected);assert.deepEqual(await all(),before);
 traces.push({name,s,expected:expected?.source,error:msg,detail:r.structuredContent??null});return msg;
}
async function seed(who,p,ep){
 await db.prepare('INSERT INTO players(owner,revision,card_json,checkpoint,checkpoint_sha256,last_job) VALUES(?,?,?,?,?,?)').bind(who,p.revision,p.card_json,p.checkpoint,p.checkpoint_sha256,p.last_job).run();
 if(!priv)await db.prepare('INSERT INTO owner_incarnations(owner,epoch) VALUES(?,?)').bind(who,ep).run();
}
async function readGuidance(phase,who=owner){
 const before=await all(),catalog=(await request('tools/list',{},who)).tools.map(t=>t.name);
 assert(!catalog.includes('play_planned_year'));
 for(const n of ['show_life_card','open_dashboard','recap_life','voice_plan','year_plan','life_action_catalog']){
  const x=ok(await request(n,{},who)),guide=x.card?.next_year??x.next_year;
  assert.equal(x.mcp_write_policy,priv?'private_read_only':'browser_review_only');
  {
   assert(x.review_instruction);assert.equal(!!guide?.commit_tool,false);
   if(x.existing_routes)assert(x.existing_routes.every(r=>!r.commit));
   if(x.commit_instruction)assert.equal(x.commit_instruction,x.review_instruction);
   if(phase==='pending'){assert.match(x.review_instruction,/pending|read-only/i);if(x.guide?.note)assert.equal(x.guide.note,x.review_instruction);}
   else if(priv)assert.match(x.review_instruction,/no browser decision route/i);
   else assert.match(x.review_instruction,/same signed-in Site/i);
   for(const key of ['shortlist_tool','all_plans_tool'])if(guide?.[key])assert(catalog.includes(guide[key]));
  }
  traces.push({phase,n,stage:x.card?.stage??x.stage,revision:x.card?.revision??x.revision,guide,policy:x.mcp_write_policy,review:x.review_instruction,commit:x.commit_instruction,nested:x.guide?.note,choices:x.choices??x.card?.choices,routes:x.existing_routes});
  assert.deepEqual(await all(),before);
 }
}
try{
 for(const n of fs.readdirSync(migration).filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync(migration+'/'+n,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
 if(!strict){
  const first=ok(await request('start_life',mut({seed:1},'initial')));assert.equal(first.revision,1);
  const ep=first.epoch??epoch;
  const x=ok(await request('new_life',mut({revision:1,seed:3},ep)));assert.equal(x.revision,2);
  const archived=await row(owner);
  const re=ok(await request('resume_life',mut({revision:2,slot:x.card.paused[0].slot},ep)));assert.equal(re.revision,3);
  const saved=await row(owner);assert.equal(sha(saved.checkpoint),saved.checkpoint_sha256);
  fs.writeFileSync(scratch+'/'+variant+'-seed.json',JSON.stringify({saved,archived,epoch:ep}));
  const plans=ok(await request('year_plan'));assert.ok(plans.choices.some(c=>c.id==='health_focus'));assert(!plans.choices.some(c=>c.id==='drift'));
  for(const s of priv?['chat']:['site','chat']){
   await deny(sentinel,{},s,/life_action_catalog.*year_plan/);
   for(const plan_id of [sentinel,'drift']) await deny('play_planned_year',mut({revision:3,plan_id},ep),s,/year_plan/);
   await deny('play_one_year',mut({revision:3,choice_id:sentinel},ep),s,/year_plan/);
   await deny('preview_life_action',{kind:sentinel,parameters:{}},s,/life_action_catalog/);
   await deny('play_planned_year',mut({revision:2,plan_id:sentinel},ep),s,/REVISION_CONFLICT|revision/i);
  }
  const foreignJob='c'.repeat(64); await deny('poll_turn',{job_id:foreignJob},'chat',/Job not found/,foreign);
  const done=ok(await request('play_planned_year',mut({revision:3,plan_id:'health_focus'},ep)));assert.equal(done.revision,4);
  const after=await row(owner);assert.equal(sha(after.checkpoint),done.checkpoint_sha256);assert.equal(done.card.year,JSON.parse(saved.card_json).year+1);
  await deny('play_planned_year',mut({revision:3,plan_id:'health_focus'},ep),'chat',/REVISION_CONFLICT|revision/i);
  traces.push({writable:'completed',revision:done.revision,hash:after.checkpoint_sha256,receipt:done.card.year_summary});
  console.log('PASS writable denials, recovery explicit year once, exact state/job comparisons '+variant+' '+stage);
 }else{
  await readGuidance('empty',foreign);
  const seeddata=JSON.parse(fs.readFileSync(scratch+'/'+variant+'-seed.json'));await seed(owner,seeddata.saved,seeddata.epoch);
  await readGuidance('current');
  const before=await all(),contacts=ok(await request('relationship_contacts')),target=contacts.contacts[0].id,contact=ok(await request('inspect_contact',{target_id:target}));
  assert.equal(contact.commit_instruction,contact.review_instruction);assert.deepEqual(await all(),before);
  await deny(sentinel,{},'chat',priv?/read-only mode/:/Browser review required/);
  await deny('play_planned_year',mut({revision:3,plan_id:'drift'},seeddata.epoch),'chat',priv?/read-only mode/:/Browser review required/);
  await deny('poll_turn',{job_id:'c'.repeat(64)},'chat',/Job not found/,foreign);
  await seed(owner+'-archive',seeddata.archived,epoch);await readGuidance('paused',owner+'-archive');
  await db.prepare("INSERT INTO jobs(owner,job_id,base_revision,action,args_json,status) VALUES (?,?,?,?,?,'pending')").bind(owner,'d'.repeat(64),3,'play_planned_year','{}').run();
  await readGuidance('pending');
  {
   const legacy=JSON.parse(fs.readFileSync(scratch+'/inheritance-fixture.json')).legacy_float;
   const cap=JSON.parse(fs.readFileSync(scratch+'/capacity.json'));
   for(const [phase,fixture] of [['legacy',legacy],['capacity',cap]]){
    const who=owner+'-'+phase,p={revision:fixture.card.revision,card_json:JSON.stringify(fixture.card),checkpoint:fixture.checkpoint,checkpoint_sha256:fixture.sha,last_job:sha(who)};
    await seed(who,p,epoch);const exact=await all();
    const card=ok(await request('show_life_card',{},who));assert.equal(card.card.revision,p.revision);
    if(phase==='capacity')assert.equal(card.card.next_year.mode,'blocked');
    await readGuidance(phase,who);assert.deepEqual(await all(),exact);
   }
  }
  console.log('PASS strict empty/current/paused/pending/legacy/capacity, no writes, opaque foreign denial '+variant+' '+stage);
 }
 fs.writeFileSync(scratch+'/'+variant+'-'+mode+'.json',JSON.stringify(traces));
}finally{await mf.dispose()}
