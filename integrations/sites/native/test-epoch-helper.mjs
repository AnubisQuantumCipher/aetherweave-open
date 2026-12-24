// Existing contract tests compare deterministic game projections, not transport epochs.
// This helper intentionally resolves the current epoch for operations in those tests;
// the dedicated test-epoch.mjs uses explicit cached tokens for stale replay controls.
const mutations=new Set(["start_life","play_one_year","new_life","resume_life","continue_as_heir","choose_legacy","answer_family_offer","retry_pending","relationship_interact","play_planned_year","configure_ambient","collect_ambient","cancel_pending","shared_ambition_propose","shared_ambition_decide","relationship_journey_decide","npc_agency_enable","living_moment_decide","life_action_decide"]);
export async function epochFor(mf,owner){
 if(!owner)return "initial";
 const r=await mf.dispatchFetch('http://localhost/mcp',{method:'POST',headers:{'Content-Type':'application/json','oai-authenticated-user-id':owner},body:JSON.stringify({jsonrpc:'2.0',id:0,method:'tools/call',params:{name:'show_life_card',arguments:{}}})});
 const x=await r.json();if(r.status!==200||x.result?.isError)throw Error("Epoch read failed: "+JSON.stringify(x));
 return x.result.structuredContent.epoch;
}
export async function epochArgs(mf,owner,name,args){
 return mutations.has(name)&&!Object.hasOwn(args,'epoch')?{...args,epoch:await epochFor(mf,owner)}:args;
}
export function omitEpoch(x){
 if(!x||typeof x!=='object')return x;
 const {epoch,...rest}=x;
 for(const key of ['card','pending'])if(rest[key]&&typeof rest[key]==='object')rest[key]=omitEpoch(rest[key]);
 return rest;
}
