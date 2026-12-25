const publicBuildInfo=null; // Replaced only by the pinned Worker build.
import {admitPlayer,allowPilotRequest} from "./pilot-limits.mjs";
import {dashboard,chronicle} from "./dashboard.mjs";
import {gamePage,script} from "./web.mjs";
import {executeNative,inspectNative,validatePortable,archiveBytes} from "./native-engine.mjs";
/* AetherWeave native hosted engine. Only authenticated, explicit player decisions can commit. */
const MAX_REQUEST = 1_500_000;
const MAX_CHECKPOINT = 1_100_000;
const ID = /^[0-9a-f]{64}$/;
const seed = {type:"integer",minimum:0,maximum:999999};
const rev = {type:"integer",minimum:1,maximum:999};
const text = {type:"string",minLength:1,maxLength:200};
const job = {type:"string",pattern:"^[0-9a-f]{64}$"};
const schema = (properties={},required=[])=>({type:"object",properties,required,additionalProperties:false});
const tools = [
 {name:"show_life_card",description:"Read committed status and capacity. Next-year choices require voice_plan or year_plan. Never advances the game.",inputSchema:schema(),annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false}},
 {name:"start_life",description:"On explicit player request, start a new seed if no life exists. The hosted engine commits the result; if pending, use only the existing retry path.",inputSchema:schema({seed},["seed"]),annotations:{readOnlyHint:false,destructiveHint:false,openWorldHint:false}},
 {name:"play_one_year",description:"Legacy compatibility only; do not use for ordinary conversation. Use voice_plan/year_plan then play_planned_year. Only an explicitly requested classic choice may use this tool.",inputSchema:schema({revision:rev,choice_id:text},["revision","choice_id"]),annotations:{readOnlyHint:false,destructiveHint:true,openWorldHint:false}},
 {name:"new_life",description:"On explicit player request queue pausing the current life and creating another.",inputSchema:schema({revision:rev,seed},["revision"]),annotations:{readOnlyHint:false,destructiveHint:false,openWorldHint:false}},
 {name:"resume_life",description:"On explicit player request queue resuming a paused life.",inputSchema:schema({revision:rev,slot:rev},["revision","slot"]),annotations:{readOnlyHint:false,destructiveHint:false,openWorldHint:false}},
 {name:"continue_as_heir",description:"On explicit player request queue continuing as a selected heir.",inputSchema:schema({revision:rev,heir_id:text},["revision","heir_id"]),annotations:{readOnlyHint:false,destructiveHint:true,openWorldHint:false}},
 {name:"choose_legacy",description:"On explicit player request queue inheritance decision.",inputSchema:schema({revision:rev,choice_id:text},["revision","choice_id"]),annotations:{readOnlyHint:false,destructiveHint:true,openWorldHint:false}},
 {name:"answer_family_offer",description:"On explicit player request queue a family offer answer.",inputSchema:schema({revision:rev,choice_id:text},["revision","choice_id"]),annotations:{readOnlyHint:false,destructiveHint:true,openWorldHint:false}},
 {name:"poll_turn",description:"Read the actual status of a queued turn; pending means not yet simulated.",inputSchema:schema({job_id:job},["job_id"]),annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false}},
];
tools.push({name:"retry_pending",description:"Retry only the current pending job after an explicit player request. Cannot create an additional action.",inputSchema:schema({job_id:job},["job_id"]),annotations:{readOnlyHint:false,destructiveHint:true,openWorldHint:false}});
tools.push({name:"recap_life",description:"Read the committed fictional life; for next-year choices call voice_plan or year_plan. No time advances.",inputSchema:schema(),annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false}},
 {name:"read_life_history",description:"Read up to six recorded fictional events from the latest 256 records or the full specified year; does not advance the game. Check earlier_events_unchecked; use life_journal for additional evidence. Missing results do not establish unfinished plans.",inputSchema:schema({year:{type:"integer",minimum:0,maximum:9999},person:{type:"string",maxLength:80}}),annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false}});
tools.push(
 {name:"relationship_contacts",description:"Up to 12 ranked contacts. To find others use voice_plan with objective relationship and contact_name (first or full name) or exact target_id. If ambiguous ask for clarification. Read relationship_scene for the selected contact. No state change.",inputSchema:schema(),annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false}},
 {name:"relationship_scene",description:"Read a fictional contact's grounded reply, recorded shared events, personality, beliefs and currently available choices; never invent events or advance time.",inputSchema:schema({target_id:text,topic:{type:"string",maxLength:200}},["target_id"]),annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false}},
 {name:"relationship_interact",description:"Commit exactly one explicitly selected offered relationship action with current revision and evidence ID. This changes fictional relationship state but does not advance a year.",inputSchema:schema({revision:rev,target_id:text,action:text,evidence:{type:["integer","null"],minimum:0,maximum:20000}},["revision","target_id","action","evidence"]),annotations:{readOnlyHint:false,destructiveHint:true,openWorldHint:false}}
);
tools.push(
 {name:"family_tree",description:"Read the actual bounded family tree for the current fictional world without changing it.",inputSchema:schema(),annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false}},
 {name:"world_updates",description:"Read recent important committed fictional events for an opt-in recap. Use the returned cursor only for the same seed and life; no time advances.",inputSchema:schema({after:{type:"integer",minimum:-1,maximum:20000}},[]),annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false}}
);
const uiURI="ui://aetherweave/turn.html";
const chronicleURI="ui://aetherweave/chronicle.html";
const chronicleViews=["life","family","threads","finances"];
const chronicleArgs=schema({view:{type:"string",enum:chronicleViews}},[]);
const visualReadHints={readOnlyHint:true,destructiveHint:false,openWorldHint:false};
tools.push({name:"open_dashboard",description:"Only on an explicit visual dashboard request. Optional full dashboard; ordinary questions use show_life_card instead.",inputSchema:schema(),annotations:visualReadHints,_meta:{ui:{resourceUri:uiURI},"openai/ui":{entrypoints:[{type:"global"},{type:"thread"}]}}});
tools.push({name:"chronicle_summary",description:"Text-only committed fictional life, family, life threads or finances. Never requires a widget; no decisions or time advance.",inputSchema:chronicleArgs,annotations:visualReadHints});
tools.push({name:"render_chronicle",description:"Only when the player explicitly asks for a visual card. Read-only Living Chronicle; if the visual fails read its identical structured/text result or use chronicle_summary.",inputSchema:chronicleArgs,annotations:visualReadHints,_meta:{ui:{resourceUri:chronicleURI}}});
tools.push(
 {name:"year_plan",description:"Offer grounded plans for this fictional character for one year. Explain due_promises before advancing. Read only.",inputSchema:schema(),annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false}},
 {name:"play_planned_year",description:"Commit one explicitly selected offered plan after the player confirms, one year only, with the current revision. Never infer selection from a question. Summarize card.year_summary events by evidence number separately from plan effects. On REVISION_CONFLICT read fresh options and ask again. Tell a v1 player about the revised v2 future rules before confirming.",inputSchema:schema({revision:rev,plan_id:{type:"string",minLength:1,maxLength:80}},["revision","plan_id"]),annotations:{readOnlyHint:false,destructiveHint:true,openWorldHint:false}}
);
const conversationTools = new Set(["voice_plan","inspect_contact","life_recap","life_journal","shared_ambition_status","preview_shared_ambition","relationship_journey_status","preview_relationship_journey"]);
const readHints = {readOnlyHint:true,destructiveHint:false,openWorldHint:false};
const cursorSchema = {type:"string",maxLength:100};
tools.push(
 {name:"voice_plan",description:"Compare the player’s words using objective and optional constraint (e.g. home_savings/protect_stress). Resolve contact_name or target_id without substituting a namesake. Otherwise read contextual plans by focus or inspect exact ID. Read due_promises aloud before any annual choice. Annual bonding cannot keep a promise. No prediction or commit; year_plan lists all offers.",inputSchema:schema({plan_id:{type:"string",maxLength:80},target_id:{type:"string",maxLength:200},focus:{type:"string",enum:["","career","finances","health","relationships","education","skills","family"]},objective:{type:"string",enum:["","home_savings","career","wellbeing","education","skills","family","relationship","dating","shared_home"]},constraint:{type:"string",enum:["","protect_stress","protect_savings"]},contact_name:{type:"string",maxLength:160}}),annotations:readHints},
 {name:"inspect_contact",description:"Read a fictional contact's recorded beliefs, memories and commitments; optionally filter memory evidence by exact year. No mutation.",inputSchema:schema({target_id:text,topic:{type:"string",maxLength:200},memory_year:{type:"integer",minimum:1800,maximum:5000}},["target_id"]),annotations:readHints},
 {name:"life_recap",description:"Read cursor-bound committed fictional updates only after the player opts in. No automatic time advance or schedule.",inputSchema:schema({opt_in:{type:"boolean"},cursor:cursorSchema},["opt_in"]),annotations:readHints},
 {name:"life_journal",description:"Read one bounded portable journal page of real recorded fictional events and causal evidence. Use cursor only on the same revision.",inputSchema:schema({cursor:cursorSchema,limit:{type:"integer",minimum:1,maximum:12}}),annotations:readHints}
);
tools.push(
 {name:"ambient_status",description:"Read committed everyday-life moments, without changing time or save. Cursor is scoped to the current life.",inputSchema:schema({after:{type:"integer",minimum:0,maximum:1000000}},[]),annotations:readHints},
 {name:"configure_ambient",description:"Only on explicit player request enable or pause optional ambient life. No year advances and no major life state changes. The server supplies the clock.",inputSchema:schema({revision:rev,mode:{type:"string",enum:["enable","pause"]}},["revision","mode"]),annotations:{readOnlyHint:false,destructiveHint:false,openWorldHint:false}},
 {name:"collect_ambient",description:"On a player asking what happened while away, collect due bounded everyday moments ONLY when they previously enabled ambient life. No year advances, no romance or financial decisions. Read saved status afterward.",inputSchema:schema({revision:rev},["revision"]),annotations:{readOnlyHint:false,destructiveHint:false,openWorldHint:false}}
);
tools.push({name:"cancel_pending",description:"Only after explicit confirmation, abandon one exact pending job at its current base. Cannot undo completed work or change a save.",inputSchema:schema({job_id:job,base_revision:{type:"integer",minimum:0,maximum:999},confirmed:{type:"boolean",const:true}},["job_id","base_revision","confirmed"]),annotations:{readOnlyHint:false,destructiveHint:true,openWorldHint:false}});
const goalCents={type:"integer",minimum:0,maximum:1000000000000};
const goalYear={type:"integer",minimum:1800,maximum:5000};
const goalFields={target_id:{type:"string",minLength:1,maxLength:128},protagonist_target_cents:goalCents,participant_target_cents:goalCents,protagonist_reserve_cents:goalCents,participant_reserve_cents:goalCents,review_year:goalYear,deadline_year:goalYear,guardrail:{type:["string","null"],enum:[null,"","protect_stress","protect_savings"]}};
const goalKeys=Object.keys(goalFields);
const goalRequired=goalKeys.filter(k=>k!=="guardrail");
const goalArgs=a=>(a.guardrail===undefined||[null,"","protect_stress","protect_savings"].includes(a.guardrail))&&goalRequired.every(k=>k==="target_id"?validText(a[k],128):k.endsWith("_year")?int(a[k],1800,5000):int(a[k],0,1000000000000));
tools.push(
 {name:"shared_ambition_status",description:"Read a fictional shared home-readiness goal, actual readiness, and consent records. No time or save change.",inputSchema:schema(),annotations:readHints},
 {name:"preview_shared_ambition",description:"Read exact proposed fictional savings/reserve targets and independent NPC response. Optional player guardrail: protect_stress or protect_savings; omit to preserve, empty to remove. No guarantee or NPC obligation. Present complete terms before explicit confirmation.",inputSchema:schema(goalFields,goalRequired),annotations:readHints},
 {name:"shared_ambition_propose",description:"Only after explicit player confirmation, commit the exact displayed fictional proposal including its guardrail (empty if preview has no guardrail), offer digest and revision. Does not advance years, transfer money or establish a romance. NPC response is independently determined.",inputSchema:schema({revision:rev,...goalFields,offer_digest:job},["revision",...goalRequired,"offer_digest"]),annotations:{readOnlyHint:false,destructiveHint:true,openWorldHint:false}},
 {name:"shared_ambition_decide",description:"Only after the player explicitly chooses, confirm the exact recorded counteroffer or withdraw from the shared fictional goal. No time or money moves.",inputSchema:schema({revision:rev,decision:{type:"string",enum:["confirm_counter","withdraw"]},terms_digest:job},["revision","decision","terms_digest"]),annotations:{readOnlyHint:false,destructiveHint:true,openWorldHint:false}}
);
const journeySteps=["invite_date","commit_relationship","withdraw"];
const journeyFields={target_id:{type:"string",minLength:1,maxLength:128},step:{type:"string",enum:journeySteps}};
const journeyKeys=Object.keys(journeyFields);
const journeyArgs=a=>validText(a.target_id,128)&&journeySteps.includes(a.step);
tools.push(
 {name:"relationship_journey_status",description:"Read the recorded journey and next steps. For contacts outside the shortlist use voice_plan with objective dating and contact_name or exact target_id. No year, consent or save changes.",inputSchema:schema(),annotations:readHints},
 {name:"preview_relationship_journey",description:"Preview an exact dating invitation, serious commitment invitation or withdrawal. The NPC response is independently determined from recorded evidence. Read only; present the displayed response and ask before committing.",inputSchema:schema(journeyFields,journeyKeys),annotations:readHints},
 {name:"relationship_journey_decide",description:"Only after the player expressly confirms the exact displayed fictional relationship step, commit it using its offer digest and current revision. No year or money moves. Never claim consent merely from a preview.",inputSchema:schema({revision:rev,...journeyFields,offer_digest:job},["revision",...journeyKeys,"offer_digest"]),annotations:{readOnlyHint:false,destructiveHint:true,openWorldHint:false}}
);
const evidenceFields={revision:{type:'integer',minimum:1,maximum:1000},protagonist_id:text,event_index:{type:'integer',minimum:0,maximum:20000},event_year:goalYear,expected_title:{type:'string',minLength:1,maxLength:120},actor_id:text,participant_id:text,epoch:{type:'string',pattern:'^(initial|[0-9a-f]{32})$'}};
const evidenceKeys=Object.keys(evidenceFields).filter(k=>k!=='epoch');
const evidenceRequired=['revision','protagonist_id','event_index','event_year'];
conversationTools.add('recorded_event_evidence');
tools.push({name:'recorded_event_evidence',description:'Check exact committed fictional event fields against current epoch, active character, revision, event index and year. Check recorded_posting for supported activity and budget amounts by actor, including earlier generations. Optional displayed title, actor and participant must match; not a certification of arbitrary narration or human consent. Read only.',inputSchema:schema(evidenceFields,[...evidenceRequired,'epoch']),annotations:readHints});
conversationTools.add('npc_agency_status');
tools.push({name:'npc_agency_status',description:'Read fictional contacts’ independent goals and actual initiative evidence. No save or year changes.',inputSchema:schema({target_id:{type:'string',minLength:1,maxLength:128}}),annotations:readHints},{name:'npc_agency_enable',description:'Only after explicit confirmation activate one bounded cohort of independently chosen NPC goals. No year, money or romance changes.',inputSchema:schema({revision:rev},['revision']),annotations:{readOnlyHint:false,destructiveHint:true,openWorldHint:false}});
const momentActivities=["gym","healthy_dinner","movie","walk","coffee","museum","cook_together","study","park"];
const momentFields={target_id:{type:"string",minLength:1,maxLength:128},activities:{type:"array",minItems:1,maxItems:3,uniqueItems:true,items:{type:"string",enum:momentActivities}},mode:{type:"string",enum:["social","date"]},budget_cents:{type:"integer",minimum:0,maximum:100000}};
const momentKeys=Object.keys(momentFields);
const momentArgs=a=>validText(a.target_id,128)&&Array.isArray(a.activities)&&a.activities.length>=1&&a.activities.length<=3&&new Set(a.activities).size===a.activities.length&&a.activities.every(x=>momentActivities.includes(x))&&["social","date"].includes(a.mode)&&int(a.budget_cents,0,100000);
conversationTools.add("living_moment_status");conversationTools.add("preview_living_moment");
tools.push({name:"living_moment_status",description:"Read fictional outing catalog, remaining proposals and recent recorded moments. No save or year changes.",inputSchema:schema(),annotations:readHints},
{name:"preview_living_moment",description:"For a specific fictional outing (e.g. gym, healthy_dinner, movie), resolve the exact contact ID and preview the ordered agenda, total fictional cost, duration and independent response. Read only. Confirm the exact preview before committing.",inputSchema:schema(momentFields,momentKeys),annotations:readHints},
{name:"living_moment_decide",description:"Only after explicit confirmation commit the exact fictional outing and NPC response. Accepted outings have measured costs and consequences; decline or alternative costs nothing. No year advances. Never invent a date. Read living_moment_status after completion and offer any due acknowledgment separately.",inputSchema:schema({revision:rev,...momentFields,offer_digest:job},["revision",...momentKeys,"offer_digest"]),annotations:{readOnlyHint:false,destructiveHint:true,openWorldHint:false}});

const agencyKinds=["everyday","journey","proposal"];
const agencyStepKinds=["exercise","rest","practice","hobby","study","buy_asset","repay_debt","apply_job","work","reading_hour_v1","inventory_count_v1","budget","gift_support","recreation","buy_title","move_home","rent_room_v1","leave_room_v1","course","appointment","project","care_visit","marriage_talk","private_intimacy","wedding","share_home","set_limit","pay_bill","family_talk","pregnancy_self","pregnancy_partner","household_work","parent_time","child_learning","set_intention","clear_intention"];
const scopes=["local","domestic","international"];
const agencyFields={kind:{type:"string",enum:agencyKinds},parameters:{type:"object"}};
const agencyKeys=Object.keys(agencyFields);
const travelFields={target_id:{type:"string",minLength:1,maxLength:128},scope:{type:"string",enum:scopes}};
const travelKeys=Object.keys(travelFields);
const travelArgs=a=>validText(a.target_id,128)&&scopes.includes(a.scope);
// Compile-time experiment only. No request parameter or runtime toggle.
// Qualify in an isolated database with a single writer version.
const stagedAudience = false;
const importNotice = "File restore is unavailable in this profile. A file checksum cannot verify its origin or owner. Reopen your saved life with the same account on this Site. Keep downloads private and never paste a save into chat.";
const page=gamePage(stagedAudience?importNotice:"");
if(stagedAudience){
 const show=tools.find(t=>t.name==="show_life_card");
 show.description+=" "+importNotice;
}
const recreationV1 = Object.freeze(["Bird watching","Drawing","Puzzles","Reading for leisure"]);
const partnerKinds = new Set(["marriage_talk","private_intimacy","family_talk",
 "pregnancy_self","pregnancy_partner","household_work","wedding","share_home"]);
const recreationHelp = "Choose an exact recreation option from life_action_catalog. Ask which option the player wants. Never substitute a label or enter personal details.";
const fictionalTerms = "In-game amounts only. No real payment, checkout or purchase.";

function checkAudienceAction(a,card){
 requireTrue(agencyArgs(a),"Use an exact action from the current catalog.");
 const steps=a.kind==="everyday"?a.parameters.actions:[];
 requireTrue(steps.every(x=>x.kind!=="recreation"||recreationV1.includes(x.subject)),recreationHelp);
 if(!Number.isInteger(card.age)||card.age<18){
  requireTrue(a.kind==="everyday"&&!steps.some(x=>partnerKinds.has(x.kind)),
   "This activity requires adults. Read life_action_catalog for current choices.");
 }
}

async function verifyAudienceOffer(a,state){
 checkAudienceAction(a,cardOf(state));
 const preview=await inspectNative(state.checkpoint,null,"","preview_life_action",-1,
  {kind:a.kind,parameters:a.parameters});
 requireTrue(preview.read_only===true&&preview.revision===a.revision&&
  ID.test(a.offer_digest)&&preview.offer_digest===a.offer_digest,
  "No matching current offer. Read the catalog and confirm a fresh preview.");
}

function audienceCatalog(x,age){
 const everyday=x.kinds?.find(k=>k.kind==="everyday");
 if(!everyday)return;
 const v=everyday.availability;
 v.recreation={...v.recreation,subject:recreationHelp,choices_v1:recreationV1};
 v.note=v.note.replace("or a plain label for generic recreation","or an exact recreation choice")+" "+fictionalTerms;
 everyday.step_contract=everyday.step_contract.replace("an allowed plain recreation label","an exact recreation choice");
 if(Number.isInteger(age)&&age>=18)return;
 x.kinds=[everyday];
 x.everyday_only=true;
 x.existing_routes=x.existing_routes.filter(r=>!r.preview.startsWith("preview_relationship_journey"));
 for(const key of ["family_planning","romantic_conversation","household","parenting"])delete x.grounding[key];
 delete v.contracts.family_planning;
 const hidden=v.kinds.filter(k=>v.kind_blockers[k]);
 v.kinds=v.kinds.filter(k=>!v.kind_blockers[k]);
 for(const k of hidden){
  delete v.kind_blockers[k];
  delete v.contracts.rules[k];
 }
}

// Project only the returned copy. Canonical checkpoints and owner backups remain exact.
// V1 descriptions and serialized event tags are distinct representations.
function audienceText(key,value){
 if(typeof value!=="string")return value;
 if(key==="subject"&&this?.kind==="recreation"&&!recreationV1.includes(value))return "Recreation (label withheld)";
 if(value.includes('"kind":"recreation"'))return "Recreation details withheld from this view.";
 const marker="Recorded generic recreational session: ";
 if(!value.includes(marker))return value;
 return value.replaceAll(/Recorded generic recreational session: ([^.]*)(\.|$)/gu,
  (full,label)=>recreationV1.includes(label)?full:"Recorded recreation (label withheld).");
}
function audienceView(value){
 return JSON.parse(JSON.stringify(value,audienceText));
}

function agencyArgs(a){
 if(!agencyKinds.includes(a.kind)||!obj(a.parameters))return false;
 const p=a.parameters;
 if(a.kind==="proposal")return keys(p,["target_id"])&&validText(p.target_id,128);
 if(a.kind==="journey")return keys(p,["target_id","days","scope","mode","budget_cents"])&&travelArgs(p)&&int(p.days,1,30)&&["solo","social","date"].includes(p.mode)&&int(p.budget_cents,0,10000000);
 return keys(p,["actions","budget_cents"])&&int(p.budget_cents,0,100000000)&&Array.isArray(p.actions)&&p.actions.length>=1&&p.actions.length<=4&&p.actions.every((x,i)=>(keys(x,["kind","subject","minutes","amount_cents"])||(i===0&&keys(x,["kind","subject","minutes","amount_cents","day"])&&int(x.day,1,365)))&&agencyStepKinds.includes(x.kind)&&typeof x.subject==="string"&&x.subject.length<=128&&int(x.minutes,15,480)&&int(x.amount_cents,0,100000000));
}
for(const name of ["life_action_catalog","travel_preferences","preview_life_action"])conversationTools.add(name);
tools.push({name:"life_action_catalog",description:"Discover structured player-directed everyday actions, shared journeys and proposals, exact parameters, and existing routes. For careers read everyday availability.jobs path and preview_step. Refresh after each confirmed step. Read only. Never invent a missing outcome.",inputSchema:schema(),annotations:readHints},
{name:"travel_preferences",description:"Read the contact's model-derived fictional travel preferences from actual state. Not consent, not invented history.",inputSchema:schema(travelFields,travelKeys),annotations:readHints},
{name:"preview_life_action",description:"Read-only exact preview: everyday parameters actions and budget_cents; journey parameters target_id, days, scope, mode and budget_cents; proposal parameters target_id. Call life_action_catalog first. Show actual quote, effects and independent responses.",inputSchema:schema(agencyFields,agencyKeys),annotations:readHints},
{name:"life_action_decide",description:"Only after explicit confirmation commit one exact life action preview including parameters, digest, revision and epoch. No annual advancement or real spending.",inputSchema:schema({revision:rev,...agencyFields,offer_digest:job},["revision",...agencyKeys,"offer_digest"]),annotations:{readOnlyHint:false,destructiveHint:true,openWorldHint:false}});

const MCP_READ_ALLOWLIST=new Set(['show_life_card','open_dashboard','chronicle_summary','render_chronicle','poll_turn','recap_life','read_life_history','relationship_contacts','relationship_scene','family_tree','world_updates','year_plan','voice_plan','inspect_contact','life_recap','life_journal','ambient_status','shared_ambition_status','preview_shared_ambition','relationship_journey_status','preview_relationship_journey','recorded_event_evidence','npc_agency_status','living_moment_status','preview_living_moment','life_action_catalog','travel_preferences','preview_life_action']);
const strictMcp=env=>env?.AETHERWEAVE_MCP_READ_ONLY!==undefined&&env.AETHERWEAVE_MCP_READ_ONLY!=='0';
const mutations=new Set(tools.filter(t=>!t.annotations.readOnlyHint).map(t=>t.name));
for(const tool of tools)if(mutations.has(tool.name)){
 tool.inputSchema.properties.epoch={type:"string",pattern:"^(initial|[0-9a-f]{32})$"};
 tool.inputSchema.required.push("epoch");
 tool.description+=" Use the exact epoch from the offered read or pending result. Missing/stale epoch: refresh, reassess and confirm again; never replay automatically.";
}
const actionNames = new Set([...tools.slice(1,8).map(x=>x.name),"relationship_interact","play_planned_year","shared_ambition_propose","shared_ambition_decide","relationship_journey_decide","npc_agency_enable","living_moment_decide","life_action_decide"]);
const enc = new TextEncoder();
const json = (x,status=200)=>Response.json(x,{status,headers:{"Cache-Control":"no-store"}});
const hash = async x=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",enc.encode(x)))).map(b=>b.toString(16).padStart(2,"0")).join("");
function requireTrue(ok,reason){if(!ok)throw new Error(reason);}
function obj(x){return !!x&&typeof x==="object"&&!Array.isArray(x);}
function keys(x,allowed,required=allowed){return obj(x)&&Object.keys(x).every(k=>allowed.includes(k))&&required.every(k=>Object.hasOwn(x,k));}
function validText(x,max=200){return typeof x==="string"&&x.length>0&&x.length<=max;}
function int(x,min,max){return typeof x==="number"&&Number.isSafeInteger(x)&&x>=min&&x<=max;}
const INITIAL_EPOCH="initial";
const epochOK=e=>typeof e==="string"&&/^(initial|[0-9a-f]{32})$/.test(e);
const nextEpoch=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,"0")).join("");
async function readEpoch(db,owner){
 const row=await db.prepare("SELECT epoch FROM owner_incarnations WHERE owner=?").bind(owner).first();
 if(row){requireTrue(epochOK(row.epoch)&&row.epoch!==INITIAL_EPOCH,"Invalid server generation");return row.epoch;}
 // Missing migrated state must never silently look like a virgin account.
 requireTrue(!(await getState(db,owner))&&!(await pending(db,owner)),"Generation migration required");
 return INITIAL_EPOCH;
}
async function checkEpoch(db,owner,epoch){
 requireTrue(epochOK(epoch)&&await readEpoch(db,owner)===epoch,"Missing or stale world generation. Refresh and explicitly choose again.");
}
async function claimEpoch(db,owner,epoch){
 await checkEpoch(db,owner,epoch);
 if(epoch!==INITIAL_EPOCH)return epoch;
 const fresh=nextEpoch();
 const r=await db.prepare("INSERT OR IGNORE INTO owner_incarnations(owner,epoch) SELECT ?,? WHERE NOT EXISTS(SELECT 1 FROM players WHERE owner=?) AND NOT EXISTS(SELECT 1 FROM jobs WHERE owner=?)").bind(owner,fresh,owner,owner).run();
 requireTrue(r.meta.changes===1,"World generation changed. Refresh and explicitly choose again.");
 return fresh;
}
function withEpoch(result,epoch){
 const out={...result,epoch};
 if(obj(result.card))out.card={...result.card,epoch};
 if(obj(result.pending))out.pending={...result.pending,epoch};
 return out;
}
async function getState(db,owner){const state=await db.prepare("SELECT revision,card_json,checkpoint,checkpoint_sha256,last_job FROM players WHERE owner=?").bind(owner).first();
 if(state?.checkpoint.startsWith('{"archive":"aw-pages-1",'))requireTrue(await hash(state.checkpoint)===state.checkpoint_sha256,"Archive checksum mismatch");
 return state;}
async function pending(db,owner){return db.prepare("SELECT job_id,base_revision,action,args_json,status FROM jobs WHERE owner=? AND status='pending' ORDER BY base_revision LIMIT 1").bind(owner).first();}
async function getJob(db,owner,id){return db.prepare("SELECT job_id,base_revision,action,args_json,status,result_sha256 FROM jobs WHERE owner=? AND job_id=?").bind(owner,id).first();}
const cardOf=s=>{
 if(!s)return {stage:"start",revision:0};
 const card=JSON.parse(s.card_json);
 // v1 persisted cards remain untouched in D1; disclose new law on read.
 if(!Object.hasOwn(card,"ruleset_version")){
  card.ruleset_version=1;card.next_year_ruleset=2;
  card.ruleset_notice="The next explicitly committed year uses corrected rules v2; prior records stay unchanged.";
 }
 return card;
};
function publicJob(j){return j?{job_id:j.job_id,base_revision:j.base_revision,action:j.action,status:j.status}:null;}
// Capacity is computed from the exact committed bytes. It is a read-only
// projection, not an estimate of years or remaining conversation time.
function checkpointCapacity(state){
 const revision=state?.revision??0;
 requireTrue(int(revision,0,1000),"Invalid committed revision");
 const cp=state?.checkpoint??null;
 const raw=cp===null?0:enc.encode(cp).length;
 const portable=cp===null?0:enc.encode(JSON.stringify({format:"aetherweave-save",version:1,revision,checkpoint:cp,checkpoint_sha256:state.checkpoint_sha256})).length;
 const readBaseline=cp===null?0:enc.encode(JSON.stringify([cp,null,"","contacts",-1,null])).length;
 const left=1000-revision;
 const archive=cp?.startsWith('{"archive":"aw-pages-1",')?JSON.parse(cp):null;
 return {...(archive?{archive_pages:archive.pages.length,expanded_bytes:archive.size,expanded_limit:3145728}:{}),revision_limit:1000,remaining_revision_writes:left,
  raw_checkpoint:{used_bytes:raw,limit_bytes:MAX_CHECKPOINT,headroom_bytes:MAX_CHECKPOINT-raw},
  portable_envelope:{used_bytes:portable,limit_bytes:MAX_REQUEST,headroom_bytes:MAX_REQUEST-portable},
  native_contacts_input:{used_bytes:readBaseline,limit_bytes:MAX_REQUEST,headroom_bytes:MAX_REQUEST-readBaseline},
  revision_exhausted:left===0,
  low_headroom:left<=50||MAX_CHECKPOINT-raw<=100000||MAX_REQUEST-portable<=100000||MAX_REQUEST-readBaseline<=100000,
  notice:"Finite pilot capacity. Headroom is measured, not a promise of future writes or years. Conversation reads do not consume game revisions; individual writes and reads may be refused by separate limits. Export the committed life if capacity is low."};
}
async function readCard(db,owner){const s=await getState(db,owner),j=await pending(db,owner);return {card:cardOf(s),pending:publicJob(j),capacity:checkpointCapacity(s),engine_status:j?"pending_engine_execution":"committed",note:"Time advances only when the hosted simulation commits the exact next revision."};}
class RevisionConflict extends Error{
 constructor(offered,current){
  super('REVISION_CONFLICT: offered revision '+offered+', saved revision '+current+
   '. This request was not queued. Read the latest life and options, then confirm again. Never retry automatically.');
  this.details={code:'REVISION_CONFLICT',offered_revision:offered,current_revision:current};
 }
}
function checkRevision(offered,current){
 if(int(offered,1,999)&&int(current,1,1000)&&offered!==current)throw new RevisionConflict(offered,current);
}
function validateAction(action,a,card){
 if(action!=='start_life')checkRevision(a.revision,card.revision);
 if(action==="ambient_transition"){
  requireTrue(keys(a,["revision","mode","authoritative_now"])&&int(a.revision,1,999)&&a.revision===card.revision&&card.stage==="playing"&&["enable","pause","collect"].includes(a.mode)&&int(a.authoritative_now,0,4102444800),"Invalid or stale ambient transition");
  return;
 }
 requireTrue(actionNames.has(action),"Unsupported action");
 if(action==="start_life"){requireTrue(keys(a,["seed"])&&int(a.seed,0,999999),"Invalid seed");return;}
 if(action==="shared_ambition_propose"){requireTrue(keys(a,["revision",...goalKeys,"offer_digest"],["revision",...goalRequired,"offer_digest"])&&int(a.revision,1,999)&&a.revision===card.revision&&card.stage==="playing"&&goalArgs(a)&&ID.test(a.offer_digest),"Invalid or stale shared goal proposal");return;}
 if(action==="npc_agency_enable"){requireTrue(keys(a,["revision"])&&int(a.revision,1,999)&&a.revision===card.revision&&card.stage==="playing","Invalid or stale NPC agency activation");return;}
 if(action==="life_action_decide"){requireTrue(keys(a,["revision",...agencyKeys,"offer_digest"])&&int(a.revision,1,999)&&a.revision===card.revision&&card.stage==="playing"&&agencyArgs(a)&&ID.test(a.offer_digest),"Invalid or stale life action");return;}
 if(action==="living_moment_decide"){requireTrue(keys(a,["revision",...momentKeys,"offer_digest"])&&int(a.revision,1,999)&&a.revision===card.revision&&card.stage==="playing"&&momentArgs(a)&&ID.test(a.offer_digest),"Invalid or stale outing choice");return;}
 if(action==="relationship_journey_decide"){requireTrue(keys(a,["revision",...journeyKeys,"offer_digest"])&&int(a.revision,1,999)&&a.revision===card.revision&&card.stage==="playing"&&journeyArgs(a)&&ID.test(a.offer_digest),"Invalid or stale relationship journey choice");return;}
 if(action==="shared_ambition_decide"){requireTrue(keys(a,["revision","decision","terms_digest"])&&int(a.revision,1,999)&&a.revision===card.revision&&card.stage==="playing"&&["confirm_counter","withdraw"].includes(a.decision)&&ID.test(a.terms_digest),"Invalid or stale shared goal decision");return;}
 if(action==="play_planned_year"){requireTrue(keys(a,["revision","plan_id"])&&int(a.revision,1,999)&&a.revision===card.revision&&card.stage==="playing"&&validText(a.plan_id,80),"Invalid or stale year plan");return;}
 if(action==="relationship_interact"){
  requireTrue(keys(a,["revision","target_id","action","evidence"])&&int(a.revision,1,999)&&a.revision===card.revision&&card.stage==="playing"&&validText(a.target_id)&&validText(a.action)&&(a.evidence===null||int(a.evidence,0,20000)),"Invalid or stale relationship choice");
  return;
 }
 const optional=action==="new_life"?["revision","seed"]:action==="resume_life"?["revision","slot"]:action==="continue_as_heir"?["revision","heir_id"]:["revision","choice_id"];
 requireTrue(keys(a,optional,action==="new_life"?["revision"]:optional)&&int(a.revision,1,999)&&a.revision===card.revision,"Stale or invalid revision; read the life card");
 if(action==="new_life"){requireTrue(a.seed===undefined||int(a.seed,0,999999),"Invalid seed");}
 else if(action==="resume_life"){requireTrue(int(a.slot,1,999)&&card.paused?.some(x=>x.slot===a.slot),"Unknown paused slot");}
 else if(action==="continue_as_heir"){requireTrue(card.stage==="ended"&&validText(a.heir_id)&&card.heirs?.some(x=>x.id===a.heir_id),"Unknown heir");}
 else if(action==="play_one_year"){requireTrue(card.stage==="playing"&&validText(a.choice_id)&&(a.choice_id==="drift"||card.choices?.some(x=>x.id===a.choice_id)),"That classic choice is unavailable. Nothing was queued by this request. Refresh your saved life and check for pending decisions. For current yearly options, read year_plan and confirm only a new explicit selection.");}
 else if(action==="choose_legacy"){requireTrue(card.stage==="legacy"&&validText(a.choice_id),"Legacy decision unavailable");}
 else if(action==="answer_family_offer"){requireTrue(card.stage==="favor"&&["accept","decline"].includes(a.choice_id),"Family offer unavailable");}
}
// This competes with commit in D1, never with an in-memory flag. No receipt
// or player row is removed. A fresh reservation always gets a fresh nonce.
async function releasePending(db,owner,id,base,digest,epoch){
 await checkEpoch(db,owner,epoch);
 const result=await db.prepare("DELETE FROM jobs WHERE owner=? AND job_id=? AND base_revision=? AND status='pending' AND COALESCE((SELECT revision FROM players WHERE owner=?),0)=? AND COALESCE((SELECT checkpoint_sha256 FROM players WHERE owner=?),'')=? AND EXISTS(SELECT 1 FROM owner_incarnations WHERE owner=? AND epoch=?)")
   .bind(owner,id,base,owner,base,owner,digest,owner,epoch).run();
 requireTrue(result.meta.changes===1,"Reservation changed. Read the committed card before trying again.");
}
async function checkSnapshot(cp,card){
 requireTrue(enc.encode(cp).length<=MAX_CHECKPOINT,"Checkpoint exceeds byte limit");
 cp=await archiveBytes(cp);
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
async function enqueue(db,owner,action,a,epoch){
 await checkEpoch(db,owner,epoch);
 const state=await getState(db,owner);const card=cardOf(state);
 validateAction(action,a,card);
 if(action==="start_life"&&state)return {status:"already_started",card};
 const base=state?.revision??0;
 const canonical=JSON.stringify(Object.fromEntries(Object.entries(a).sort(([x],[y])=>x.localeCompare(y))));
 if(state){
  requireTrue(card.revision===base&&await hash(state.checkpoint)===state.checkpoint_sha256,"Inconsistent player snapshot");
  const active=await checkSnapshot(state.checkpoint,card);
  if(stagedAudience&&action==="life_action_decide")await verifyAudienceOffer(a,state);
  if(action==="new_life"){
   const saved=JSON.parse(await archiveBytes(state.checkpoint)).paused;
   const slots=saved===null?[]:Object.values(JSON.parse(saved).lives);
   requireTrue(slots.length<8&&![active,...slots].some(l=>l.world.seed===a.seed),"Full archive or duplicate seed");
  }
  if(action==="choose_legacy")requireTrue(card.legacy?.choices?.some(c=>c.id===a.choice_id),"Legacy choice not offered");
  if(["play_one_year","play_planned_year"].includes(action))requireTrue(card.year<5000,"Year limit reached");
 }
 const id=await hash(JSON.stringify([owner,base,state?.checkpoint_sha256,action,canonical,crypto.randomUUID()]));
 // One job per owner/revision, concurrent submissions cannot create forks.
 await db.prepare("INSERT OR IGNORE INTO jobs(owner,job_id,base_revision,action,args_json,status) SELECT ?,?,?,?,?, 'pending' WHERE COALESCE((SELECT revision FROM players WHERE owner=?),0)=? AND COALESCE((SELECT checkpoint_sha256 FROM players WHERE owner=?),'')=? AND COALESCE((SELECT last_job FROM players WHERE owner=?),'')=? AND EXISTS(SELECT 1 FROM owner_incarnations WHERE owner=? AND epoch=?)").bind(owner,id,base,action,canonical,owner,base,owner,state?.checkpoint_sha256??"",owner,state?.last_job??"",owner,epoch).run();
 await checkEpoch(db,owner,epoch);
 const existing=await pending(db,owner);
 requireTrue(existing?.base_revision===base&&existing.action===action&&existing.args_json===canonical,"Revision already queued or completed. Read the saved life and pending decision before choosing again.");
 return {status:existing.status,job_id:existing.job_id,base_revision:base,card,notice:"Queued, not simulated. The hosted engine must commit the next revision."};
}
function validateCard(card,next){
 requireTrue(obj(card)&&int(card.revision,1,1000)&&card.revision===next&&validText(card.name)&&int(card.year,1800,5000)&&int(card.age,0,200)&&["playing","ended","legacy","favor"].includes(card.stage),"Invalid signed life card");
}
async function commitTrusted(db,owner,result,epoch){
 await checkEpoch(db,owner,epoch);
 requireTrue(keys(result,["job_id","base_revision","checkpoint","card"])&&ID.test(result.job_id)&&int(result.base_revision,0,999)&&validText(result.checkpoint,MAX_CHECKPOINT),"Malformed signed result");
 const id=result.job_id,base=result.base_revision,next=base+1;validateCard(result.card,next);
 const snapshot=await checkSnapshot(result.checkpoint,result.card);
 const j=await getJob(db,owner,id);requireTrue(j&&j.base_revision===base,"Unknown job or wrong owner");
 const digest=await hash(result.checkpoint);
 if(j.status==="completed"){requireTrue(j.result_sha256===digest,"Conflicting signed replay");return {status:"completed",job_id:id,revision:next,checkpoint_sha256:digest};}
 const old=await getState(db,owner);requireTrue((old?.revision??0)===base,"Stale engine result");
 const prev=cardOf(old);
 if(old)requireTrue(await hash(old.checkpoint)===old.checkpoint_sha256&&prev.revision===base,"Inconsistent source snapshot");
 requireTrue(actionNames.has(j.action)||j.action==="ambient_transition","Unknown pending action");
 const args=JSON.parse(j.args_json);
 if(j.action==="resume_life"){
  const target=JSON.parse(JSON.parse(await archiveBytes(old.checkpoint)).paused).lives[args.slot].world;
  requireTrue(snapshot.world.seed===target.seed&&result.card.year===target.current_year,"Wrong resumed life");
 }else if(j.action==="start_life"||j.action==="new_life"){
  requireTrue(result.card.year===2000&&(args.seed===undefined||snapshot.world.seed===args.seed),"Unexpected new life");
 }else{
  requireTrue(JSON.parse(await archiveBytes(old.checkpoint)).paused===JSON.parse(await archiveBytes(result.checkpoint)).paused,"Ordinary decision changed archive");
  const before=await checkSnapshot(old.checkpoint,prev);
  requireTrue(before.world.seed===snapshot.world.seed&&
    snapshot.world.protagonist_id===(j.action==="continue_as_heir"?args.heir_id:before.world.protagonist_id),"Wrong active life");
 }
 if(["play_one_year","play_planned_year"].includes(j.action))requireTrue(result.card.year===prev.year+1,"Year did not advance exactly once");
 else if(["choose_legacy","answer_family_offer","continue_as_heir","relationship_interact","ambient_transition","shared_ambition_propose","shared_ambition_decide","relationship_journey_decide","npc_agency_enable","living_moment_decide","life_action_decide"].includes(j.action))requireTrue(result.card.year===prev.year,"Non-year action changed game year");
 requireTrue(enc.encode(JSON.stringify({format:"aetherweave-save",version:1,revision:next,checkpoint:result.checkpoint,checkpoint_sha256:digest})).length<=MAX_REQUEST,"Save would exceed backup limit");
 const cardJson=JSON.stringify(result.card);
 const q1=db.prepare("INSERT INTO players(owner,revision,card_json,checkpoint,checkpoint_sha256,last_job) SELECT ?,?,?,?,?,? WHERE COALESCE((SELECT revision FROM players WHERE owner=?),0)=? AND COALESCE((SELECT checkpoint_sha256 FROM players WHERE owner=?),'')=? AND EXISTS(SELECT 1 FROM jobs WHERE owner=? AND job_id=? AND status='pending') AND EXISTS(SELECT 1 FROM owner_incarnations WHERE owner=? AND epoch=?) ON CONFLICT(owner) DO UPDATE SET revision=excluded.revision,card_json=excluded.card_json,checkpoint=excluded.checkpoint,checkpoint_sha256=excluded.checkpoint_sha256,last_job=excluded.last_job WHERE players.revision=?").bind(owner,next,cardJson,result.checkpoint,digest,id,owner,base,owner,old?.checkpoint_sha256??"",owner,id,owner,epoch,base);
 const q2=db.prepare("UPDATE jobs SET status='completed',result_sha256=? WHERE owner=? AND job_id=? AND status='pending' AND EXISTS(SELECT 1 FROM players WHERE owner=? AND revision=? AND last_job=? AND checkpoint_sha256=?) AND EXISTS(SELECT 1 FROM owner_incarnations WHERE owner=? AND epoch=?)").bind(digest,owner,id,owner,next,id,digest,owner,epoch);
 const results=await db.batch([q1,q2]);
 requireTrue(results[0].meta.changes===results[1].meta.changes,"Commit outcome uncertain. Re-read the card.");
 const finished=await getJob(db,owner,id);
 requireTrue(finished?.status==="completed"&&finished.result_sha256===digest,"Atomic commit did not succeed");
 return {status:"completed",job_id:id,revision:next,checkpoint_sha256:digest,card:result.card};
}
async function enqueueAndRun(db,owner,action,a,epoch){
 const queued=await enqueue(db,owner,action,a,epoch);
 if(queued.status!=="pending")return queued;
 return runQueued(db,owner,queued.job_id,queued,epoch);
}
// A delayed retry can observe a later decision after the original job completed.
function completedSnapshot(job,state){
 requireTrue(state?.revision===job.base_revision+1&&state.last_job===job.job_id&&
  state.checkpoint_sha256===job.result_sha256,"Reservation changed. Read the current life before acting.");
 return {status:"completed",job_id:job.job_id,revision:state.revision,
  checkpoint_sha256:state.checkpoint_sha256,card:cardOf(state)};
}
async function runQueued(db,owner,id,queued,epoch){
 await checkEpoch(db,owner,epoch);
 try{
  const j=await getJob(db,owner,id),state=await getState(db,owner);
  if(j?.status==="completed")return completedSnapshot(j,state);
  requireTrue(j&&j.status==="pending"&&(state?.revision??0)===j.base_revision,"No current pending job");
  const input={job_id:id,action:j.action,args:JSON.parse(j.args_json),base_revision:j.base_revision,checkpoint:state?.checkpoint??null,checkpoint_sha256:state?.checkpoint_sha256??null};
  const start=performance.now();
  if(stagedAudience&&j.action==="life_action_decide"){
   try{checkAudienceAction(input.args,cardOf(state));}
   catch{return {...queued,status:"pending",notice:"This pending action could not be verified. No new action was taken. Check status and explicitly cancel if needed."};}
  }
  const output=await executeNative(input);
  const engine_ms=Math.round(performance.now()-start);
  requireTrue(output.job_id===id&&output.base_revision===j.base_revision,"Hosted engine identity mismatch");
  if(output.refused===true){
   await releasePending(db,owner,id,j.base_revision,state?.checkpoint_sha256??"",epoch);
   return {status:"refused",job_id:id,base_revision:j.base_revision,notice:"Decision refused. No change committed. Refresh your choices."};
  }
  const receipt=await commitTrusted(db,owner,output,epoch);
  return {...receipt,engine_ms};
 }catch(e){
  const j=await getJob(db,owner,id),state=await getState(db,owner);
  if(j?.status==="completed")return completedSnapshot(j,state);
  if(!j||j.status!=="pending"||(state?.revision??0)!==j.base_revision)throw Error("Reservation changed. Read the current life before acting.");
  console.warn("Hosted engine could not commit a queued decision",e instanceof Error?e.name:"Error");
  return {...queued,status:"pending",notice:"The hosted engine did not finish. Your decision remains queued. Use retry_pending to retry that exact decision; do not assume time advanced."};
 }
}
async function callTool(db,owner,name,a){
 requireTrue(obj(a),"Arguments must be an object");
 const before=await readEpoch(db,owner);
 let epoch=before,args=a,admitted=false;
 if(name==='recorded_event_evidence'){requireTrue(Object.hasOwn(a,'epoch')&&epochOK(a.epoch)&&before===a.epoch,'Stale evidence world generation; refresh the saved life.');const {epoch:supplied,...rest}=a;args=rest;}
 if(mutations.has(name)){
  requireTrue(Object.hasOwn(a,"epoch"),"Missing world generation. Refresh and explicitly choose again.");
  const {epoch:supplied,...rest}=a;args=rest;
  requireTrue(epochOK(supplied)&&before===supplied,"Stale world generation. Refresh and explicitly choose again.");
  if(before===INITIAL_EPOCH){
   requireTrue(name==="start_life","Start a life first");
   validateAction(name,args,{stage:"start",revision:0});
   await admitPlayer(db,owner);await allowPilotRequest(db,owner);admitted=true;
   epoch=await claimEpoch(db,owner,before);
  }
 }
 const started=performance.now();
 const result=await callToolWithinEpoch(db,owner,name,args,epoch,admitted);
 // A pending reservation blocks new decisions, including promise acknowledgments.
 if(result.pending&&Array.isArray(result.due_promises))delete result.due_promises;
 if(result.status==="completed"&&result.card?.moment_receipt?.phase==="completed"&&
    (name==="living_moment_decide"||name==="retry_pending")){
  result.promise_review="An outing alone does not keep a promise. Read living_moment_status and review any matching acknowledgment separately before advancing.";
 }
 if(stagedAudience&&name==="show_life_card")result.portable_import={available:false,note:importNotice};
 presentAspirations(result);
 const record=result.card??result;
 if(Number.isInteger(record.year)&&Number.isInteger(record.age)&&
    (record.story??record.recap??"").startsWith("Year "+(record.year-1)+".")){
  result.story_period="Now "+record.year+", age "+record.age+". The following recap describes "+(record.year-1)+".";
 }
 if(result.status==="completed"&&result.revision===args.revision+1){
  result.before_revision=args.revision;
  result.after_revision=result.revision;
  result.worker_elapsed_ms=Math.round(performance.now()-started);
 }
 await checkEpoch(db,owner,epoch);
 return withEpoch(stagedAudience?audienceView(result):result,epoch);
}
// Only format the detached response after validation and storage, never the checkpoint or export.
function presentAspirations(result){
 const card=result.card??result;
 for(const key of ["story","recap"]){
  if(typeof card[key]==="string"&&card[key].startsWith("Year ")){
   // Reserved headline formatting only. Evidence is checked by event index in the journal.
   card[key]=card[key].replaceAll("Milestone: ","Aspiration label (check personal evidence): ")
    .replaceAll("Achieved: ","Aspiration award (check personal evidence): ");
  }
 }
 const rows=card.year_summary?.events??result.events;
 if(!Array.isArray(rows))return;
 for(const row of rows){
  if(row.origin==="agent:aspirations"&&!row.aspiration_review)
   row.aspiration_notice="Recorded aspiration label. The game counts tags across world history. Check separate personal evidence before describing an accomplishment.";
 }
}

async function callToolWithinEpoch(db,owner,name,a,epoch,admitted){
 if(name==="cancel_pending"){
  requireTrue(keys(a,["job_id","base_revision","confirmed"])&&a.confirmed===true&&ID.test(a.job_id)&&typeof a.job_id==="string"&&int(a.base_revision,0,999),"Confirm the exact pending decision");
  const state=await getState(db,owner);
  await releasePending(db,owner,a.job_id,a.base_revision,state?.checkpoint_sha256??"",epoch);
  return {status:"cancelled",job_id:a.job_id,base_revision:a.base_revision};
 }
 requireTrue(obj(a),"Arguments must be an object");
 if(["ambient_status","configure_ambient","collect_ambient"].includes(name)){
  const read=name==="ambient_status";
  requireTrue(read?keys(a,["after"],[])&&(a.after===undefined||int(a.after,0,1000000)):
    name==="configure_ambient"?keys(a,["revision","mode"])&&int(a.revision,1,999)&&["enable","pause"].includes(a.mode):
    keys(a,["revision"])&&int(a.revision,1,999),"Invalid ambient arguments");
  const state=await getState(db,owner);
  if(!state){requireTrue(read,"Start a life first");return {revision:0,enabled:false,cursor:0,moments:[]};}
  await admitPlayer(db,owner);await allowPilotRequest(db,owner);
  if(!read)checkRevision(a.revision,state.revision);
  const status=await inspectNative(state.checkpoint,null,"","ambient_status",-1,{after:a.after??0});
  if(read)return status;
  requireTrue(a.revision===state.revision&&cardOf(state).stage==="playing","Stale or unavailable ambient decision");
  requireTrue(!(await pending(db,owner)),"Resolve existing pending action");
  const mode=name==="configure_ambient"?a.mode:"collect";
  const now=Math.floor(Date.now()/1000);
  requireTrue(int(now,0,4102444800)&&(status.last_clock===null||now>=status.last_clock),"Authoritative clock unavailable");
  if(mode==="enable"&&status.enabled||mode==="pause"&&!status.enabled||mode==="collect"&&(!status.enabled||now<status.next_due))
   return {status:"no_change",revision:state.revision,ambient:status};
  return enqueueAndRun(db,owner,"ambient_transition",{revision:a.revision,mode,authoritative_now:now},epoch);
 }

 if(conversationTools.has(name)){
  if(name==="npc_agency_status")requireTrue(keys(a,["target_id"],[])&&(a.target_id===undefined||validText(a.target_id,128)),"Invalid NPC agency query");
  if(name==='recorded_event_evidence')requireTrue(keys(a,evidenceKeys,evidenceRequired)&&int(a.revision,1,1000)&&validText(a.protagonist_id)&&int(a.event_index,0,20000)&&int(a.event_year,1800,5000)&&(!Object.hasOwn(a,'expected_title')||validText(a.expected_title,120))&&(!Object.hasOwn(a,'actor_id')||validText(a.actor_id))&&(!Object.hasOwn(a,'participant_id')||validText(a.participant_id)),'Invalid evidence query');
  if(name==="life_action_catalog")requireTrue(keys(a,[]),"Unexpected action catalog arguments");
  if(name==="travel_preferences")requireTrue(keys(a,travelKeys)&&travelArgs(a),"Invalid travel preference query");
  if(name==="preview_life_action")requireTrue(keys(a,agencyKeys)&&agencyArgs(a),"This activity preview request is invalid. Refresh your saved life and open Choose what to do today (life_action_catalog). Check the available actions and their required details before previewing again. For an outing with a known contact, use preview_living_moment separately. No invitation was sent and nothing changed.");
  if(name==="living_moment_status")requireTrue(keys(a,[]),"Unexpected outing status arguments");
  if(name==="preview_living_moment")requireTrue(keys(a,momentKeys)&&momentArgs(a),"Invalid outing preview");
  if(name==="relationship_journey_status")requireTrue(keys(a,[]),"Unexpected relationship journey arguments");
  if(name==="preview_relationship_journey")requireTrue(keys(a,journeyKeys)&&journeyArgs(a),"Invalid relationship journey preview");
  if(name==="shared_ambition_status")requireTrue(keys(a,[]),"Unexpected shared goal arguments");
  if(name==="preview_shared_ambition")requireTrue(keys(a,goalKeys,goalRequired)&&goalArgs(a),"Invalid shared goal preview");
  const bounded=(v,n)=>typeof v==="string"&&v.length<=n;
  if(name==="voice_plan")requireTrue(keys(a,["plan_id","target_id","focus","objective","constraint","contact_name"],[])&&(a.plan_id===undefined||bounded(a.plan_id,80))&&(a.target_id===undefined||bounded(a.target_id,200))&&(a.focus===undefined||["","career","finances","health","relationships","education","skills","family"].includes(a.focus))&&(a.objective===undefined||["","home_savings","career","wellbeing","education","skills","family","relationship","dating","shared_home"].includes(a.objective))&&(a.constraint===undefined||["","protect_stress","protect_savings"].includes(a.constraint))&&(a.contact_name===undefined||bounded(a.contact_name,160)),"Invalid voice plan query");
  if(name==="inspect_contact")requireTrue(keys(a,["target_id","topic","memory_year"],["target_id"])&&validText(a.target_id)&&(a.topic===undefined||bounded(a.topic,200))&&(a.memory_year===undefined||int(a.memory_year,1800,5000)),"Invalid contact query");
  if(name==="life_recap")requireTrue(keys(a,["cursor","opt_in"],["opt_in"])&&typeof a.opt_in==="boolean"&&(a.cursor===undefined||bounded(a.cursor,100)),"Invalid recap query");
  if(name==="life_journal")requireTrue(keys(a,["cursor","limit"],[])&&(a.cursor===undefined||bounded(a.cursor,100))&&(a.limit===undefined||int(a.limit,1,12)),"Invalid journal query");
  const state=await getState(db,owner);
  if(!state){if(["inspect_contact","preview_shared_ambition","preview_relationship_journey","recorded_event_evidence","preview_living_moment","travel_preferences","preview_life_action"].includes(name))throw Error("Start a life first");return {stage:"start",revision:0,events:[],choices:[]};}
  await admitPlayer(db,owner);await allowPilotRequest(db,owner);
  const j=await pending(db,owner);
  // Pending work must never be translated into another offered action.
  if(j&&["voice_plan","inspect_contact","preview_shared_ambition","preview_relationship_journey","preview_living_moment","preview_life_action"].includes(name))return {stage:"pending",revision:state.revision,choices:[],pending:publicJob(j),notice:"Read the committed life or retry the pending decision; no new choice is available."};
  if(j&&name==="life_action_catalog")return {stage:"pending",revision:state.revision,kinds:[],pending:publicJob(j)};
  if(stagedAudience&&name==="preview_life_action")checkAudienceAction(a,cardOf(state));
  const projection=await inspectNative(state.checkpoint,null,"",name,-1,a);
  if(stagedAudience&&name==="life_action_catalog")audienceCatalog(projection,cardOf(state).age);
  if(stagedAudience&&name==="preview_life_action"&&projection.read_only)projection.simulation_notice=fictionalTerms;
  return j&&["shared_ambition_status","relationship_journey_status","npc_agency_status","living_moment_status","life_action_catalog"].includes(name)?{...projection,choices:[],can_enable:false,...(projection.life_thread?{life_thread:{...projection.life_thread,next_reads:[],next_question:"A decision is pending; review the committed record."}}:{}),pending:publicJob(j)}:projection;
 }
 // Pilot bounds cover all actual engine execution and heavy model reads.
 // A signed-in visitor merely reading an empty card doesn't reserve a seat.
 if(actionNames.has(name)||name==="retry_pending"||["relationship_contacts","relationship_scene","family_tree","world_updates","year_plan"].includes(name)){
  const state=await getState(db,owner);
  if(actionNames.has(name))validateAction(name,a,cardOf(state));
  if(state||name==="start_life"||(name==="retry_pending"&&await pending(db,owner))){
   if(!admitted){await admitPlayer(db,owner);await allowPilotRequest(db,owner);}
  }else if(name==="relationship_contacts")return {revision:0,contacts:[]};
  else if(name==="family_tree")return {revision:0,nodes:[],edges:[]};
  else if(name==="world_updates")return {revision:0,cursor:-1,events:[],has_more:false};
  else if(name==="year_plan")return {stage:"start",revision:0,choices:[]};
  else if(name==="relationship_scene")throw Error("Start a life first");
  if(name==="play_planned_year"){
   // Reuse the admitted snapshot for this read only. Enqueue re-reads and
   // checks epoch, revision, checkpoint and job before reserving a write.
   const start=performance.now();
   const plan=await inspectNative(state.checkpoint,null,"","plan");
   const plan_check_ms=Math.round(performance.now()-start);
   requireTrue(plan.revision===a.revision&&plan.choices.some(c=>c.id===a.plan_id),"That plan is not among the current offers. This request was not queued. Refresh your saved life and open Choose a plan for the next year (year_plan). Confirm only a plan you explicitly choose at the displayed revision.");
   const result=await enqueueAndRun(db,owner,name,a,epoch);
   return {...result,plan_check_ms};
  }
 }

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
  const cp=JSON.parse(await archiveBytes(state.checkpoint)),active=JSON.parse(cp.active),world=active.world,log=world.event_log;
  const base=a.year===undefined?Math.max(0,log.length-256):0,events=[],person=(a.person??"").trim().toLocaleLowerCase("en");
  const offsets=a.year!==undefined&&state.checkpoint.startsWith('{"archive":"aw-pages-1",')?
    JSON.parse(state.checkpoint).years[String(a.year)]??[]:null;
  let searched=0;
  for(let pos=(offsets??log).length-1;pos>=base&&events.length<6;pos--){
   searched++;
   const i=offsets?offsets[pos]:pos;
   const e=log[i];if(a.year!==undefined&&a.year!==e.year)continue;
   const actor=typeof e.actor_id==="string"&&Object.hasOwn(world.characters,e.actor_id)?e.actor_id:null;
   const participants=[...new Set(e.involved.filter(id=>Object.hasOwn(world.characters,id)))];
   const searchable=stagedAudience?audienceText("description",e.description):e.description;
   if(person&&!searchable.toLocaleLowerCase("en").includes(person)&&![...participants,actor].some(id=>id!==null&&world.characters[id]?.name.toLocaleLowerCase("en").includes(person)))continue;
   const cause=Number.isSafeInteger(e.cause_id)&&e.cause_id>=0&&e.cause_id<i?log[e.cause_id]:null;
   events.push({event_index:i,year:e.year,title:e.title,description:e.description,origin:e.origin,actor_id:actor,recorded_participant_ids:participants,cause:cause?{event_index:e.cause_id,year:cause.year,title:cause.title}:null});
  }
  return {time_resolution:"year",year:world.current_year,revision:state.revision,events,
   searched_recent_events:searched,earlier_events_unchecked:searched<(offsets??log).length,
   history_note:"Newest matches only. Earlier records may be unchecked. Use life_journal pages at this revision for a fuller review. Do not infer unfinished plans from missing events."};
 }
 if(name==="family_tree"||name==="world_updates"){
  requireTrue(name==="family_tree"?keys(a,[]):keys(a,["after"],[])&&(a.after===undefined||int(a.after,-1,20000)),"Invalid read arguments");
  const state=await getState(db,owner);return inspectNative(state?.checkpoint??null,null,"",name==="family_tree"?"family":"updates",a.after??-1);
 }
 if(name==="year_plan"){
  requireTrue(keys(a,[]),"Unexpected arguments");const state=await getState(db,owner),j=await pending(db,owner);
  const plan=await inspectNative(state?.checkpoint??null,null,"","plan");
  if(j){plan.choices=[];if(plan.guide){plan.guide.recommended_choice_ids=[];plan.guide.all_choices_available=false;plan.guide.note="Your existing decision is pending. Retry it or read the current life before choosing another year.";}plan.pending=publicJob(j);}
  return plan;
 }
 if(name==="relationship_contacts"){
  requireTrue(keys(a,[]),"Unexpected arguments");const state=await getState(db,owner);return inspectNative(state?.checkpoint??null);
 }
 if(name==="relationship_scene"){
  requireTrue(keys(a,["target_id","topic"],["target_id"])&&validText(a.target_id)&&(a.topic===undefined||(typeof a.topic==="string"&&a.topic.length<=200)),"Invalid relationship query");
  const state=await getState(db,owner);
  const job=await pending(db,owner);
  if(job)return {stage:"pending",revision:state?.revision??0,choices:[],pending:publicJob(job)};
  const scene=await inspectNative(state?.checkpoint??null,a.target_id,a.topic??"");
  if(stagedAudience&&!(cardOf(state).age>=18)){
   for(const k of ["social_blocker","date_blocker","proposal_blocker","invitation_blocker"])delete scene[k];
  }
  return scene;
 }
 if(name==="relationship_interact"){
  const state=await getState(db,owner);const card=cardOf(state);validateAction(name,a,card);
  const scene=await inspectNative(state?.checkpoint??null,a.target_id);
  requireTrue(scene.revision===a.revision&&scene.choices.some(c=>c.id===a.action&&c.evidence===a.evidence),"Relationship choice not offered");
  return enqueueAndRun(db,owner,name,a,epoch);
 }
 if(name==="chronicle_summary"||name==="render_chronicle"){
  requireTrue(keys(a,["view"],[])&&(a.view===undefined||chronicleViews.includes(a.view)),"Invalid Chronicle view");
  const state=await getState(db,owner);
  const view=a.view??"life";
  if(!state)return {format:"aetherweave-chronicle-v1",view,fictional:true,read_only:true,revision:0,stage:"start"};
  await admitPlayer(db,owner);await allowPilotRequest(db,owner);
  const result=await inspectNative(state.checkpoint,null,"","chronicle_summary",-1,{view});
  requireTrue(result?.format==="aetherweave-chronicle-v1"&&result.revision===state.revision,"Chronicle read refused. Refresh the committed life; no decision was queued.");
  return result;
 }
 if(name==="show_life_card"||name==="open_dashboard"){requireTrue(keys(a,[]),"Unexpected arguments");return readCard(db,owner);}
 if(actionNames.has(name))return enqueueAndRun(db,owner,name,a,epoch);
 if(name==="poll_turn"){requireTrue(keys(a,["job_id"])&&ID.test(a.job_id),"Invalid job ID");const j=await getJob(db,owner,a.job_id);requireTrue(j,"Job not found");return {job:publicJob(j),card:cardOf(await getState(db,owner))};}
 if(name==="retry_pending"){requireTrue(keys(a,["job_id"])&&ID.test(a.job_id),"Invalid job ID");const j=await getJob(db,owner,a.job_id);requireTrue(j?.status==="pending","No pending job for this player");
  const queued={status:"pending",job_id:j.job_id,base_revision:j.base_revision,card:cardOf(await getState(db,owner))};
  const result=await runQueued(db,owner,j.job_id,queued,epoch);
  if(result.status!=="completed")return result;
  requireTrue(result.job_id===j.job_id&&result.revision===j.base_revision+1,"Retry receipt mismatch. Read the current life.");
  return {...result,before_revision:j.base_revision,after_revision:result.revision};
 }
 throw new Error("This action is not supported here. Nothing was queued by this request. Refresh your saved life. For activities, open Choose what to do today (life_action_catalog). For yearly plans, read year_plan. Never substitute another action.");
}
// Browser-only backup transfer: no raw checkpoint or import through MCP.
async function exportSave(db,owner,a,epoch){
 await checkEpoch(db,owner,epoch);
 requireTrue(keys(a,["revision"])&&int(a.revision,1,1000),"Invalid save revision");
 // One SQL statement observes the exact committed revision and excludes pending work.
 const state=await db.prepare("SELECT revision,checkpoint,checkpoint_sha256 FROM players WHERE owner=? AND revision=? AND NOT EXISTS(SELECT 1 FROM jobs WHERE owner=? AND status='pending') AND EXISTS(SELECT 1 FROM owner_incarnations WHERE owner=? AND epoch=?)").bind(owner,a.revision,owner,owner,epoch).first();
 requireTrue(state,"No matching committed revision or a decision is pending");
 requireTrue(enc.encode(state.checkpoint).length<=MAX_CHECKPOINT&&ID.test(state.checkpoint_sha256)&&await hash(state.checkpoint)===state.checkpoint_sha256,"Stored save failed integrity validation");
 const result={format:"aetherweave-save",version:1,revision:state.revision,checkpoint:state.checkpoint,checkpoint_sha256:state.checkpoint_sha256};
 requireTrue(enc.encode(JSON.stringify(result)).length<=MAX_REQUEST,"Save exceeds portable transfer limit");
 return result;
}
async function importSave(db,owner,a,epoch){
 requireTrue(!stagedAudience,importNotice);
 await checkEpoch(db,owner,epoch);
 requireTrue(keys(a,["format","version","revision","checkpoint","checkpoint_sha256"])&&a.format==="aetherweave-save"&&a.version===1&&int(a.revision,1,1000)&&validText(a.checkpoint,MAX_CHECKPOINT)&&enc.encode(a.checkpoint).length<=MAX_CHECKPOINT&&typeof a.checkpoint_sha256==="string"&&ID.test(a.checkpoint_sha256),"Invalid portable save envelope");
 requireTrue(!(await getState(db,owner))&&!(await pending(db,owner)),"Restore requires a fresh empty player");
 requireTrue(await hash(a.checkpoint)===a.checkpoint_sha256,"Portable save checksum mismatch");
 await admitPlayer(db,owner);await allowPilotRequest(db,owner);
 let card;
 try{card=await validatePortable(a.checkpoint,a.revision);validateCard(card,a.revision);}
 catch{throw new Error("Portable save state is unsupported or invalid");}
 epoch=await claimEpoch(db,owner,epoch);
 // Atomic insertion races safely against both start_life and another restore.
 // Any historical job disqualifies a player from import, not only pending jobs.
 const r=await db.prepare("INSERT OR IGNORE INTO players(owner,revision,card_json,checkpoint,checkpoint_sha256,last_job) SELECT ?,?,?,?,?,? WHERE NOT EXISTS(SELECT 1 FROM players WHERE owner=?) AND NOT EXISTS(SELECT 1 FROM jobs WHERE owner=?) AND EXISTS(SELECT 1 FROM owner_incarnations WHERE owner=? AND epoch=?)").bind(owner,a.revision,JSON.stringify(card),a.checkpoint,a.checkpoint_sha256,"import:"+a.checkpoint_sha256,owner,owner,owner,epoch).run();
 requireTrue(r.meta.changes===1,"Restore requires a fresh empty player; another decision may have won");
 return withEpoch({status:"restored",revision:a.revision,card,checkpoint_sha256:a.checkpoint_sha256},epoch);
}
async function renewSave(db,owner,a,epoch){
 requireTrue(keys(a,["revision","confirmation"])&&a.revision===1000&&a.confirmation==="RENEW","Explicit renewal required");
 await checkEpoch(db,owner,epoch);
 await admitPlayer(db,owner);await allowPilotRequest(db,owner);
 const s=await getState(db,owner);
 requireTrue(s?.revision===1000&&await hash(s.checkpoint)===s.checkpoint_sha256,"Stale or corrupt save");
 await validatePortable(s.checkpoint,1000);
 const cp=await archiveBytes(s.checkpoint,true);
 const revision=JSON.parse(JSON.parse(await archiveBytes(cp)).active).revision;
 const card=await validatePortable(cp,revision),digest=await hash(cp),fresh=nextEpoch();
 validateCard(card,revision);await checkSnapshot(cp,card);
 requireTrue(enc.encode(JSON.stringify({format:"aetherweave-save",version:1,revision,checkpoint:cp,checkpoint_sha256:digest})).length<=MAX_REQUEST,"Backup limit");
 const rotate=db.prepare("UPDATE owner_incarnations SET epoch=? WHERE owner=? AND epoch=? AND EXISTS(SELECT 1 FROM players WHERE owner=? AND revision=1000 AND checkpoint_sha256=? AND last_job=?) AND NOT EXISTS(SELECT 1 FROM jobs WHERE owner=? AND status='pending')").bind(fresh,owner,epoch,owner,s.checkpoint_sha256,s.last_job,owner);
 const gate=" WHERE owner=? AND EXISTS(SELECT 1 FROM owner_incarnations WHERE owner=? AND epoch=?)";
 const done=await db.batch([rotate,db.prepare("DELETE FROM jobs"+gate).bind(owner,owner,fresh),
  db.prepare("UPDATE players SET revision=?,card_json=?,checkpoint=?,checkpoint_sha256=?,last_job=?"+gate).bind(revision,JSON.stringify(card),cp,digest,"renew:"+s.checkpoint_sha256,owner,owner,fresh)]);
 requireTrue(done[0].meta.changes===1&&done[2].meta.changes===1,"Renewal lost race");
 return withEpoch({status:"renewed",revision,card},fresh);
}
async function eraseSave(db,owner,a,epoch){
 await checkEpoch(db,owner,epoch);
 requireTrue(keys(a,["revision","confirmation"])&&int(a.revision,1,1000)&&a.confirmation==="ERASE MY WORLD","Explicit typed confirmation and current revision required");
 // All deletes have the same owner/revision/no-pending predicate and are
 // atomically executed. Never delete on a stale confirmation or pending job.
 const gate="EXISTS(SELECT 1 FROM players WHERE owner=? AND revision=?) AND NOT EXISTS(SELECT 1 FROM jobs WHERE owner=? AND status='pending')";
 const fresh=nextEpoch();
 const rotate=db.prepare("UPDATE owner_incarnations SET epoch=? WHERE owner=? AND epoch=? AND "+gate).bind(fresh,owner,epoch,owner,a.revision,owner);
 const statements=["pilot_rate","pilot_accounts","jobs","players"].map(table=>db.prepare("DELETE FROM "+table+" WHERE owner=? AND "+gate+" AND EXISTS(SELECT 1 FROM owner_incarnations WHERE owner=? AND epoch=?)").bind(owner,owner,a.revision,owner,owner,fresh));
 const result=await db.batch([rotate,...statements]);
 requireTrue(result[0].meta.changes===1&&result[4].meta.changes===1,"Save not erased: refresh the current card or finish the pending decision");
 return withEpoch({status:"erased",revision:0,card:{stage:"start",revision:0}},fresh);
}
// Portable request envelopes are flat objects of strings and integers.
// Parse each token once and reject ambiguous duplicate keys (including escapes).
function flatSaveJSON(raw){
 let i=0;const fields=Object.create(null);
 const ws=()=>{while(i<raw.length&&" \t\n\r".includes(raw[i]))i++;};
 const requireChar=c=>{ws();requireTrue(raw[i]===c,"Invalid portable request JSON");i++;};
 const string=()=>{ws();const start=i;requireTrue(raw[i++]==='"',"Invalid portable request JSON");
  while(i<raw.length){const c=raw[i++];if(c==="\\")i++;else if(c==='"')return JSON.parse(raw.slice(start,i));}
  throw new Error("Invalid portable request JSON");
 };
 requireChar("{");ws();
 if(raw[i]!=="}")for(let count=0;count<5;count++){
  const key=string();requireTrue(!Object.hasOwn(fields,key),"Duplicate portable request key");requireChar(":");ws();
  if(raw[i]==='"')fields[key]=string();
  else{const start=i;while(i<raw.length&&"-0123456789".includes(raw[i]))i++;requireTrue(i>start,"Invalid portable request value");fields[key]=JSON.parse(raw.slice(start,i));}
  ws();if(raw[i]==="}")break;requireTrue(count<4,"Too many portable request fields");requireChar(",");
 }
 requireChar("}");ws();requireTrue(i===raw.length,"Invalid portable request JSON");
 return fields;
}
async function boundedJSON(request,portable=false){
 const length=request.headers.get("content-length");if(length!==null)requireTrue(/^\d+$/.test(length)&&Number(length)<=MAX_REQUEST,"Request too large");
 const reader=request.body?.getReader();requireTrue(reader,"Body required");let chunks=[],n=0;
 for(;;){const x=await reader.read();if(x.done)break;n+=x.value.byteLength;if(n>MAX_REQUEST){await reader.cancel();throw new Error("Request too large");}chunks.push(x.value);}
 const bytes=new Uint8Array(n);let p=0;for(const x of chunks){bytes.set(x,p);p+=x.length;}
 const raw=new TextDecoder("utf-8",{fatal:true}).decode(bytes);return portable?flatSaveJSON(raw):JSON.parse(raw);
}
// Only conversational MCP presentation changes; no authoritative card, receipt,
 // recovery record, or browser compatibility payload is modified.
const conversationCardTools=new Set(["show_life_card","open_dashboard","start_life","new_life","resume_life","play_one_year","play_planned_year","continue_as_heir","choose_legacy","answer_family_offer","relationship_interact","shared_ambition_propose","shared_ambition_decide","relationship_journey_decide","npc_agency_enable","living_moment_decide","life_action_decide","retry_pending","poll_turn","configure_ambient","collect_ambient"]);
// Only project guidance on the MCP response. Stored cards and Site actions stay canonical.
function reviewGuidance(name,result){
 const instruction="Read-only chat. Compare options here. To act, open the same signed-in Site, check the life and current revision, and confirm only the exact choice you want there. A preview leaves your save unchanged.";
 const out={...result,mcp_write_policy:"browser_review_only",review_instruction:instruction};
 if(result.pending||result.status==="pending"){
  out.review_instruction="A decision is pending. Check its status on the same signed-in Site before doing anything else. Do not submit another action.";
  if(result.notice)out.notice=out.review_instruction;
  if(result.guide?.note)out.guide={...result.guide,note:out.review_instruction};
 }
 const guide=result.card?.next_year??result.next_year;
 if(guide?.mode==="contextual"){
  const next_year={mode:"contextual",shortlist_tool:"voice_plan",all_plans_tool:"year_plan",
   instruction:"Read voice_plan or year_plan for actual offers and life_action_catalog for activities today. "+instruction};
  if(result.card)out.card={...result.card,next_year};
  else out.next_year=next_year;
 }
 if(result.commit_instruction)out.commit_instruction=out.review_instruction;
 if(name==="life_action_catalog"&&Array.isArray(result.existing_routes)){
  out.existing_routes=result.existing_routes.map(({intent,preview})=>({intent,preview}));
  out.instruction=out.review_instruction+" Explain missing mechanics and never substitute an action.";
 }
 return out;
}
function conversationResult(name,result){
 const next_year={mode:"contextual",shortlist_tool:"voice_plan",all_plans_tool:"year_plan",commit_tool:"play_planned_year",instruction:"Do not offer classic categories as the next-year menu. Call voice_plan for contextual suggestions (goal objective and constraint, or focus/contact), year_plan for all actual offers. For specific within-year actions call life_action_catalog first; never advance the year merely because a player asks to do something ordinary. Commit only an explicitly selected exact plan and revision."};
 if(name==="recap_life"&&result.stage==="playing")return {...result,options:[],next_year:result.pending||result.revision>=1000?{mode:"blocked",instruction:"Resolve the pending decision or capacity limit first."}:next_year};
 if(conversationCardTools.has(name)&&result.card?.stage==="playing")return {...result,card:{...result.card,choices:[],next_year:result.pending||result.status==="pending"||result.card.revision>=1000?{mode:"blocked",instruction:"Resolve the pending decision or capacity limit first."}:next_year}};
 return result;
}
// Only reuse a confirmed card if it is still the current committed job.
// Never substitute another decision's outcome for the requested receipt.
async function browserResult(db,owner,body){
 const result=await callTool(db,owner,body.name,body.args);
 if(result.status!=="completed"||!result.card)return result;
 const state=await getState(db,owner);
 const job=await pending(db,owner);
 await checkEpoch(db,owner,result.epoch);
 if(!job&&state?.last_job===result.job_id&&state.revision===result.revision&&
    state.checkpoint_sha256===result.checkpoint_sha256){
  return {...result,capacity:checkpointCapacity(state),pending:null};
 }
 return result;
}
export {callTool,tools};
export default {async fetch(request,env){
 const u=new URL(request.url);
 if(u.pathname==="/build-info"&&request.method==="GET")return json(publicBuildInfo??{status:"unbuilt"},publicBuildInfo?200:503);
 if(u.pathname==="/"&&request.method==="GET")return new Response(page,{headers:{"Content-Type":"text/html; charset=utf-8","Cache-Control":"no-store","Content-Security-Policy":"default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"}});
 if(u.pathname==="/game.js"&&request.method==="GET")return new Response(script,{headers:{"Content-Type":"text/javascript; charset=utf-8","Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}});
 if((u.pathname==="/save/renew"||u.pathname==="/save/export"||u.pathname==="/save/import"||u.pathname==="/save/erase")&&request.method==="POST"){
  const owner=request.headers.get("oai-authenticated-user-id");
  if(!validText(owner,256)||owner.startsWith("fixture:"))return json({ok:false,error:"Authentication required"},401);
  if(request.headers.get("origin")!==u.origin||!/^application\/json(?:;|$)/i.test(request.headers.get("content-type")??""))return json({ok:false,error:"Same-origin JSON request required"},403);
  // No body parsing, admission, rate accounting, epoch claim or database access.
  if(stagedAudience&&u.pathname==="/save/import"){
   return json({ok:false,code:"PORTABLE_IMPORT_DISABLED",error:importNotice},403);
  }
  try{const body=await boundedJSON(request,true);const epoch=request.headers.get("x-aetherweave-epoch");requireTrue(epochOK(epoch),"Missing world generation. Refresh and explicitly choose again.");const result=u.pathname==="/save/renew"?await renewSave(env.DB,owner,body,epoch):u.pathname==="/save/export"?await exportSave(env.DB,owner,body,epoch):u.pathname==="/save/import"?await importSave(env.DB,owner,body,epoch):await eraseSave(env.DB,owner,body,epoch);if(result.card)presentAspirations(result);return json({ok:true,result:stagedAudience&&u.pathname!=="/save/export"?audienceView(result):result});}
  catch(e){return json({ok:false,error:e instanceof Error?e.message:"Request refused"},400);}
 }
 if(u.pathname==="/play"&&request.method==="POST"){
  const owner=request.headers.get("oai-authenticated-user-id");
  if(!validText(owner,256)||owner.startsWith("fixture:"))return json({ok:false,error:"Authentication required"},401);
  if(request.headers.get("origin")!==u.origin||!/^application\/json(?:;|$)/i.test(request.headers.get("content-type")??""))return json({ok:false,error:"Same-origin JSON request required"},403);
  try{const body=await boundedJSON(request);requireTrue(keys(body,["name","args"])&&validText(body.name),"Invalid request");return json({ok:true,result:await browserResult(env.DB,owner,body)});}
  catch(e){if(e instanceof RevisionConflict)return json({ok:false,...e.details,error:e.message},409);return json({ok:false,error:e instanceof Error?e.message:"Request refused"},400);}
 }
 if(u.pathname!=="/mcp"||request.method!=="POST")return new Response("Not found",{status:404});
 let body;try{const reader=request.body?.getReader();requireTrue(reader,"Body required");let chunks=[],n=0;for(;;){const x=await reader.read();if(x.done)break;n+=x.value.byteLength;if(n>MAX_REQUEST){await reader.cancel();return json({error:"Request too large"},413);}chunks.push(x.value);}const bytes=new Uint8Array(n);let p=0;for(const x of chunks){bytes.set(x,p);p+=x.length;}body=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));requireTrue(obj(body)&&body.jsonrpc==="2.0","Invalid JSON RPC");}catch{return json({jsonrpc:"2.0",id:null,error:{code:-32700,message:"Invalid request"}},400);}
 const {id,method,params}=body;
 if(method==="server/discover")return json({jsonrpc:"2.0",id,result:{resultType:"complete",ttlMs:0,cacheScope:"private",supportedVersions:["2026-07-28"],capabilities:{tools:{},resources:{},extensions:{"io.modelcontextprotocol/ui":{}}}}});
 if(method==="tools/list")return json({jsonrpc:"2.0",id,result:{resultType:"complete",ttlMs:0,cacheScope:"private",tools:strictMcp(env)?tools.filter(t=>MCP_READ_ALLOWLIST.has(t.name)):tools}});
 if(method==="resources/list")return json({jsonrpc:"2.0",id,result:{resultType:"complete",ttlMs:0,cacheScope:"private",resources:[{uri:uiURI,name:"AetherWeave life dashboard",mimeType:"text/html;profile=mcp-app"},{uri:chronicleURI,name:"AetherWeave Living Chronicle",mimeType:"text/html;profile=mcp-app"}]}});
 if(method==="resources/read"){
  if(params?.uri!==uiURI&&params?.uri!==chronicleURI)return json({jsonrpc:"2.0",id,error:{code:-32602,message:"Unknown resource"}});
  return json({jsonrpc:"2.0",id,result:{resultType:"complete",ttlMs:0,cacheScope:"private",contents:[{uri:params.uri,mimeType:"text/html;profile=mcp-app",text:params.uri===uiURI?dashboard:chronicle,_meta:{ui:{csp:{connectDomains:[],resourceDomains:[]}}}}]}});
 }
 if(method!=="tools/call")return json({jsonrpc:"2.0",id,error:{code:-32601,message:"Unknown method"}});
 const owner=request.headers.get("oai-authenticated-user-id");if(!validText(owner,256)||owner.startsWith("fixture:"))return json({jsonrpc:"2.0",id,error:{code:-32001,message:"Authentication required"}},401);
 try{requireTrue(obj(params)&&validText(params.name),"Invalid tool request");if(stagedAudience&&["import_save","restore_save","save/import","/save/import"].includes(params.name))throw Error(importNotice);
  requireTrue(!strictMcp(env)||MCP_READ_ALLOWLIST.has(params.name),"Browser review required. This deployment blocks all MCP writes and unknown actions; no game operation was queued. Open the same signed-in Site in your browser, read the current life and choose the exact offered action.");let r=conversationResult(params.name,await callTool(env.DB,owner,params.name,params.arguments??{}));if(strictMcp(env))r=reviewGuidance(params.name,r);return json({jsonrpc:"2.0",id,result:{resultType:"complete",content:[{type:"text",text:JSON.stringify(r)}],structuredContent:r,isError:false}});}
 catch(e){return json({jsonrpc:"2.0",id,result:{resultType:"complete",...(e instanceof RevisionConflict?{structuredContent:e.details}:{}),content:[{type:"text",text: e instanceof Error ? e.message : "Bridge refused request"}],isError:true}});}
}};
