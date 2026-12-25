/* AetherWeave private, revision-bound transport bridge. No game simulation in JS. */
const RUNNER_PUBLIC_JWK = __PUBLIC_JWK__;
const MAX_REQUEST = 1_500_000;
const MAX_CHECKPOINT = 1_100_000;
const ID = /^[0-9a-f]{64}$/;
const seed = {type:"integer",minimum:0,maximum:999999};
const rev = {type:"integer",minimum:1,maximum:999};
const text = {type:"string",minLength:1,maxLength:200};
const job = {type:"string",pattern:"^[0-9a-f]{64}$"};
const schema = (properties={},required=[])=>({type:"object",properties,required,additionalProperties:false});
const tools = [
 {name:"show_life_card",description:"Read the current committed life and pending turn; never advances the game.",inputSchema:schema(),annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false}},
 {name:"start_life",description:"On explicit player request, queue a new seed if no life exists. Wait for the real engine's committed result; never invent a life.",inputSchema:schema({seed},["seed"]),annotations:{readOnlyHint:false,destructiveHint:false,openWorldHint:false}},
 {name:"play_one_year",description:"On explicit player choice, queue one year against the current revision. A pending result is not a completed turn.",inputSchema:schema({revision:rev,choice_id:text},["revision","choice_id"]),annotations:{readOnlyHint:false,destructiveHint:false,openWorldHint:false}},
 {name:"new_life",description:"On explicit player request queue pausing the current life and creating another.",inputSchema:schema({revision:rev,seed},["revision"]),annotations:{readOnlyHint:false,destructiveHint:false,openWorldHint:false}},
 {name:"resume_life",description:"On explicit player request queue resuming a paused life.",inputSchema:schema({revision:rev,slot:rev},["revision","slot"]),annotations:{readOnlyHint:false,destructiveHint:false,openWorldHint:false}},
 {name:"continue_as_heir",description:"On explicit player request queue continuing as a selected heir.",inputSchema:schema({revision:rev,heir_id:text},["revision","heir_id"]),annotations:{readOnlyHint:false,destructiveHint:false,openWorldHint:false}},
 {name:"choose_legacy",description:"On explicit player request queue inheritance decision.",inputSchema:schema({revision:rev,choice_id:text},["revision","choice_id"]),annotations:{readOnlyHint:false,destructiveHint:false,openWorldHint:false}},
 {name:"answer_family_offer",description:"On explicit player request queue a family offer answer.",inputSchema:schema({revision:rev,choice_id:text},["revision","choice_id"]),annotations:{readOnlyHint:false,destructiveHint:false,openWorldHint:false}},
 {name:"poll_turn",description:"Read the actual status of a queued turn; pending means not yet simulated.",inputSchema:schema({job_id:job},["job_id"]),annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false}},
 {name:"runner_input",description:"Trusted engine runner only: requires a valid runner signature over this job ID. Read exact input for a queued turn.",inputSchema:schema({job_id:job,signature:{type:"string",maxLength:100}},["job_id","signature"]),annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false}},
 {name:"runner_commit",description:"Trusted engine runner only: requires Ed25519 signature over the exact engine result payload. Commits one verified revision.",inputSchema:schema({payload:{type:"string",maxLength:MAX_REQUEST},signature:{type:"string",maxLength:100}},["payload","signature"]),annotations:{readOnlyHint:false,destructiveHint:false,openWorldHint:false}},
];
tools.push({name:"prepare_existing_life_import",description:"On explicit player request to migrate their own existing game, create a one-time ticket only while the player's hosted world is empty. Does not advance the game.",inputSchema:schema(),annotations:{readOnlyHint:false,destructiveHint:false,openWorldHint:false}});
tools.push({name:"recap_life",description:"Read the committed fictional life and available choices, without advancing time.",inputSchema:schema(),annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false}},
 {name:"read_life_history",description:"Read up to six recorded fictional events from the latest committed year history; does not advance the game. No recorded event is not evidence one occurred.",inputSchema:schema({year:{type:"integer",minimum:0,maximum:9999},person:{type:"string",maxLength:80}}),annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false}});
tools.push({name:"cancel_pending_import",description:"Only after explicit confirmation, release the current import ticket for an empty world. Cannot undo a completed import.",inputSchema:schema({ticket:job,confirmed:{type:"boolean",const:true}},["ticket","confirmed"]),annotations:{readOnlyHint:false,destructiveHint:true,openWorldHint:false}});
tools.push({name:"cancel_pending",description:"Only after explicit confirmation, abandon one exact pending job at its current base. Cannot undo completed work or change a save.",inputSchema:schema({job_id:job,base_revision:{type:"integer",minimum:0,maximum:999},confirmed:{type:"boolean",const:true}},["job_id","base_revision","confirmed"]),annotations:{readOnlyHint:false,destructiveHint:true,openWorldHint:false}});
const actionNames = new Set(tools.slice(1,8).map(x=>x.name));
const enc = new TextEncoder();
const json = (x,status=200)=>Response.json(x,{status,headers:{"Cache-Control":"no-store"}});
const hash = async x=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",enc.encode(x)))).map(b=>b.toString(16).padStart(2,"0")).join("");
function requireTrue(ok,reason){if(!ok)throw new Error(reason);}
function obj(x){return !!x&&typeof x==="object"&&!Array.isArray(x);}
function keys(x,allowed,required=allowed){return obj(x)&&Object.keys(x).every(k=>allowed.includes(k))&&required.every(k=>Object.hasOwn(x,k));}
function validText(x,max=200){return typeof x==="string"&&x.length>0&&x.length<=max;}
function int(x,min,max){return typeof x==="number"&&Number.isSafeInteger(x)&&x>=min&&x<=max;}
function boundedB64(x){if(!/^[A-Za-z0-9+/]{86}==$/.test(x))throw new Error("Invalid signature encoding"); return Uint8Array.from(atob(x),c=>c.charCodeAt(0));}
async function verifySig(message,sig){const key=await crypto.subtle.importKey("jwk",RUNNER_PUBLIC_JWK,"Ed25519",false,["verify"]); requireTrue(await crypto.subtle.verify("Ed25519",key,boundedB64(sig),enc.encode(message)),"Runner signature refused");}
async function getState(db,owner){return db.prepare("SELECT revision,card_json,checkpoint,checkpoint_sha256,last_job FROM players WHERE owner=?").bind(owner).first();}
async function pending(db,owner){return db.prepare("SELECT job_id,base_revision,action,args_json,status FROM jobs WHERE owner=? AND status='pending' ORDER BY base_revision LIMIT 1").bind(owner).first();}
async function getJob(db,owner,id){return db.prepare("SELECT job_id,base_revision,action,args_json,status,result_sha256 FROM jobs WHERE owner=? AND job_id=?").bind(owner,id).first();}
const cardOf=s=>s?JSON.parse(s.card_json):{stage:"start",revision:0};
function publicJob(j){return j?{job_id:j.job_id,base_revision:j.base_revision,action:j.action,status:j.status}:null;}
async function readCard(db,owner){const s=await getState(db,owner),j=await pending(db,owner);return {card:cardOf(s),pending:publicJob(j),engine_status:j?"pending_engine_execution":"committed",note:"Time advances only when the trusted Python engine returns a signed result."};}
function validateAction(action,a,card){
 requireTrue(actionNames.has(action),"Unsupported action");
 if(action==="start_life"){requireTrue(keys(a,["seed"])&&int(a.seed,0,999999),"Invalid seed");return;}
 const optional=action==="new_life"?["revision","seed"]:action==="resume_life"?["revision","slot"]:action==="continue_as_heir"?["revision","heir_id"]:["revision","choice_id"];
 requireTrue(keys(a,optional,action==="new_life"?["revision"]:optional)&&int(a.revision,1,999)&&a.revision===card.revision,"Stale or invalid revision; read the life card");
 if(action==="new_life"){requireTrue(a.seed===undefined||int(a.seed,0,999999),"Invalid seed");}
 else if(action==="resume_life"){requireTrue(int(a.slot,1,999)&&card.paused?.some(x=>x.slot===a.slot),"Unknown paused slot");}
 else if(action==="continue_as_heir"){requireTrue(card.stage==="ended"&&validText(a.heir_id)&&card.heirs?.some(x=>x.id===a.heir_id),"Unknown heir");}
 else if(action==="play_one_year"){requireTrue(card.stage==="playing"&&validText(a.choice_id)&&(a.choice_id==="drift"||card.choices?.some(x=>x.id===a.choice_id)),"Choice is not available");}
 else if(action==="choose_legacy"){requireTrue(card.stage==="legacy"&&validText(a.choice_id),"Legacy decision unavailable");}
 else if(action==="answer_family_offer"){requireTrue(card.stage==="favor"&&["accept","decline"].includes(a.choice_id),"Family offer unavailable");}
}
// This competes with commit in D1, never with an in-memory flag. No receipt
// or player row is removed. A fresh reservation always gets a fresh nonce.
async function releasePending(db,owner,id,base,digest){
 const result=await db.prepare("DELETE FROM jobs WHERE owner=? AND job_id=? AND base_revision=? AND status='pending' AND COALESCE((SELECT revision FROM players WHERE owner=?),0)=? AND COALESCE((SELECT checkpoint_sha256 FROM players WHERE owner=?),'')=?")
   .bind(owner,id,base,owner,base,owner,digest).run();
 requireTrue(result.meta.changes===1,"Reservation changed. Read the committed card before trying again.");
}
function checkSnapshot(cp,card){
 requireTrue(enc.encode(cp).length<=MAX_CHECKPOINT,"Checkpoint exceeds byte limit");
 const envelope=JSON.parse(cp), active=JSON.parse(envelope.active), w=active.world;
 requireTrue(keys(envelope,["active","paused"])&&typeof envelope.active==="string"&&
   (envelope.paused===null||typeof envelope.paused==="string"),"Invalid checkpoint envelope");
 const lives=envelope.paused===null?{}:JSON.parse(envelope.paused).lives;
 requireTrue(obj(lives)&&Object.keys(lives).length<=8,"Invalid archive");
 const seen=new Set();
 for(const [slot,life] of [[null,active],...Object.entries(lives)]){
  const world=life.world, person=world.characters[world.protagonist_id];
  requireTrue((slot===null||int(life.revision,1,active.revision-1)&&String(life.revision)===slot)&&
    int(world.current_year,1800,5000)&&int(world.seed,0,999999)&&!seen.has(world.seed)&&
    person.id===world.protagonist_id&&person.is_protagonist===true&&
    (!life.ambient||life.ambient.seed===world.seed),"Invalid life or slot");
  seen.add(world.seed);
 }
 const actor=w.characters[w.protagonist_id];
 const stage=actor.death_year!=null?"ended":active.legacy?"legacy":active.favor?.offered?"favor":"playing";
 requireTrue(actor.id===w.protagonist_id&&active.revision===card.revision&&w.current_year===card.year&&
   actor.name===card.name&&card.age===(actor.death_year??w.current_year)-actor.birth_year&&card.stage===stage&&
   active.story===card.story,"Card and checkpoint disagree");
 return active;
}
async function enqueue(db,owner,action,a){
 const state=await getState(db,owner);const card=cardOf(state);
 const imp=await db.prepare("SELECT status FROM imports WHERE owner=?").bind(owner).first();
 requireTrue(imp?.status!=="pending","Existing-life import pending");
 validateAction(action,a,card);
 if(action==="start_life"&&state)return {status:"already_started",card};
 const base=state?.revision??0;
 const canonical=JSON.stringify(Object.fromEntries(Object.entries(a).sort(([x],[y])=>x.localeCompare(y))));
 if(state){
  requireTrue(card.revision===base&&await hash(state.checkpoint)===state.checkpoint_sha256,"Inconsistent player snapshot");
  const active=checkSnapshot(state.checkpoint,card);
  if(action==="new_life"){
   const saved=JSON.parse(state.checkpoint).paused;
   const slots=saved===null?[]:Object.values(JSON.parse(saved).lives);
   requireTrue(slots.length<8&&![active,...slots].some(l=>l.world.seed===a.seed),"Full archive or duplicate seed");
  }
  if(action==="choose_legacy")requireTrue(card.legacy?.choices?.some(c=>c.id===a.choice_id),"Legacy choice not offered");
  if(["play_one_year","play_planned_year"].includes(action))requireTrue(card.year<5000,"Year limit reached");
 }
 const id=await hash(JSON.stringify([owner,base,state?.checkpoint_sha256,action,canonical,crypto.randomUUID()]));
 // One job per owner/revision, concurrent submissions cannot create forks.
 await db.prepare("INSERT OR IGNORE INTO jobs(owner,job_id,base_revision,action,args_json,status) SELECT ?,?,?,?,?, 'pending' WHERE COALESCE((SELECT revision FROM players WHERE owner=?),0)=? AND COALESCE((SELECT checkpoint_sha256 FROM players WHERE owner=?),'')=? AND COALESCE((SELECT last_job FROM players WHERE owner=?),'')=? AND NOT EXISTS(SELECT 1 FROM imports WHERE owner=? AND status='pending')").bind(owner,id,base,action,canonical,owner,base,owner,state?.checkpoint_sha256??"",owner,state?.last_job??"",owner).run();
 const existing=await pending(db,owner);
 requireTrue(existing?.base_revision===base&&existing.action===action&&existing.args_json===canonical,"Revision already has a different queued decision or was completed");
 return {status:existing.status,job_id:existing.job_id,base_revision:base,card,notice:"Queued, not simulated. The actual Python runner must commit the next revision."};
}
function validateCard(card,next){
 requireTrue(obj(card)&&int(card.revision,1,1000)&&card.revision===next&&validText(card.name)&&int(card.year,1800,5000)&&int(card.age,0,200)&&["playing","ended","legacy","favor"].includes(card.stage),"Invalid signed life card");
}
async function commit(db,owner,a){
 requireTrue(keys(a,["payload","signature"])&&validText(a.payload,MAX_REQUEST),"Invalid commit payload");
 await verifySig("aetherweave/commit/v1\n"+a.payload,a.signature);
 const result=JSON.parse(a.payload);
 requireTrue(keys(result,["job_id","base_revision","checkpoint","card"])&&ID.test(result.job_id)&&int(result.base_revision,0,999)&&validText(result.checkpoint,MAX_CHECKPOINT),"Malformed signed result");
 const id=result.job_id,base=result.base_revision,next=base+1;validateCard(result.card,next);
 const snapshot=checkSnapshot(result.checkpoint,result.card);
 const j=await getJob(db,owner,id);requireTrue(j&&j.base_revision===base,"Unknown job or wrong owner");
 const digest=await hash(result.checkpoint);
 if(j.status==="completed"){requireTrue(j.result_sha256===digest,"Conflicting signed replay");return {status:"completed",job_id:id,revision:next,checkpoint_sha256:digest};}
 const old=await getState(db,owner);requireTrue((old?.revision??0)===base,"Stale engine result");
 const prev=cardOf(old);
 if(old)requireTrue(await hash(old.checkpoint)===old.checkpoint_sha256&&prev.revision===base,"Inconsistent source snapshot");
 requireTrue(actionNames.has(j.action),"Unknown pending action");
 const args=JSON.parse(j.args_json);
 if(j.action==="resume_life"){
  const target=JSON.parse(JSON.parse(old.checkpoint).paused).lives[args.slot].world;
  requireTrue(snapshot.world.seed===target.seed&&result.card.year===target.current_year,"Wrong resumed life");
 }else if(j.action==="start_life"||j.action==="new_life"){
  requireTrue(result.card.year===2000&&(args.seed===undefined||snapshot.world.seed===args.seed),"Unexpected new life");
 }else{
  requireTrue(JSON.parse(old.checkpoint).paused===JSON.parse(result.checkpoint).paused,"Ordinary decision changed archive");
  const before=checkSnapshot(old.checkpoint,prev);
  requireTrue(before.world.seed===snapshot.world.seed&&
    snapshot.world.protagonist_id===(j.action==="continue_as_heir"?args.heir_id:before.world.protagonist_id),"Wrong active life");
 }
 if(j.action==="play_one_year")requireTrue(result.card.year===prev.year+1,"Year did not advance exactly once");
 else if(["choose_legacy","answer_family_offer","continue_as_heir"].includes(j.action))requireTrue(result.card.year===prev.year,"Non-year action changed game year");
 const cardJson=JSON.stringify(result.card);
 const q1=db.prepare("INSERT INTO players(owner,revision,card_json,checkpoint,checkpoint_sha256,last_job) SELECT ?,?,?,?,?,? WHERE COALESCE((SELECT revision FROM players WHERE owner=?),0)=? AND COALESCE((SELECT checkpoint_sha256 FROM players WHERE owner=?),'')=? AND EXISTS(SELECT 1 FROM jobs WHERE owner=? AND job_id=? AND status='pending') ON CONFLICT(owner) DO UPDATE SET revision=excluded.revision,card_json=excluded.card_json,checkpoint=excluded.checkpoint,checkpoint_sha256=excluded.checkpoint_sha256,last_job=excluded.last_job WHERE players.revision=?").bind(owner,next,cardJson,result.checkpoint,digest,id,owner,base,owner,old?.checkpoint_sha256??"",owner,id,base);
 const q2=db.prepare("UPDATE jobs SET status='completed',result_sha256=? WHERE owner=? AND job_id=? AND status='pending' AND EXISTS(SELECT 1 FROM players WHERE owner=? AND revision=? AND last_job=? AND checkpoint_sha256=?)").bind(digest,owner,id,owner,next,id,digest);
 const results=await db.batch([q1,q2]);
 requireTrue(results[0].meta.changes===results[1].meta.changes,"Commit outcome uncertain. Re-read the card.");
 const finished=await getJob(db,owner,id);
 requireTrue(finished?.status==="completed"&&finished.result_sha256===digest,"Atomic commit did not succeed");
 return {status:"completed",job_id:id,revision:next,checkpoint_sha256:digest,card:result.card};
}
async function callTool(db,owner,name,a){
 if(name==="cancel_pending_import"){
  requireTrue(keys(a,["ticket","confirmed"])&&a.confirmed===true&&typeof a.ticket==="string"&&ID.test(a.ticket),"Confirm the exact import ticket");
  const r=await db.prepare("DELETE FROM imports WHERE owner=? AND ticket=? AND status='pending' AND NOT EXISTS(SELECT 1 FROM players WHERE owner=?) AND NOT EXISTS(SELECT 1 FROM jobs WHERE owner=?)").bind(owner,a.ticket,owner,owner).run();
  requireTrue(r.meta.changes===1,"Import changed. Read the current life.");
  return {status:"cancelled"};
 }
 if(name==="cancel_pending"){
  requireTrue(keys(a,["job_id","base_revision","confirmed"])&&a.confirmed===true&&ID.test(a.job_id)&&typeof a.job_id==="string"&&int(a.base_revision,0,999),"Confirm the exact pending decision");
  const state=await getState(db,owner);
  await releasePending(db,owner,a.job_id,a.base_revision,state?.checkpoint_sha256??"");
  return {status:"cancelled",job_id:a.job_id,base_revision:a.base_revision};
 }
 requireTrue(obj(a),"Arguments must be an object");
 if(name==="recap_life"){
  requireTrue(keys(a,[]),"Unexpected arguments");const state=await getState(db,owner);const card=cardOf(state);
  if(!state)return {stage:"start",recap:"No fictional life has been started.",pending:publicJob(await pending(db,owner))};
  return {stage:card.stage,revision:card.revision,year:card.year,name:card.name,age:card.age,options:(card.legacy||card.favor||card).choices,heirs:card.heirs,legacy:card.legacy,offer:card.favor,reason:card.favor?.reason??null,paused:card.paused,can_start_new:card.can_start_new,recap:card.story,
   resume_note:"This recap covers the latest saved story. Check read_life_history for prior actions. Unconfirmed plans are not saved tasks. Ask which ones still matter before previewing anything else. Pending work is not proof of completion.",
   pending:publicJob(await pending(db,owner))};
 }
 if(name==="read_life_history"){
  requireTrue(keys(a,["year","person"],[])&&(a.year===undefined||int(a.year,0,9999))&&(a.person===undefined||(typeof a.person==="string"&&a.person.length<=80)),"Invalid history filter");
  const state=await getState(db,owner);if(!state)return {stage:"start",time_resolution:"year",events:[]};
  const cp=JSON.parse(state.checkpoint),active=JSON.parse(cp.active),world=active.world,log=world.event_log;
  const base=Math.max(0,log.length-256),events=[],person=(a.person??"").trim().toLocaleLowerCase("en");
  let searched=0;
  for(let i=log.length-1;i>=base&&events.length<6;i--){
   searched++;
   const e=log[i];if(a.year!==undefined&&a.year!==e.year)continue;
   if(person&&!e.description.toLocaleLowerCase("en").includes(person)&&!e.involved.some(id=>world.characters[id]?.name.toLocaleLowerCase("en").includes(person)))continue;
   const cause=Number.isSafeInteger(e.cause_id)&&e.cause_id>=0&&e.cause_id<i?log[e.cause_id]:null;
   events.push({event_index:i,year:e.year,title:e.title,description:e.description,origin:e.origin,cause:cause?{event_index:e.cause_id,year:cause.year,title:cause.title}:null});
  }
  return {time_resolution:"year",year:world.current_year,revision:state.revision,events,
   searched_recent_events:searched,earlier_events_unchecked:searched<log.length,
   history_note:"Newest matches from at most 256 recent events, even for a specified year. Missing records do not establish unfinished plans."};
 }
 if(name==="prepare_existing_life_import"){
  requireTrue(keys(a,[]),"Unexpected arguments");
  requireTrue(!await getState(db,owner)&&!await pending(db,owner),"Hosted life or pending decision exists; migration refused");
  const ticket=await hash(JSON.stringify([owner,crypto.randomUUID(),crypto.randomUUID()]));
  await db.prepare("INSERT OR IGNORE INTO imports(owner,ticket,status) SELECT ?,?,'pending' WHERE NOT EXISTS(SELECT 1 FROM players WHERE owner=?) AND NOT EXISTS(SELECT 1 FROM jobs WHERE owner=?)").bind(owner,ticket,owner,owner).run();
  const row=await db.prepare("SELECT ticket,status FROM imports WHERE owner=?").bind(owner).first();
  requireTrue(row?.status==="pending","Import already completed");
  return {ticket:row.ticket,status:"pending_import",note:"No current life has been created or changed."};
 }
 if(name==="show_life_card"){requireTrue(keys(a,[]),"Unexpected arguments");return readCard(db,owner);}
 if(actionNames.has(name))return enqueue(db,owner,name,a);
 if(name==="poll_turn"){requireTrue(keys(a,["job_id"])&&ID.test(a.job_id),"Invalid job ID");const j=await getJob(db,owner,a.job_id);requireTrue(j,"Job not found");return {job:publicJob(j),card:cardOf(await getState(db,owner))};}
 if(name==="runner_input"){requireTrue(keys(a,["job_id","signature"])&&ID.test(a.job_id),"Invalid job input");await verifySig("aetherweave/input/v1\n"+a.job_id,a.signature);const j=await getJob(db,owner,a.job_id);requireTrue(j&&j.status==="pending","No pending job");const state=await getState(db,owner);requireTrue((state?.revision??0)===j.base_revision,"Stale pending job");return {job_id:j.job_id,action:j.action,args:JSON.parse(j.args_json),base_revision:j.base_revision,checkpoint:state?.checkpoint??null,checkpoint_sha256:state?.checkpoint_sha256??null};}
 if(name==="runner_commit")return commit(db,owner,a);
 throw new Error("Unknown tool");
}
// Service calls are accepted only with a valid trusted-runner signature.
// They do not synthesize a visitor identity. A fetched job is scoped by its
// server-generated identifier; fixture creation is isolated from real users.
async function serviceCall(db,a){
 requireTrue(keys(a,["payload","signature"])&&validText(a.payload,MAX_REQUEST),"Invalid service request");
 await verifySig("aetherweave/service/v1\n"+a.payload,a.signature);
 const req=JSON.parse(a.payload);
 requireTrue(obj(req)&&validText(req.method),"Invalid service operation");
 if(req.method==="list_pending"){
  requireTrue(keys(req,["method"]),"Invalid list operation");
  const rows=await db.prepare("SELECT job_id,base_revision,action,status FROM jobs WHERE status='pending' AND owner NOT LIKE 'fixture:%' ORDER BY created_at LIMIT 10").all();
  return {jobs:rows.results};
 }
 if(req.method==="latest_checkpoint"){
  requireTrue(keys(req,["method"]),"Invalid checkpoint operation");
  const rows=await db.prepare("SELECT revision,card_json,checkpoint,checkpoint_sha256 FROM players WHERE owner NOT LIKE 'fixture:%' LIMIT 2").all();
  requireTrue(rows.results.length===1,"Expected exactly one active owner; use a per-player runner for a multi-user installation");
  const r=rows.results[0];return {revision:r.revision,card:JSON.parse(r.card_json),checkpoint:r.checkpoint,checkpoint_sha256:r.checkpoint_sha256};
 }
 if(req.method==="fixture_start"){
  requireTrue(keys(req,["method","fixture","seed"])&&/^[0-9a-f]{32}$/.test(req.fixture)&&int(req.seed,0,999999),"Invalid fixture");
  return enqueue(db,"fixture:"+req.fixture,"start_life",{seed:req.seed});
 }
 if(req.method==="fixture_card"){
  requireTrue(keys(req,["method","fixture"])&&/^[0-9a-f]{32}$/.test(req.fixture),"Invalid fixture");
  return readCard(db,"fixture:"+req.fixture);
 }
 if(req.method==="fixture_year"){
  requireTrue(keys(req,["method","fixture","revision","choice_id"])&&/^[0-9a-f]{32}$/.test(req.fixture),"Invalid fixture");
  return enqueue(db,"fixture:"+req.fixture,"play_one_year",{revision:req.revision,choice_id:req.choice_id});
 }
 if(req.method==="import_existing"){
  requireTrue(keys(req,["method","ticket","checkpoint","card","source_sha256"])&&ID.test(req.ticket)&&ID.test(req.source_sha256)&&validText(req.checkpoint,MAX_CHECKPOINT),"Invalid signed import");
  validateCard(req.card,req.card.revision);checkSnapshot(req.checkpoint,req.card);
  const digest=await hash(req.checkpoint);
  const imp=await db.prepare("SELECT owner,status,checkpoint_sha256 FROM imports WHERE ticket=?").bind(req.ticket).first();
  requireTrue(imp,"Import ticket not found");
  if(imp.status==="completed"){requireTrue(imp.checkpoint_sha256===digest,"Conflicting import replay");return {status:"completed",revision:req.card.revision,checkpoint_sha256:digest};}
  const owner=imp.owner,id="import:"+req.ticket;
  const c1=db.prepare("INSERT OR IGNORE INTO players(owner,revision,card_json,checkpoint,checkpoint_sha256,last_job) SELECT ?,?,?,?,?,? WHERE NOT EXISTS(SELECT 1 FROM jobs WHERE owner=?) AND EXISTS(SELECT 1 FROM imports WHERE owner=? AND ticket=? AND status='pending')").bind(owner,req.card.revision,JSON.stringify(req.card),req.checkpoint,digest,id,owner,owner,req.ticket);
  const c2=db.prepare("UPDATE imports SET status='completed',checkpoint_sha256=? WHERE ticket=? AND status='pending' AND EXISTS(SELECT 1 FROM players WHERE owner=? AND revision=? AND last_job=? AND checkpoint_sha256=?)").bind(digest,req.ticket,owner,req.card.revision,id,digest);
  await db.batch([c1,c2]);
  const finish=await db.prepare("SELECT status,checkpoint_sha256 FROM imports WHERE ticket=?").bind(req.ticket).first();
  requireTrue(finish?.status==="completed"&&finish.checkpoint_sha256===digest,"Import cannot overwrite existing or pending life");
  return {status:"completed",revision:req.card.revision,checkpoint_sha256:digest,card:req.card};
 }
 requireTrue(["job_input","job_commit"].includes(req.method)&&ID.test(req.job_id),"Unknown service action");
 const result=await db.prepare("SELECT owner FROM jobs WHERE job_id=? LIMIT 2").bind(req.job_id).all();
 requireTrue(result.results.length===1,"Job is absent or ambiguous");
 const owner=result.results[0].owner;
 if(req.method==="job_input"){
  requireTrue(keys(req,["method","job_id"]),"Invalid input operation");
  const j=await getJob(db,owner,req.job_id),state=await getState(db,owner);
  requireTrue(j&&j.status==="pending"&&(state?.revision??0)===j.base_revision,"No current pending job");
  return {job_id:j.job_id,action:j.action,args:JSON.parse(j.args_json),base_revision:j.base_revision,checkpoint:state?.checkpoint??null,checkpoint_sha256:state?.checkpoint_sha256??null};
 }
 requireTrue(keys(req,["method","job_id","engine_payload","engine_signature"]),"Invalid commit operation");
 requireTrue(JSON.parse(req.engine_payload).job_id===req.job_id,"Signed job mismatch");
 return commit(db,owner,{payload:req.engine_payload,signature:req.engine_signature});
}
async function boundedJSON(request){
 const reader=request.body?.getReader();requireTrue(reader,"Body required");let chunks=[],n=0;
 for(;;){const x=await reader.read();if(x.done)break;n+=x.value.byteLength;if(n>MAX_REQUEST){await reader.cancel();throw new Error("Request too large");}chunks.push(x.value);}
 const bytes=new Uint8Array(n);let p=0;for(const x of chunks){bytes.set(x,p);p+=x.length;}
 return JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
}
const html='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AetherWeave · private interoperability lab</title><style>body{background:#10151b;color:#e8edf4;font:18px system-ui;max-width:700px;margin:8vh auto;padding:24px;line-height:1.6}h1{font-size:3rem;line-height:1.1;color:#f3d68c}small{color:#9fb3c9}section{border:1px solid #354150;border-radius:14px;padding:22px}</style><main><small>PRIVATE PLAYTEST · ENGINE BRIDGE</small><h1>AetherWeave</h1><section><h2>One world. Many conversations.</h2><p>Use the Site’s ChatGPT plugin to read your committed life or submit an explicit decision. The durable bridge accepts only signed results from the real simulation engine. A queued decision is not a finished turn.</p><p>This interoperability lab has no preloaded lives and does not execute the Python simulation itself.</p></section></main></html>';
export {callTool,tools};
export default {async fetch(request,env){
 const u=new URL(request.url);
 if(u.pathname==="/"&&request.method==="GET")return new Response(html,{headers:{"Content-Type":"text/html; charset=utf-8","Cache-Control":"no-store","Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"}});
 if(u.pathname==="/runner"&&request.method==="POST"){
  try{return json({ok:true,result:await serviceCall(env.DB,await boundedJSON(request))});}
  catch(e){return json({ok:false,error:e instanceof Error?e.message:"Runner refused request"},403);}
 }
 if(u.pathname!=="/mcp"||request.method!=="POST")return new Response("Not found",{status:404});
 let body;try{const reader=request.body?.getReader();requireTrue(reader,"Body required");let chunks=[],n=0;for(;;){const x=await reader.read();if(x.done)break;n+=x.value.byteLength;if(n>MAX_REQUEST){await reader.cancel();return json({error:"Request too large"},413);}chunks.push(x.value);}const bytes=new Uint8Array(n);let p=0;for(const x of chunks){bytes.set(x,p);p+=x.length;}body=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));requireTrue(obj(body)&&body.jsonrpc==="2.0","Invalid JSON RPC");}catch{return json({jsonrpc:"2.0",id:null,error:{code:-32700,message:"Invalid request"}},400);}
 const {id,method,params}=body;
 if(method==="server/discover")return json({jsonrpc:"2.0",id,result:{supportedVersions:["2026-07-28"],capabilities:{tools:{}}}});
 if(method==="tools/list")return json({jsonrpc:"2.0",id,result:{tools}});
 if(method!=="tools/call")return json({jsonrpc:"2.0",id,error:{code:-32601,message:"Unknown method"}});
 const owner=request.headers.get("oai-authenticated-user-id");if(!validText(owner,256))return json({jsonrpc:"2.0",id,error:{code:-32001,message:"Authentication required"}},401);
 try{requireTrue(obj(params)&&validText(params.name),"Invalid tool request");const r=await callTool(env.DB,owner,params.name,params.arguments??{});return json({jsonrpc:"2.0",id,result:{content:[{type:"text",text:JSON.stringify(r)}],structuredContent:r,isError:false}});}
 catch(e){return json({jsonrpc:"2.0",id,result:{content:[{type:"text",text: e instanceof Error ? e.message : "Bridge refused request"}],isError:true}});}
}};
