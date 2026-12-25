// The Worker supplies fixed profile copy only, never a value from the request.
export function gamePage(importNotice){
 return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AetherWeave — Word Is Bond</title>
<style>
:root{color-scheme:dark;--bg:#101820;--panel:#182631;--fg:#edf3f7;--muted:#b7c8d7;--accent:#f3d68c;--line:#465866}
*{box-sizing:border-box}[hidden]{display:none!important}body{background:var(--bg);color:var(--fg);font:17px/1.55 system-ui;margin:0}
main{max-width:800px;margin:auto;padding:clamp(18px,5vw,36px)}h1{font-size:clamp(2.4rem,10vw,4.5rem);line-height:1.05;color:var(--accent);margin:.3em 0}h2{font-size:1.6rem;line-height:1.2;margin-top:0}
.section{border:1px solid var(--line);border-radius:16px;background:var(--panel);padding:clamp(16px,4vw,24px);margin:18px 0}p{overflow-wrap:anywhere}#story,#memories{white-space:pre-wrap}
a{color:#9bdcf3}button,input,.button{font:inherit;border-radius:10px;padding:10px 14px;border:1px solid #718596;min-height:46px}button,.button{color:#101820;background:var(--accent);font-weight:650;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;justify-content:center;text-align:center}button.secondary{background:#263a49;color:var(--fg)}button:disabled,input:disabled{opacity:.55;cursor:wait}input{width:100%;background:#111923;color:var(--fg)}button,a,input,summary{touch-action:manipulation}a:focus-visible,button:focus-visible,input:focus-visible,summary:focus-visible{outline:3px solid #9bdcf3;outline-offset:3px}
#choices,#navigation,#start-options{display:flex;flex-wrap:wrap;gap:10px}#choices>button{flex:1 1 210px}.plan-choice{flex:1 1 100%;padding:12px 0;border-bottom:1px solid var(--line)}.plan-choice p{margin:0 0 8px}#navigation>button{flex:1 1 140px}#status{min-height:1.6em;color:var(--accent);overflow-wrap:anywhere}small,.muted{color:var(--muted)}summary{cursor:pointer;min-height:44px;display:flex;align-items:center}details{padding:4px 0}footer{border-top:1px solid var(--line);padding-top:16px}#quick-guide{border-left:4px solid var(--accent);padding:14px 16px;background:#203542;border-radius:10px;margin:14px 0}#quick-guide h3{margin:0 0 8px;font-size:1.25rem}#quick-guide p{margin:0 0 10px}#guided-open,#start{width:100%}.plan-choice button{width:100%;text-align:left}.plan-choice h3{margin:0 0 5px;font-size:1rem}#choices>label{flex:1 1 100%}#guide-note{white-space:pre-wrap}.guide-toggle{width:100%}
</style></head>
<body><main><header><small>A CONVERSATIONAL LIFE SIMULATION · PLAYTEST</small><h1>AetherWeave</h1><p><strong>Word Is Bond.</strong> Speak to Dot. Review the proposed action. Confirm your choice. The world remembers.</p></header>
<noscript>This browser game needs JavaScript to load and save your fictional world.</noscript>
<section class="section" id="auth" hidden><h2>Begin, then come back anytime</h2><p>Sign in with ChatGPT. Your fictional game lives in this Site, and you can return to the same world on another device using the same account.</p><p><a class="button" href="/signin-with-chatgpt?return_to=/" target="_top">Sign in with ChatGPT</a></p><p class="muted">Voluntary playtest for adults 18+. No installation or payment is requested by this browser game.</p></section>
<section class="section" id="game" hidden><h2 id="name"></h2><section id="quick-guide" hidden aria-label="Guided next step"><h3 id="guide-title">Your next chapter</h3><p id="guide-note"></p><button id="guided-open">Guide my next year</button></section><p id="story"></p><section id="welcome" hidden><p>Create your own fictional life. Read and talk without advancing; choose when a year passes.</p>
<div id="start-options"><button id="start">Start my life</button></div><p class="muted">Fictional events may include illness, grief, crime and financial difficulty. This is entertainment, not advice. Play only when you want to.</p><details><summary>Advanced: choose a world seed</summary><label for="seed">World seed (0–999999)</label><input id="seed" type="number" min="0" max="999999" step="1" inputmode="numeric"><p><button class="secondary" id="start-seed">Start with this seed</button></p><small>The same starting seed can be used to replay an initial scenario. Your later decisions still matter.</small></details></section>
<div id="choices"></div><details id="checkpoint" hidden><summary>${importNotice?'My save · download only':'My save · backup and restore'}</summary><p class="muted">Save files contain fictional world and decision history. Keep them private. ${importNotice?importNotice+' Your download includes original history, even hidden labels. Erasure cannot be undone here.':'Use the same engine version to restore. Import works only when this account has no existing life. Erasing your game deletes its active and paused lives from this playtest; export a backup first if you want to keep them.'}</p><button id="export-save" class="secondary" hidden>Download my save</button><button id="renew-save" hidden>Renew exhausted revisions</button><div id="erase-save" hidden><label for="erase-confirm">Type ERASE MY WORLD to permanently erase this game from the active playtest</label><input id="erase-confirm" type="text" maxlength="20" autocomplete="off"><button id="erase" class="secondary">Erase my game</button></div>${importNotice?'':'<div id="import-save" hidden><label for="save-file">Restore a save file (up to 1.5 MB)</label><input id="save-file" type="file" accept=".json,application/json"><p><button id="restore" class="secondary">Restore selected file</button></p></div>'}</details><p id="save-note" class="muted" hidden></p><nav id="navigation" aria-label="Game sections" hidden><button id="refresh" class="secondary">My life</button><button id="contacts" class="secondary">Relationships</button><button id="family" class="secondary">Family tree</button><button id="goal" class="secondary">Shared home goal</button><button id="journey" class="secondary">Relationship journey</button><button id="agency" class="secondary">Their own lives</button><button id="plan" class="secondary">Plan the year</button><button id="journal" class="secondary">Life journal</button><button id="recap" class="secondary">Life briefing</button><button id="ambient" class="secondary">While you were away</button></nav></section>
<p id="status" role="status" aria-live="polite">Checking your saved world…</p><button class="secondary" id="retry-read" hidden>Refresh saved world</button>
<section class="section"><h2>Play in conversation, too</h2><p>If the AetherWeave plugin for this exact Site is connected in your ChatGPT account, open it and ask “Show my life” or speak to your Dot, where available. Both interfaces use the same Site-scoped save. If you do not have the plugin, you can still play here in your browser.</p><p class="muted">Sharing a Site does not itself share its plugin. Public plugin distribution is a separate approval process.</p></section>
<footer><h2 id="help">Help &amp; playtest information</h2><details><summary>How does my game save?</summary><p>Your next revision saves only after the game engine completes a decision. If something interrupts a turn, refresh your life before acting again. When a pending decision appears, retry that exact decision, not a new one. ${importNotice||"If available, use the checkpoint export/import controls to keep or restore a copy; never publish someone else's save."}</p></details>
<details><summary>Privacy</summary><p>The hosted browser game uses the authenticated ChatGPT identity supplied by the Site to keep each player's world separate. The game stores fictional world data and decision history in the Site database. Do not enter real personal or confidential information into your fictional life or chat. ChatGPT account and platform data are separately governed by OpenAI's <a href="https://openai.com/policies/privacy-policy/" target="_blank" rel="noopener noreferrer">Privacy Policy</a>.</p></details>
<details><summary>Playtest scope</summary><p>AetherWeave is experimental entertainment for adults, not a real person or a substitute for professional advice. You control when life advances. No real money, accounts, or relationships change because of a game decision. Availability and hosting limits depend on ChatGPT. No unlimited service or public plugin installation is promised by this playtest.</p></details>
<p><small>For developers: <a href="https://github.com/AnubisQuantumCipher/aetherweave-open" target="_blank" rel="noopener noreferrer">Source and issue tracker</a>. Never post saves, account identifiers or credentials in public issues.</small></p></footer>
</main><script src="/game.js" type="module"></script></body></html>`;
}

export const page = gamePage('');
export const script = `
const $=id=>document.getElementById(id);
let current=null,busy=false;
const mutations=new Set(["start_life","play_one_year","new_life","resume_life","continue_as_heir","choose_legacy","answer_family_offer","retry_pending","relationship_interact","play_planned_year","configure_ambient","collect_ambient","cancel_pending"]);
const goalNL=String.fromCharCode(10);
const goalWrites=new Set(['shared_ambition_propose','shared_ambition_decide']);
for(const n of goalWrites)mutations.add(n);
const journeyWrites=new Set(["relationship_journey_decide"]);mutations.add("npc_agency_enable");mutations.add("living_moment_decide");mutations.add("life_action_decide");for(const n of journeyWrites)mutations.add(n);
function goalCents(text){
 if(typeof text!=='string'||!/^[0-9]{1,11}([.][0-9]{1,2})?$/.test(text))throw Error('Use fictional dollars with up to two decimal places.');
 const [whole,fraction='']=text.split('.');const cents=BigInt(whole)*100n+BigInt(fraction.padEnd(2,'0'));
 if(cents>1000000000000n)throw Error('Amount exceeds game capacity.');return Number(cents);
}
function goalMoney(c){if(!Number.isSafeInteger(c)||c<0)return 'not measured';const s=String(c).padStart(3,'0');return '$'+s.slice(0,-2)+'.'+s.slice(-2);}
function goalTerms(t,name){if(!t)return 'No recorded terms.';return ['Your target '+goalMoney(t.protagonist_target_cents)+'; reserve '+goalMoney(t.protagonist_reserve_cents), (name??t.participant_id)+' target '+goalMoney(t.participant_target_cents)+'; reserve '+goalMoney(t.participant_reserve_cents),'Combined target '+goalMoney(t.combined_target_cents),'Review '+t.review_year+' · deadline '+t.deadline_year+' · version '+t.version,'Both must have zero debt. Individually owned fictional funds only.',t.guardrail==='protect_stress'?'Player guardrail: avoid higher stress; not guaranteed.':t.guardrail==='protect_savings'?'Player guardrail: avoid lower savings; not guaranteed.':'No player guardrail recorded.'].join(goalNL);}
function goalCapacity(c){if(!c)return '';return (c.archive_pages?'Archived in '+c.archive_pages+' pages. Expanded history and world use '+c.expanded_bytes+' of '+c.expanded_limit+' bytes. ':'')+'Finite save capacity: '+c.remaining_revision_writes+' revision writes remaining; raw checkpoint '+c.raw_checkpoint?.headroom_bytes+' bytes remaining; portable envelope '+c.portable_envelope?.headroom_bytes+' bytes remaining.'+(c.low_headroom?' Low capacity — download your committed save; these measurements do not guarantee future writes.':' No estimate of remaining years.');}
function goalStatusText(x){const g=x.goal;if(!g)return x.note??'No goal recorded. Start or choose an existing living adult contact.';const last=g.terms_history?.at(-1), r=x.current_readiness;
 return [x.life_thread?.spoken_summary,x.life_thread?.callback?'Recorded thread evidence #'+x.life_thread.callback.event_index:'',x.life_thread?.next_question,'Recorded status: '+g.status,goalTerms(last?.terms,x.participant_name),...(last?.consents??[]).map(c=>'Recorded '+c.actor_id+': '+c.decision+' ('+c.reason+') · evidence #'+c.event_index),r?'Current measured readiness: you '+goalMoney(r.protagonist_ready_cents)+'; contact '+goalMoney(r.participant_ready_cents)+'; combined '+goalMoney(r.combined_ready_cents)+'. Currently compliant: '+(r.currently_compliant?'yes':'no')+'.':'Current readiness unavailable.',x.review_due?'An agreed review is now due.':'',r?.basis??'',x.note??''].filter(Boolean).join(goalNL+goalNL);}
function goalPreviewText(x){return ['Read-only preview — not an agreement.',goalTerms(x.terms,x.participant_name),'Independent simulated response: '+x.response+' · '+String(x.reason??'').split('_').join(' '),x.counter?'Counteroffer (requires separate confirmation):'+goalNL+goalTerms(x.counter,x.participant_name):'',x.response==='refuse'?'No proposal can be committed from this preview.':'No year, money, or romance changes when recording this proposal.'].filter(Boolean).join(goalNL+goalNL);}
function goalArgs(t){return {target_id:t.participant_id,protagonist_target_cents:t.protagonist_target_cents,participant_target_cents:t.participant_target_cents,protagonist_reserve_cents:t.protagonist_reserve_cents,participant_reserve_cents:t.participant_reserve_cents,review_year:t.review_year,deadline_year:t.deadline_year,guardrail:t.guardrail??""};}
function goalForm(container,scene,submit){const fields={};for(const [key,label,value] of [ ['protagonist_target_cents','Your fictional savings target ($)','5000'],['participant_target_cents','Their fictional savings target ($)','3000'],['protagonist_reserve_cents','Your emergency reserve ($)','1000'],['participant_reserve_cents','Their emergency reserve ($)','0'],['review_year','Review year',String(scene.year+1)],['deadline_year','Deadline year',String(scene.year+3)] ]){const l=document.createElement('label'),i=document.createElement('input');l.textContent=label;i.type='text';i.inputMode='decimal';i.maxLength=14;i.value=value;l.append(i);container.append(l);fields[key]=i;}const label=document.createElement('label'),guard=document.createElement('input');label.textContent='Player guardrail: protect_stress, protect_savings, none (remove), or blank (keep)';guard.type='text';guard.maxLength=20;label.append(guard);container.append(label);return ()=>{const out={target_id:scene.contact_id};const preference=guard.value??'';if(preference!==''){if(!['protect_stress','protect_savings','none'].includes(preference))throw Error('Choose a supported guardrail.');out.guardrail=preference==='none'?'':preference;}for(const [k,i] of Object.entries(fields)){if(k.endsWith('_year')){if(!/^[0-9]{4}$/.test(i.value))throw Error('Use a four-digit fictional year.');out[k]=Number(i.value);}else out[k]=goalCents(i.value);}if(out.protagonist_target_cents<=0||out.participant_target_cents<=0||out.protagonist_target_cents+out.participant_target_cents>1e12||out.protagonist_target_cents+out.protagonist_reserve_cents>1e12||out.participant_target_cents+out.participant_reserve_cents>1e12||out.review_year<=scene.year||out.deadline_year<out.review_year||out.deadline_year>scene.year+5)throw Error('Choose positive targets, bounded reserves, and a review/deadline in the next five fictional years.');return submit(out);};}

const randomSeed=()=>crypto.getRandomValues(new Uint32Array(1))[0]%1000000;
function setBusy(value){
 busy=value;
 for(const b of document.querySelectorAll('button,input,select')){
  if(value&&!b.disabled){b.disabled=true;b.dataset.busy='1';}
  else if(!value&&b.dataset.busy){b.disabled=false;delete b.dataset.busy;}
 }
}
function progress(readOnly){
 const start=performance.now();
 const label=readOnly?'Reading your saved world':'Checking your decision and saved revision';
 $('status').textContent=label+'…';
 return setInterval(()=>{
  const elapsed=Math.floor((performance.now()-start)/1000);
  $('status').textContent=label+' · '+elapsed+'s. '+(readOnly?'No action submitted.':'Awaiting confirmation. Please do not submit again.');
 },5000);
}
$('seed').value=String(randomSeed());
async function request(path,body,epoch=current?.epoch){
 const headers={'Content-Type':'application/json'};if(path.startsWith('/save/'))headers['X-AetherWeave-Epoch']=epoch??'';
 const r=await fetch(path,{method:'POST',credentials:'same-origin',headers,body:path==='/save/import'?body:JSON.stringify(body),signal:AbortSignal.timeout(3600000)});
 if(r.status===401){$('auth').hidden=false;$('game').hidden=true;$('retry-read').hidden=true;throw new Error('Sign in to load your world.');}
 const x=await r.json();if(!r.ok||!x.ok){
  const error=new Error(x.error||'Request refused');
  error.conflict=r.status===409&&x.code==='REVISION_CONFLICT';
  throw error;
 }
 $('auth').hidden=true;$('game').hidden=false;return x.result;
}
function call(name,args={}){return request('/play',{name,args:mutations.has(name)?{...args,epoch:current?.epoch??''}:args});}
function button(label,fn,secondary=false,container=$('choices')){const b=document.createElement('button');b.textContent=label;if(busy){b.disabled=true;b.dataset.busy='1';}if(secondary)b.className='secondary';const offeredEpoch=current?.epoch;b.onclick=()=>{if(current?.epoch!==offeredEpoch){$('status').textContent='World generation changed. Refresh before choosing again.';$('game').hidden=true;$('retry-read').hidden=false;return;}fn();};container.append(b);}
function action(label,name,args){button(label,()=>{const suffix=["play_one_year","play_planned_year"].includes(name)?" Advance one fictional year.":" No action beyond this exact selection.";if(confirm(label+"?"+suffix))run(name,args);});}
function resetSection(title,story){$('choices').replaceChildren();$('name').textContent=title;$('story').textContent=story;$('welcome').hidden=true;$('quick-guide').hidden=true;}
function annualMovementLines(summary){
 const f=summary.finances,m=f.movements_v1;
 if(!m)return [];
 const unavailable=['Detailed balance changes unavailable for this receipt.'];
 if(m.actor_id!==summary.protagonist_id||m.revision!==summary.revision||m.year!==summary.from_year||
    m.budget_event_index!==(f.budget?.event_index??null)||!Array.isArray(m.entries)||m.entries.length>32)return unavailable;
 const account={liquid_savings:'Cash',debt_principal:'Debt',annual_income:'Annual income record',
  real_estate_value:'Property value',depreciating_assets:'Other asset value'};
 const source={passive_growth:'Savings growth',debt_interest:'Debt interest',property_revaluation:'Revaluation',
  asset_depreciation:'Depreciation',coping_cost:'Coping cost',extra_work_savings:'Extra work savings',
  income_basis:'Annual income update',income_clear:'Income cleared',budget:'Household budget',
  transfer_in:'Transfer received · purpose unclassified',transfer_out:'Transfer sent · purpose unclassified',
  unclassified:'Unclassified movement'};
 const balances={liquid_savings:f.cash_open_cents,debt_principal:f.debt_open_cents,annual_income:m.income_open_cents};
 const lines=[];
 for(const [index,r] of m.entries.entries()){
  if(!r||r.index!==index||!Object.hasOwn(account,r.account)||
     ![r.before_cents,r.credit_cents,r.debit_cents,r.after_cents].every(v=>Number.isSafeInteger(v)&&v>=0)||
     r.before_cents+r.credit_cents-r.debit_cents!==r.after_cents||
     (Object.hasOwn(balances,r.account)&&balances[r.account]!==r.before_cents))return unavailable;
  balances[r.account]=r.after_cents;
  const reason=Object.hasOwn(source,r.source)?source[r.source]:source.unclassified;
  lines.push(account[r.account]+' · '+reason+' · '+goalMoney(r.before_cents)+' → '+goalMoney(r.after_cents)+
   ' ('+amountText(r.credit_cents-r.debit_cents)+')');
 }
 if(balances.liquid_savings!==f.cash_close_cents||balances.debt_principal!==f.debt_close_cents||
    balances.annual_income!==m.income_close_cents)return unavailable;
 if(m.income_cleared_at_close){
  const reason=m.income_cleared_at_close==='deceased'?'death':m.income_cleared_at_close==='incarcerated'?'incarceration':null;
  if(!reason||m.income_close_cents!==0||!f.budget||!m.entries.some(r=>r.account==='annual_income'&&
   r.source==='income_clear'&&r.debit_cents===f.budget.gross_cents&&r.after_cents===0))return unavailable;
  lines.push('Income cleared after '+reason+'. Gross wages already settled this year were '+goalMoney(f.budget.gross_cents)+'. No cash was taken back by this update.');
 }
 if(lines.length)lines.unshift('Balance changes in order · budget entries are included above. Income updates do not pay cash again.');
 return lines;
}
function yearText(summary){
 const f=summary.finances,b=f.budget;
 const lines=['Recorded this year · these events may be independent of your plan.',
  ...summary.events.map(e=>'#'+e.event_index+' · '+e.event_year+' · '+e.title+(e.aspiration_notice?' — '+e.aspiration_notice:'')),
  summary.next_cursor?'More events are available in the life journal.':null,
  'Cash '+amountText(f.cash_open_cents)+' → '+amountText(f.cash_close_cents)+
  ' · Debt '+amountText(f.debt_open_cents)+' → '+amountText(f.debt_close_cents)];
 const participation=summary.participation;
 if(participation?.rule==='annual_contact_v1'&&participation.year===summary.from_year){
  const names=participation.contacts.filter(c=>c.status==='participates').map(c=>c.name);
  lines.push('Shared time #'+participation.event_index+' · '+(names.length?names.join(', '):'No participants'));
  for(const c of participation.contacts)if(c.status==='prior_refusal')
   lines.push(c.name+' · respected response #'+c.response_index+' · no further request');
 }
 const paid=f.inventory_count_v1;
 if(paid)lines.push('Inventory job #'+paid.step_index+' · Already paid '+goalMoney(paid.task_net_cents)+
  ' after withholding '+goalMoney(paid.withheld_cents)+' · '+paid.note,
  Number.isSafeInteger(paid.combined_net_earnings_cents)?'Combined net earnings before expenses '+goalMoney(paid.combined_net_earnings_cents):'No annual wage posting recorded.');
 const fees=f.prior_vocational_fees;
 if(fees)lines.push('Vocational courses already paid '+goalMoney(fees.paid_cents)+
  ' · '+fees.step_indices.map(i=>'#'+i).join(', ')+' · '+fees.note);
 if(b){
  const pay=f.payroll;
  if(pay&&pay.budget_event_index===b.event_index){
   lines.push('Wage at settlement '+goalMoney(pay.settlement_wage_cents)+
    (pay.employed?'':' · no paid occupation'),
    pay.sick_pay_percent!==100?'Sick pay · '+pay.sick_pay_percent+'%':null,
    pay.intensive_study_attended?(pay.employed?'Attended intensive study · '+pay.study_pay_percent+'% pay':'Attended intensive study · no wages to reduce'):null,
    'Wage reduction '+goalMoney(pay.wage_reduction_cents)+' · Separate tuition debit '+goalMoney(pay.separate_tuition_debit_cents),
    'After tax '+goalMoney(pay.after_tax_cents));
  }
  if(b.prepaid_rent_cents)lines.push('Full essentials '+goalMoney(b.full_essential_cents)+
   ' − room already paid '+goalMoney(b.prepaid_rent_cents)+' (#'+b.rent_step_index+') = '+goalMoney(b.essential_cents)+' remaining');
  lines.push('Annual budget · evidence #'+b.event_index,
   'Opening annual wage '+goalMoney(f.opening_annual_wage_cents),
   ...['gross','tax','essential','discretionary','debt_service','borrowing','savings','draw','unmet'].map(k=>metricText([k+'_cents',b[k+'_cents']])),
   'Other cash change '+amountText(f.other_cash_change_cents)+' · Other debt change '+amountText(f.other_debt_change_cents),f.timing);
 }
 lines.push(...annualMovementLines(summary),f.scope);
 return lines.filter(Boolean).join(goalNL);
}
function render(result){
 current=result.card??result;
 const first=current.stage==='start',pending=Boolean(result.pending);
 resetSection(first?'Begin your story':current.name+' · age '+current.age+' · '+current.year,first?'Your account has no saved life. Start one when you are ready.':(result.story_period?result.story_period+goalNL:'')+(current.story??'')+(current.ruleset_version===1?'\\n\\n'+current.ruleset_notice:''));
 const receipt=current.relationship_receipt;
 if(receipt&&receipt.year===current.year){
  const delta=v=>Number.isFinite(v)?(v>0?'+':'')+v.toFixed(2):'unknown';
  $('story').textContent+=goalNL+goalNL+'Recorded #'+receipt.event_index+' · Trust '+delta(receipt.impacts.trust_delta)+' · Affection '+delta(receipt.impacts.affection_delta)+goalNL+receipt.note;
 }
 if(current.year_summary&&current.year_summary.revision===current.revision)$('story').textContent+=goalNL+goalNL+yearText(current.year_summary);
 $('navigation').hidden=first;$('contacts').hidden=first||pending;$('goal').hidden=first||pending;$('family').hidden=first||pending;$('plan').hidden=(!['playing','ended'].includes(current.stage))||pending;
 $('journal').hidden=first||pending;$('recap').hidden=first||pending;$('ambient').hidden=current.stage!=='playing'||pending;
 $('renew-save').hidden=pending||current.revision!==1000;$('checkpoint').hidden=pending;$('export-save').hidden=first||pending;if($('import-save'))$('import-save').hidden=!first||pending;$('erase-save').hidden=first||pending;
 $('save-note').hidden=first;$('save-note').textContent=first?'':'Saved revision '+current.revision+' · Fictional world'+(result.capacity?' · '+goalCapacity(result.capacity):'');
 if(result.pending){$('story').textContent+='\\n\\nYour existing decision is pending. A retry cannot create another turn.';action('Retry pending decision','retry_pending',{job_id:result.pending.job_id});
  const job=result.pending;
  if(Number.isSafeInteger(job.base_revision))button('Cancel pending decision',()=>{
   if(confirm('Cancel this pending decision? A completed decision cannot be undone.'))run('cancel_pending',{job_id:job.job_id,base_revision:job.base_revision,confirmed:true});
  },true);
  return;}
 if(first){$('welcome').hidden=false;return;}
 if(current.stage==='playing'||current.stage==='ended'){
  $('quick-guide').hidden=false;
  const receipt=current.plan_receipt?.path_evidence;
  const isFirst=current.age===5&&current.revision===1;
  $('guide-title').textContent=current.stage==='ended'?'Remember this life':isFirst?'Choose your first fictional year':'Pick up your saved life';
  $('guide-note').textContent=receipt?pathSummary({recent:[receipt]}):current.stage==='ended'?'Review recorded choices and your family legacy without advancing.':isFirst?'Three suggested plans will help you get started. Reading them never advances time.':'Review a few suggested next choices, measured evidence and recorded relationships. Reading never advances time.';
  $('guided-open').textContent=current.stage==='ended'?'Review this life':'Guide my '+(isFirst?'first':'next')+' year';
 }

 const opts=current.legacy?.choices??current.favor?.choices??current.choices??[];
 const kind=current.stage==='legacy'?'choose_legacy':current.stage==='favor'?'answer_family_offer':'play_one_year';
 if(current.stage==='ended'){for(const h of current.heirs??[])action('Continue as '+(h.name??h.id),'continue_as_heir',{revision:current.revision,heir_id:h.id});}
 else if(current.stage==='playing'){
  button('Choose a plan for the next year',()=>read('year_plan',{},renderPlan));
  button('Living moments and outings',()=>read('living_moment_status',{},renderMomentStatus),true);
  button('Choose what to do today',()=>read('life_action_catalog',{},renderLifeActionCatalog),true);
  if(opts.length)button('Show classic choices (compatibility)',()=>read('year_plan',{},x=>{
   if(x.pending){renderPlan(x);return;}
   resetSection('Classic choices','Choose one option to advance one year.');
   reviewPromises(x);
   for(const c of opts)if(typeof c.id==='string')button(c.label??c.id,()=>{
    if(confirm(promiseWarning(x)+(c.label??c.id)+'? Advance one fictional year.'))run(kind,{revision:x.revision,choice_id:c.id});
   });
   button('Back to current life',()=>render(result),true);
  }),true);
 }else for(const c of opts)if(typeof c.id==='string')action(c.label??c.id,kind,{revision:current.revision,choice_id:c.id});
 for(const p of current.paused??[])action('Resume '+p.name,'resume_life',{revision:current.revision,slot:p.slot});
 if(current.can_start_new)button('Pause and start a new life',()=>{if(busy)return;if(confirm('Pause this fictional life and begin a different one? You can resume the paused life later.'))run('new_life',{revision:current.revision,seed:randomSeed()});},true);
}
function contactSearch(){
 const query=lifeInput('Known contact · first or full name, or recorded ID','text','',{maxLength:201,autocomplete:'off'});
 function find(byId){
  const value=byId?query.value:query.value.trim();
  if(!value.trim()||query.value.length>(byId?200:160)){
   $('status').textContent=byId?'Enter a recorded ID up to 200 characters.':'Enter a first or full name up to 160 characters.';
   return;
  }
  const key=byId?{target_id:value}:{contact_name:value};
  read('voice_plan',{objective:'relationship',...key},renderContactMatch);
 }
 button('Find by name',()=>find(false),true);
 button('Find by exact ID',()=>find(true),true);
}
function renderContactMatch(x){
 if(x.pending){resetSection('Decision pending','Refresh your saved life before searching again.');return;}
 goalFresh(x);
 const rows=x.contact_matches??[],one=x.contact;
 if(one&&rows.length===1&&rows[0].target_id===one.target_id){
  resetSection(one.name,(one.living?'Age ':'Remembered · age ')+one.age+' · Check the recorded contact before choosing an action.');
  button(one.living?'View contact and options':'Read memories',()=>openScene(one.target_id),true);
 }else{
  const message=rows.length>1?'Several contacts match. Enter a full name or exact recorded ID. Showing up to 8 matches. '+
   rows.map(c=>c.name+' (age '+c.age+')').join(', '):(x.blocker??'No match.')+(x.total_choices===0?' Refresh the saved life to check available reads.':' Check the recorded name or ID.');
  resetSection('Contact lookup',message);
 }
 contactSearch();
}
function renderContacts(data){
 resetSection('Your relationships','Up to 12 contacts shown. Find a known person without advancing time.');
 contactSearch();
 for(const c of data.contacts??[])button(c.name+(c.alive?'':' (remember)'),()=>openScene(c.id));
 if(!data.contacts?.length)$('story').textContent='No known contacts have been recorded yet.';
}
function renderScene(x,id){
 if(x.pending){resetSection('Decision pending','Refresh your saved life before choosing another action.');return;}
 resetSection(x.name,'Simulated reply · '+x.reply+(x.topic_note?goalNL+x.topic_note:'')+'\\n\\n'+(x.memories??[]).map(m=>m.year+': '+m.description+' ['+m.scope+']').join('\\n'));
 if(x.promise_note)$('story').textContent+=goalNL+goalNL+x.promise_note;
 if(x.outing_boundary)$('story').textContent+=goalNL+goalNL+x.outing_boundary.note;
 if(x.trust_note){$('story').textContent+=goalNL+goalNL+x.trust_note;for(const t of x.trust_history??[])$('story').textContent+=goalNL+t.year+': '+(t.delta_trust>0?'+':'')+t.delta_trust+' trust ('+t.delta_kind.replaceAll('_',' ')+') '+(t.event_index==null?'':'evidence #'+t.event_index);if(x.next_step)$('story').textContent+=goalNL+'Available next step: '+x.next_step.label;}
 button('Inspect recorded trust',()=>read('inspect_contact',{target_id:id},v=>renderScene(v,id)),true);
 const input=document.createElement('input');input.maxLength=200;input.placeholder='Ask about a memory';input.setAttribute('aria-label','Memory topic');$('choices').append(input);
 button('Recall memory',()=>openScene(id,input.value),true);
 const preview=x.topic_preview;
 if(preview?.tool==='preview_living_moment'&&preview.event_index===x.topic_context?.event_index&&
    preview.args?.target_id===id&&preview.args.mode==='social'&&preview.args.budget_cents===0&&
    preview.args.activities?.length===1&&['walk','park'].includes(preview.args.activities[0])){
  const activity=preview.args.activities[0];
  button(activity==='walk'?'Preview a walk together':'Preview time together at the park',()=>{
   try{goalFresh(x);read('preview_living_moment',{target_id:id,activities:[activity],mode:'social',budget_cents:0},renderMomentPreview);}
   catch(e){$('status').textContent=e.message;}
  },true);
 }
 const offer=x.npc_offer;
 if(offer?.tool==='answer_family_offer'&&offer.revision===x.revision&&x.contact_id===id){
  for(const c of offer.choices)action(c.label+' · '+goalMoney(offer.cents),'answer_family_offer',{revision:x.revision,choice_id:c.id});
 }
 for(const c of x.choices??[])action(c.label,'relationship_interact',{revision:x.revision,target_id:id,action:c.id,evidence:c.evidence});
 if(x.alive===true&&typeof x.contact_id==='string'){
  if(x.shared_goal_participant_blocker===null)button('Check eligibility and preview shared goal',()=>renderGoalForm(x),true);
  else if(typeof x.shared_goal_participant_blocker==='string')$('story').textContent+=goalNL+goalNL+'Shared goal unavailable: '+x.shared_goal_participant_blocker;
  if(x.outing_options?.blocker)$('story').textContent+=goalNL+x.outing_options.blocker;
  if(x.outing_options?.modes?.length)button('Plan a shared outing',()=>renderMomentForm(x),true);
  if(x.social_blocker===null)button('Plan a journey together',()=>renderJourneyForm(x),true);
  if(x.proposal_blocker===null)button('Preview a marriage proposal',()=>read('preview_life_action',{kind:'proposal',parameters:{target_id:x.contact_id}},renderLifeActionPreview),true);
  else if(x.proposal_blocker)$('story').textContent+=goalNL+'Proposal unavailable · '+x.proposal_blocker;
  if(x.invitation_blocker===null)button('Preview inviting '+x.name+' on a date',()=>read('preview_relationship_journey',{target_id:x.contact_id,step:'invite_date'},renderJourneyPreview),true);
  else if(typeof x.invitation_blocker==='string')$('story').textContent+=goalNL+goalNL+'Invitation unavailable: '+x.invitation_blocker;
 }
}
function lifeInput(label,type,value,opts={}){
 const el=document.createElement(type==='select'?'select':'input');
 if(type==='select'){for(const v of opts.values??[]){const o=document.createElement('option');o.value=v;o.textContent=v.replaceAll('_',' ');el.append(o);}}
 else{el.type=type;for(const [k,v] of Object.entries(opts))el[k]=v;}
 el.value=value;const l=document.createElement('label');l.textContent=label+' ';l.append(el);$('choices').append(l);return el;
}
function soloStudyButton(x,label){
 button(label,()=>{try{
  goalFresh(x);
  read('preview_life_action',{kind:'everyday',parameters:{budget_cents:0,
   actions:[{kind:'study',subject:'',minutes:60,amount_cents:0}]}},renderLifeActionPreview);
 }catch(e){$('status').textContent=e.message;}},true);
}
function renderStudyOptions(x){
 goalFresh(x);
 const study=x.study_options_v1;
 const notes=['Choose a preview. Nothing is recorded until you confirm.'];
 if(study.solo)notes.push('Studying alone uses an everyday activity day and can build human capital.');
 if(study.contacts.length)notes.push('Studying together uses an outing proposal. Each person can decline. No course credit.');
 resetSection('Study for an hour',notes.join(goalNL));
 if(study.solo)soloStudyButton(x,'Preview studying alone · 60 min · $0');
 for(const person of study.contacts){
  const name=person.name+' (age '+person.age+')';
  const duplicate=study.contacts.some(c=>c.target_id!==person.target_id&&c.name===person.name&&c.age===person.age);
  button('Preview studying with '+name+(duplicate?' · '+person.target_id:''),()=>{try{
   goalFresh(x);
   read('preview_living_moment',{target_id:person.target_id,activities:['study'],mode:'social',budget_cents:0},renderMomentPreview);
  }catch(e){$('status').textContent=e.message;}},true);
 }
 button('Leave without choosing',()=>renderLifeActionCatalog(x),true);
}
function renderCareerGuide(x,available){
 goalFresh(x);
 resetSection('Career paths',available.career_guide+goalNL+
  'Applications left this year: '+available.remaining_job_applications+' · Activity minutes: '+available.remaining_activity_minutes);
 for(const job of available.jobs){
  const text=document.createElement('p');
  text.textContent=[job.label,job.path,job.blocker].filter(Boolean).join(' · ');
  $('choices').append(text);
  const step=job.preview_step;
  if(!step)continue;
  const label=step.kind==='practice'?'Practice '+step.subject.replaceAll('_',' ')+' for '+job.label:
   'Apply for '+job.label+' · annual quote if hired '+goalMoney(job.entry_salary_quote_cents_if_accepted);
  button('Preview: '+label+' · '+step.minutes+' min · $0',()=>{
   try{
    goalFresh(x);
    read('preview_life_action',{kind:'everyday',parameters:{actions:[step],budget_cents:0}},renderLifeActionPreview);
   }catch(e){$('status').textContent=e.message;}
  },true);
 }
 button('Back to activities',()=>renderLifeActionCatalog(x),true);
}
function renderLifeActionCatalog(x){
 if(x.pending){resetSection('A decision is pending','Refresh your committed world.');return;}
 goalFresh(x);resetSection('What would you like to do?', x.everyday_only?'Choose a current activity. Preview first and confirm only your choice.':'Plan specific activities, trips or proposals. Only a confirmed action changes your fictional world. No year advances.');
 button('Compose everyday actions',()=>renderEverydayPlan(x),true);
 if(!x.everyday_only)button('Plan a journey or proposal with someone',()=>read('relationship_contacts',{},renderContacts),true);
 const everyday=x.kinds?.find(k=>k.kind==='everyday')?.availability;
 if(everyday?.career_guide)button('Career paths and applications',()=>renderCareerGuide(x,everyday),true);
 const study=x.study_options_v1;
 if(study&&study.actor_id===everyday?.actor_id&&(study.solo||study.contacts.length)){
  const title=study.solo&&study.contacts.length?'Study alone or with someone':study.solo?'Study alone':'Study with someone';
  button(title+' · 60 min · $0',()=>renderStudyOptions(x),true);
 }
 if(x.reading_hour_v1 && everyday?.kind_blockers?.reading_hour_v1===null){
  $('story').textContent+=goalNL+x.reading_hour_v1.note;
  button('Preview a community reading hour · 60 min · $0',()=>{
   try{goalFresh(x);read('preview_life_action',{kind:'everyday',parameters:{budget_cents:0,
    actions:[{kind:'reading_hour_v1',subject:'reading',minutes:60,amount_cents:0}]}},renderLifeActionPreview);}
   catch(e){$('status').textContent=e.message;}
  },true);
 }
 if(everyday?.kind_blockers?.inventory_count_v1===null){
  $('story').textContent+=goalNL+everyday.contracts.pay_timing;
  button('Preview inventory job · 2 hours · earn $25.60 after tax',()=>{
   try{goalFresh(x);read('preview_life_action',{kind:'everyday',parameters:{budget_cents:0,
    actions:[{kind:'inventory_count_v1',subject:'inventory',minutes:120,amount_cents:0}]}},renderLifeActionPreview);}
   catch(e){$('status').textContent=e.message;}
  },true);
 }
 if(everyday?.contracts?.room_v1)button('Local room and rental terms',()=>renderRoom(x,everyday),true);
 if(everyday?.studio_comparison)button('Compare studio costs',()=>renderStudio(x,everyday),true);
 const ownId=everyday?.actor_id;
 const blocker=x.kinds?.find(k=>k.kind==='journey')?.availability?.solo_blocker;
 if(blocker)$('story').textContent+=goalNL+'Solo travel unavailable · '+blocker;
 if(ownId&&blocker===null)button('Plan a solo journey',()=>renderJourneyForm({revision:x.revision,epoch:x.epoch,contact_id:ownId,name:'yourself'},true),true);
}
function renderRoom(x,available){
 goalFresh(x);
 const ledger=available.contracts,room=ledger.room_v1;
 const kind=room.occupied?'leave_room_v1':'rent_room_v1';
 const rule=ledger.rules[kind],block=available.kind_blockers[kind];
 const place=rule.subjects.find(p=>p.id===room.location_id);
 const cost=rule.fixed_cents;
 const remaining=ledger.plan_limit_cents===null?null:ledger.plan_limit_cents-ledger.plan_spending_cents;
 resetSection('Local room · '+room.year,[
  room.occupied?'Occupied · '+room.location_id:room.paid_cents?'Booking ended':'No active room',
  room.terms,room.paid_cents?'Paid '+goalMoney(room.paid_cents)+' · evidence #'+room.step_index:null,
  'Cash '+goalMoney(room.cash_cents),remaining===null?null:'Remaining limit '+goalMoney(remaining),
  room.cash_cents<cost?'Cash short by '+goalMoney(cost-room.cash_cents):null,block
 ].filter(Boolean).join(goalNL));
 if(block||!place||room.cash_cents<cost||(remaining!==null&&remaining<cost))return;
 button('Preview '+rule.label+' · '+place.label+' · '+goalMoney(cost),()=>{
  goalFresh(x);
  const actions=[{kind,subject:place.id,minutes:rule.minimum_minutes,amount_cents:0}];
  read('preview_life_action',{kind:'everyday',parameters:{actions,budget_cents:cost}},renderLifeActionPreview);
 },true);
}
function renderStudio(x,available){
 goalFresh(x);
 const view=available.studio_comparison,ledger=available.contracts,rules=ledger.rules;
 const limit=view.limit_remaining_cents;
 resetSection('Can I afford a studio?',[
  'Personal cash '+goalMoney(view.cash_cents),
  limit===null?'No annual activity spending limit set.':'Remaining activity limit '+goalMoney(limit),
  ledger.occupied_studio?'Currently occupied · '+ledger.occupied_studio:'No occupied studio recorded.',
  view.note
 ].join(goalNL));
 const places=rules.move_home.subjects;
 if(!places.length)$('story').textContent+=goalNL+'No registered locations are available.';
 else{
  const select=lifeInput('Location','select',places[0].id,{values:places.map(p=>p.id)});
  for(const [i,place] of places.entries())select.children[i].textContent=place.label;
  const panel=document.createElement('section');$('choices').append(panel);
  select.onchange=()=>renderStudioOptions(x,available,select.value,panel);
  select.onchange();
 }
 button('Back to activities',()=>renderLifeActionCatalog(x),true);
}
function renderStudioOptions(x,available,id,panel){
 panel.replaceChildren();
 const ledger=available.contracts,rules=ledger.rules,view=available.studio_comparison;
 const place=rules.move_home.subjects.find(p=>p.id===id);
 if(!place)return;
 const owns=Object.hasOwn(ledger.titles_by_location_event,id);
 if(owns){
  const label=document.createElement('p');
  label.textContent='Your title · evidence #'+ledger.titles_by_location_event[id];
  panel.append(label);
  if(ledger.occupied_studio===id)return;
 }
 for(const row of view.estimates){
  if(owns===row.steps.includes('buy_title'))continue;
  const cost=row.cost_cents;
  const text=document.createElement('p');
  const label=row.steps.map(k=>rules[k].label).join(' + ');
  const gaps=[row.blocker,row.cash_gap_cents?'Cash short by '+goalMoney(row.cash_gap_cents):null,
   row.limit_gap_cents?'Above remaining limit by '+goalMoney(row.limit_gap_cents):null].filter(Boolean);
  text.textContent=[label,goalMoney(cost),row.minutes+' min',...gaps].join(' · ');
  panel.append(text);
  if(gaps.length)continue;
  button('Preview '+label+' · '+place.label,()=>{
   goalFresh(x);
   const actions=row.steps.map(kind=>({kind,subject:id,minutes:rules[kind].minimum_minutes,amount_cents:0}));
   read('preview_life_action',{kind:'everyday',parameters:{actions,budget_cents:cost}},renderLifeActionPreview);
  },true,panel);
 }
}
function renderEverydayPlan(x){
 goalFresh(x);let available=x.kinds?.find(k=>k.kind==='everyday')?.availability??{};
 resetSection('Compose everyday actions','Choose 1–4 activities from the simulation catalog. Subjects come from the game catalog. Costs and effects are previewed before confirmation.'+goalNL+'Remaining activity minutes: '+(available.remaining_activity_minutes??'unknown'));
 const ledger=available.contracts;
 if(ledger){const details=document.createElement('p');details.textContent=[ledger.invoice_scope,ledger.housing_scope,ledger.pay_timing,'Personal plan spending '+goalMoney(ledger.plan_spending_cents)+(ledger.plan_limit_cents===null?'':' of '+goalMoney(ledger.plan_limit_cents)),...Object.entries(ledger.invoice_remaining_cents).map(([n,v])=>n+' due '+goalMoney(v)),...Object.entries(ledger.course_minutes).map(([n,v])=>n+' '+v+'/480 min'),...Object.keys(ledger.titles_by_location_event).map(n=>'Studio title · '+n),ledger.spouse_id?'Spouse · '+ledger.spouse_id:'',ledger.housemate_id?'Shared home · '+ledger.housemate_id:''].filter(Boolean).join(' · ');$('choices').append(details);}
 const day=lifeInput('Activity day (after all prior plans and trips)','number',String((available.contracts?.day_used_through??0)+1),{min:1,max:365,step:1});
 const kinds=available.kinds?.filter(k=>k!=='inventory_count_v1'&&k!=='reading_hour_v1'&&!available.kind_blockers?.[k]&&(k!=='pay_bill'||ledger?.invoice_actor_id))??['exercise','rest','practice','hobby','study','buy_asset','repay_debt','apply_job','work','budget','gift_support','recreation'];
 const rows=[];for(let i=0;i<4;i++){
  const row={kind:lifeInput('Activity '+(i+1),'select',i===0&&kinds.includes('rest')?'rest':'none',{values:['none',...kinds]}),
   subject:lifeInput('Catalog subject '+(i+1),'select','',{values:['']}),
   label:available.recreation?.choices_v1?
    lifeInput('Choose recreation '+(i+1),'select','',{values:['',...available.recreation.choices_v1]}):
    lifeInput('Generic recreational activity label '+(i+1),'text','',{maxLength:60}),
   minutes:lifeInput('Minutes '+(i+1),'number','60',{min:15,max:480,step:15}),
   amount:lifeInput('Debt, gift, invoice or limit dollars '+(i+1),'number','0',{min:0,step:0.01})};
  const hint=document.createElement('p');row.amount.parentElement.append(hint);
  const options=()=>{const rule=available.contracts?.rules?.[row.kind.value];hint.textContent=rule?[rule.label,rule.minimum_minutes+' min minimum',rule.fixed_cents===null?'Enter the exact payment':goalMoney(rule.fixed_cents)].join(' · '):'';const catalog=({practice:available.skills,hobby:available.hobbies,buy_asset:available.assets,apply_job:available.jobs,gift_support:available.gift_recipients})[row.kind.value]??available.contracts?.rules?.[row.kind.value]?.subjects??[];
   row.subject.replaceChildren();const empty=document.createElement('option');empty.value='';empty.textContent=catalog.length?'Choose subject':'Not required';row.subject.append(empty);
   for(const entry of catalog){const o=document.createElement('option');o.value=entry.id??entry.target_id;o.textContent=(entry.label??entry.name??entry.id)+(entry.blocker?' · '+entry.blocker:entry.cost_cents!==undefined?' · '+goalMoney(entry.cost_cents):'');row.subject.append(o);}
   row.label.disabled=row.kind.value!=='recreation';row.subject.disabled=row.kind.value==='recreation';if(row.label.disabled)row.label.value='';
   row.amount.disabled=!['repay_debt','gift_support','pay_bill','set_limit'].includes(row.kind.value);if(row.amount.disabled)row.amount.value='0';
  };row.kind.onchange=options;options();rows.push(row);
 }
 const budget=lifeInput('Maximum fictional dollars','number','100',{min:0,step:0.01});
 button('Preview exact activities',()=>{try{goalFresh(x);const actions=rows.filter(r=>r.kind.value!=='none').map(r=>({kind:r.kind.value,subject:r.kind.value==='recreation'?r.label.value:r.subject.value,minutes:Number(r.minutes.value),amount_cents:goalCents(r.amount.value)}));if(actions.length)actions[0].day=Number(day.value);read('preview_life_action',{kind:'everyday',parameters:{actions,budget_cents:goalCents(budget.value)}},renderLifeActionPreview);}catch(e){$('status').textContent=e.message;}},true);
}
function renderJourneyForm(scene,solo=false){
 goalFresh(scene);resetSection(solo?'Plan a solo journey':'Plan a fictional journey with '+scene.name,solo?'Choose your trip length and spending cap. Check your simulated destination, time off and total cost before deciding.':'A partner selects their preferred destination from a modeled catalog. Leave, spending and their response are independently evaluated.');
 const scope=lifeInput('Destination scope','select','international',{values:['local','domestic','international']});
 const modes=solo?['solo']:scene.date_blocker===null?['date','social']:['social'];
 const mode=lifeInput('Journey type','select',modes[0],{values:modes});
 const days=lifeInput('Days (1–30)','number','30',{min:1,max:30,step:1});
 const budget=lifeInput('Trip cap ($0–$100,000)','number','10000',{min:0,max:100000,step:0.01});
 button(solo?'See your suggested destination':'Ask their travel preferences',()=>read('travel_preferences',{target_id:scene.contact_id,scope:scope.value},r=>{$('story').textContent=r.error??[r.destination_name,(r.experiences??[]).join(', '),r.note].filter(Boolean).join(goalNL);}),true);
 button('Preview exact journey',()=>{try{goalFresh(scene);
  if(goalCents(budget.value)>10000000)throw Error('Set a trip cap of at most $100,000.');
  if(!Number.isInteger(Number(days.value))||days.value<1||days.value>30)throw Error('Choose 1–30 whole days.');
  read('preview_life_action',{kind:'journey',parameters:{target_id:scene.contact_id,days:Number(days.value),scope:scope.value,mode:mode.value,budget_cents:goalCents(budget.value)}},renderLifeActionPreview);}catch(e){$('status').textContent=e.message;}},true);
}
function amountText(value){
 return value<0?'-'+goalMoney(-value):goalMoney(value);
}
function metricText([key,value]){
 const label=key.replace(/_cents$/,'').replaceAll('_',' ');
 const number=key.endsWith('_cents')?amountText(value):Number.isFinite(value)?value.toLocaleString('en-US',{maximumFractionDigits:4}):String(value);
 return label+' '+number;
}
function leaveText(who,leave){
 if(!leave)return '';
 return who+(leave.employed?' · '+leave.workdays_requested+' workdays requested, '+leave.remaining_workdays+' available · '+(leave.approved?'approved':'denied'):' · no employer leave required');
}
function tripReason(reason){
 return reason==='low_trust'?'Current relationship conditions':reason?.replaceAll('_',' ');
}
function actionResponseText(link){
 if(link.activity==='care_visit')return 'Care offer #'+link.response_index+' · '+link.response+
  ' · '+link.scheduled_minutes+' minutes scheduled'+(link.response==='decline'?' · No shared visit':'');
 const label=link.responder_id?'Travel response':'Trip conditions';
 return label+' #'+link.response_index+' · '+link.response+' · '+tripReason(link.reason)+
  (link.completion_index==null?' · No trip or spending':' · Trip #'+link.completion_index);
}
function readingText(r){
 const label=r.settled?'Recorded reading hour #'+r.step_index:'Predicted reading hour';
 const attendance={solo:'Reading alone',declined:'A contact opts out',withdrew:'Reader leaves at halfway',
  discussed:'Discussion completed'}[r.outcome];
 return [label,'day '+r.day,attendance,r.contact_name,'60 minutes for you',r.contact_minutes+' minutes for the other reader',
  r.discussion_minutes+' minutes together','$0'].filter(Boolean).join(' · ');
}
function renderLifeActionPreview(x){
 if(x.error||x.pending){
  resetSection('Action unavailable',x.error??'A decision is pending. Refresh your life.');
  button('Return to saved life',()=>run('show_life_card'),true);return;
 }
 goalFresh(x);
 const solo=x.kind==='journey'&&x.parameters?.mode==='solo';
 const cap=x.parameters?.budget_cents;
 const over=x.quoted_cents>cap;
 const blocked=solo&&(over||x.response!=='accept');
 const constraint=x.kind==='journey'&&['budget_exceeded','player_leave_denied','companion_leave_denied',
  'school_obligations','annual_duration_exhausted'].includes(x.reason);
 const lines=['Preview only · nothing recorded or charged.',x.activity_day?'Activity day '+x.activity_day:null,
  solo?'Solo trip':x.participant_name,x.destination_name,x.days?x.days+' day(s)':null,x.minutes?x.minutes+' minutes':null,
  (x.experiences??[]).join(', '),x.response?(solo||constraint?'Trip status · ':'Predicted response · ')+x.response:null,
  x.reason==='budget_exceeded'&&!over?'Insufficient available cash':tripReason(x.reason),
  'Fictional quote · '+goalMoney(x.quoted_cents),Number.isSafeInteger(cap)?'Spending cap · '+goalMoney(cap):null,
  over?'Over cap by '+goalMoney(x.quoted_cents-cap)+'. Change the plan and preview again.':null,
  ...Object.entries(x.cost_breakdown??{}).map(metricText),
  leaveText('Your leave',x.leave?.player),leaveText('Companion leave',x.leave?.companion),
  x.alternative_days?.length?'Preview shorter trips of '+x.alternative_days.join(' or ')+' days.':null];
 if(x.pay_timing)lines.push(x.pay_timing);
 if(x.reading_hour_v1)lines.push(readingText(x.reading_hour_v1));
 const task=x.inventory_count_v1;
 if(task)lines.push('Projected cash '+goalMoney(task.cash_before_cents)+' → '+goalMoney(task.cash_after_cents),
  'Once this year. Annual salary stays separate. No inventory pay until confirmed.');
 if(x.room_v1)lines.push('Room term ends at year change · '+x.room_v1.year,
  'Projected cash '+goalMoney(x.room_v1.cash_before_cents)+' → '+goalMoney(x.room_v1.cash_after_cents));
 for(const outcome of x.outcomes??[]){
  lines.push(outcome.location_name,outcome.description,Object.entries(outcome.impacts??{}).map(metricText).join(' · '));
 }
 if(x.simulation_notice)lines.push(x.simulation_notice);
 lines.push(solo?'Only a confirmed trip uses your fictional budget and calendar.':x.note);
 resetSection('Exact action preview',lines.filter(Boolean).join(goalNL));
 if(!blocked&&x.offer_digest)button(x.kind==='journey'&&x.response!=='accept'?(constraint?'Record constraint only · no trip':'Record response only · no trip'):'Confirm exact displayed action',()=>{try{
  goalFresh(x);
  if(confirm(solo?'Record this exact solo trip and cost?':'Record this exact fictional action and its displayed outcome?'))
   run('life_action_decide',{revision:x.revision,kind:x.kind,parameters:x.parameters,offer_digest:x.offer_digest});
 }catch(e){$('status').textContent=e.message;}});
 button('Cancel and return to life',()=>run('show_life_card'),true);
}
function renderMomentForm(scene){
 try{goalFresh(scene);resetSection('Plan an outing with '+scene.name,'Choose up to three different activities in order. Fictional prices cover both participants; no calendar year advances.');
 const options=scene.outing_options.activities;
 const picks=[];for(let i=0;i<3;i++){const label=document.createElement('label');label.textContent='Activity '+(i+1)+' ';const select=document.createElement('select');for(const val of ['',...options]){const opt=document.createElement('option');opt.value=val;opt.textContent=val?val.replaceAll('_',' '):'None';select.append(opt);}label.append(select);$('choices').append(label);picks.push(select);}
 const mode=document.createElement('select');for(const val of scene.outing_options.modes){const o=document.createElement('option');o.value=val;o.textContent=val;mode.append(o);}const ml=document.createElement('label');ml.textContent='Outing type ';ml.append(mode);$('choices').append(ml);
 const budget=document.createElement('input');budget.type='number';budget.min='0';budget.max='1000';budget.step='0.01';budget.value='100';const bl=document.createElement('label');bl.textContent='Maximum fictional dollars ';bl.append(budget);$('choices').append(bl);
 button('Preview exact outing',()=>{try{goalFresh(scene);const activities=picks.map(x=>x.value).filter(Boolean);const budget_cents=goalCents(budget.value);if(!/^[0-9]+(?:[.][0-9]{1,2})?$/.test(budget.value)||!activities.length||new Set(activities).size!==activities.length||!Number.isSafeInteger(budget_cents)||budget_cents<0||budget_cents>100000)throw Error('Choose distinct activities and a valid fictional budget.');read('preview_living_moment',{target_id:scene.contact_id,activities,mode:mode.value,budget_cents},renderMomentPreview);}catch(e){$('status').textContent=e.message;}},true);
 }catch(e){$('status').textContent=e.message;}
}
function promiseWarning(x){
 const due=x.due_promises??[];
 return due.length?due.map(p=>p.note).join(goalNL)+goalNL+goalNL:'';
}
function reviewPromises(x,afterOuting=false){
 if(x.pending)return;
 for(const p of x.due_promises??[]){
  if(!$('story').textContent.includes(p.note))$('story').textContent+=goalNL+goalNL+p.note;
  if(afterOuting&&Number.isSafeInteger(p.completion_index)){
   action('Acknowledge outing #'+p.completion_index+' with '+p.name+' for promise #'+p.event_index+' (no extra time or cost)',
    'relationship_interact',{revision:x.revision,target_id:p.target_id,action:'keep_promise',evidence:p.event_index});
  }
  button('Review promise #'+p.event_index+' with '+p.name,()=>read('relationship_scene',
   {target_id:p.target_id},scene=>renderScene(scene,p.target_id)),true);
 }
}
function renderMomentStatus(x){
 if(x.pending){resetSection('A decision is pending','No new outing is available.');return;}goalFresh(x);
 resetSection('Living moments',[x.remaining_proposals+' outing proposals remain this year.',...(x.recent??[]).map(r=>r.year+' · evidence #'+r.event_index+' · '+r.description+(r.impacts?.spent_cents!==undefined?' · $'+(r.impacts.spent_cents/100).toFixed(2)+' · '+r.impacts.minutes+' min':'')),x.note??''].join(goalNL+goalNL));
 reviewPromises(x,true);
 button('Choose a contact for an outing',()=>read('relationship_contacts',{},renderContacts),true);
}
function renderMomentPreview(x){
 if(x.pending){resetSection('A decision is pending','No outing can be offered.');return;}
 if(x.error){resetSection('Outing unavailable',x.error);return;}goalFresh(x);
 const responseOnly=x.response==='decline'||x.response==='alternative';
 resetSection('Living moment · preview',[x.participant_name,(x.labels??[]).join(' → '),'Quoted outing · $'+(x.quoted_cents/100).toFixed(2)+' · '+x.minutes+' min',responseOnly?'If recorded · $0.00 spent · 0 minutes together':'','Predicted response until confirmed · '+x.response,x.feedback??x.reason.replaceAll('_',' '),x.alternative_activities?.length?'Suggested different outing: '+x.alternative_activities.join(', '):'',x.note].filter(Boolean).join(goalNL));
 const prompt=responseOnly?'Record only this response? One proposal used. No outing, time or money spent.':
  'Record this exact fictional response and, if accepted, spend $'+(x.quoted_cents/100).toFixed(2)+'? No year advances.';
 if(x.offer_digest)button(responseOnly?'Record response only':'Confirm exact outing and response',()=>{try{goalFresh(x);if(confirm(prompt))run('living_moment_decide',{revision:x.revision,target_id:x.target_id,activities:x.activities,mode:x.mode,budget_cents:x.budget_cents,offer_digest:x.offer_digest});}catch(e){$('status').textContent=e.message;}},false);
 if(x.solo_study_v1&&x.mode==='social'&&x.activities?.length===1&&x.activities[0]==='study')
  soloStudyButton(x,'Leave this preview and study alone · preview only');
 const option=x.contact_option;
 if(option?.tool==='inspect_contact'&&option.target_id===x.target_id&&x.response==='decline'){
  $('story').textContent+=goalNL+option.note;
  button('Review free option · '+option.choice.label,()=>openScene(x.target_id),true);
 }
 button('Return to contact',()=>openScene(x.target_id),true);
}
function goalFresh(x){if(x.epoch!==current?.epoch||x.revision!==current?.revision)throw Error('Saved world changed. Refresh before choosing again.');}
function journeyLabel(step){return ({invite_date:'Invite on a date',commit_relationship:'Propose a serious commitment',withdraw:'End the relationship'})[step]??'Unknown step';}
function journeyReason(reason){return ({missing_positive_contact:'No recorded positive contact supports this invitation yet.',not_ready:'Their recorded trust, affection or conflict does not support this step.',different_priorities:'Their own recorded priorities differ.',recorded_readiness:'Recorded mutual connection supports the response.',player_choice:'You may end a relationship without requiring permission.',recorded_broken_commitment:'The character ended it after a recorded broken commitment and severe conflict.',life_ended_or_succeeded:'The relationship cannot pass to an heir.'})[reason]??'See recorded relationship evidence.';}
function renderJourneyPreview(x){
 if(x.pending){renderJourneyStatus(x);return;}
 goalFresh(x);resetSection('Relationship journey · preview',[(x.divorce?'Divorce and end shared household':journeyLabel(x.action))+' with '+x.participant_name,x.effect??'','Independent fictional response: '+x.response,journeyReason(x.reason),x.evidence_index==null?'No supporting event recorded.':'Recorded evidence #'+x.evidence_index,'No change until confirmed.'].join(goalNL));
 if(['accept','decline','withdraw'].includes(x.response)&&typeof x.offer_digest==='string')button('Confirm exactly: '+(x.divorce?'Divorce':journeyLabel(x.action))+' · '+x.response,()=>{try{goalFresh(x);if(confirm('Record this exact displayed fictional relationship response? No year or money moves.'))run('relationship_journey_decide',{revision:x.revision,target_id:x.target_id,step:x.action,offer_digest:x.offer_digest});}catch(e){$('status').textContent=e.message;}},false);
 button('Relationship journey status',()=>read('relationship_journey_status',{},renderJourneyStatus),true);
}
function renderAgency(x){
 if(x.pending){resetSection('A decision is pending','No new activation available.');return;}
 goalFresh(x);resetSection('Their own lives',[x.note??'',...(x.goals??[]).map(g=>g.name+' · '+g.kind+' · '+g.preference+' · '+g.status+' · adopted at evidence #'+g.activation_event_index+goalNL+(g.initiatives??[]).map(i=>i.year+' · '+i.action+' · '+i.status+' · evidence #'+i.event_index).join(goalNL))].join(goalNL+goalNL));
 if(x.can_enable===true)button('Enable independent NPC goals (no year advances)',()=>{try{goalFresh(x);if(confirm('Enable one bounded cohort of goals these fictional people choose for themselves? No year or funds move.'))run('npc_agency_enable',{revision:x.revision});}catch(e){$('status').textContent=e.message;}},false);
}
function renderJourneyStatus(x){
 if(x.pending){resetSection('A decision is pending','No new relationship decision is available. Refresh the saved life.');button('Refresh saved world',()=>run('show_life_card'),true);return;}
 goalFresh(x);const j=x.journey;
 resetSection('Relationship journey',[j?x.participant_name+' · '+x.stage:'No current relationship journey.',x.union?'Ceremony in '+x.union.marriage_year+' · evidence #'+x.union.marriage_event:'',...(j?.steps??[]).map(s=>s.year+' · '+journeyLabel(s.action)+' · '+s.response+' · evidence #'+s.event_index),x.note??''].join(goalNL));
 if(Array.isArray(x.invitation_contacts)&&current.age>=18)contactSearch();
 for(const step of x.choices??[]){if(step==='invite_date'){if(Array.isArray(x.invitation_contacts)){for(const c of x.invitation_contacts.filter(c=>c.eligible===true))button('Preview inviting '+c.name,()=>read('preview_relationship_journey',{target_id:c.id,step},renderJourneyPreview),true);}else button('Choose a known contact',()=>read('relationship_contacts',{},renderContacts),true);}else if(j&&['commit_relationship','withdraw'].includes(step))button('Preview: '+(x.stage==='married'&&step==='withdraw'?'Divorce':journeyLabel(step)),()=>read('preview_relationship_journey',{target_id:j.participant_id,step},renderJourneyPreview),true);}
 for(const c of (x.invitation_contacts??[]).filter(c=>c.eligible===false)){const p=document.createElement('p');p.textContent=c.name+': '+c.reason;$('choices').append(p);}
 for(const c of x.recorded_commitments??[])button('Inspect '+c.name+' · '+c.basis,()=>openScene(c.target_id),true);
}
function renderGoalForm(scene){try{goalFresh(scene);resetSection('Build a future together with '+scene.name,'Fictional home readiness only. Preview checks adult eligibility and independent consent without changing your world.');const send=goalForm($('choices'),scene,args=>read('preview_shared_ambition',args,renderGoalPreview));button('Preview these terms (read only)',()=>{try{goalFresh(scene);send();}catch(e){$('status').textContent=e.message;}},true);}catch(e){$('status').textContent=e.message;}}
function renderGoalPreview(x){if(x.pending){renderGoalStatus(x);return;}goalFresh(x);resetSection('Shared home goal · preview',goalPreviewText(x));if(['accept','counter','decline'].includes(x.response)&&typeof x.offer_digest==='string'&&x.terms)button(x.response==='decline'?'Record proposal and NPC decline':x.response==='counter'?'Record proposal and NPC counteroffer':'Confirm this exact proposal',()=>{try{goalFresh(x);if(confirm('Record the displayed fictional proposal and independent response? No year or money moves.'))run('shared_ambition_propose',{revision:x.revision,...goalArgs(x.terms),offer_digest:x.offer_digest});}catch(e){$('status').textContent=e.message;}},false);button('Shared goal status',()=>read('shared_ambition_status',{},renderGoalStatus),true);}
function renderGoalStatus(x){if(x.pending){resetSection('A decision is pending','No new goal decision is available. Refresh the saved life.');button('Refresh saved world',()=>run('show_life_card'),true);return;}goalFresh(x);resetSection('Build a future together',goalStatusText(x));for(const action of x.choices??[]){if(action==='preview_shared_ambition')button('Choose an existing contact to preview',()=>read('relationship_contacts',{},renderContacts),true);if(['confirm_counter','withdraw'].includes(action)&&typeof x.terms_digest==='string')button(action==='confirm_counter'?'Confirm this exact counteroffer':'Withdraw from this recorded agreement',()=>{try{goalFresh(x);if(confirm(action==='withdraw'?'Withdraw from these displayed terms? No money or year moves.':'Accept these displayed counteroffer terms? No money or year moves.'))run('shared_ambition_decide',{revision:x.revision,decision:action,terms_digest:x.terms_digest});}catch(e){$('status').textContent=e.message;}},action==='withdraw');}}

function pathSummary(path){
 if(!path)return '';
 const r=path.recent?.[0];
 const a=path.ancestral_recent?.[0];
 const num=(v,scale=1)=>Number.isFinite(v)?((v>=0?'+':'')+(v*scale).toFixed(1)):'not measured';
 const money=v=>Number.isFinite(v)?(v>=0?'+$':'−$')+Math.abs(Math.round(v)).toLocaleString('en-US'):'not measured';
 const line=r?'Last recorded year '+r.year+': '+r.title+'. Observed whole-year changes: education '+num(r.observed?.education_years)+' yr; career '+num(r.observed?.career_capital)+'; stress '+num(r.observed?.stress,100)+' points; savings '+money(r.observed?.cash)+'; debt '+money(r.observed?.debt)+'. Evidence #'+r.event_index+'.':'No measured annual decision has been recorded for this life yet.';
 return line+(a?'\\nAncestor '+a.name+', '+a.year+': '+a.title+' (evidence #'+a.event_index+').':'')+'\\nThese are observed outcomes, not proof every change was caused by one choice.';
}
function renderPlan(x,showAll=false){
 if(x.pending){resetSection('A decision is pending','Read or retry the existing decision; no new action has committed.');action('Retry pending decision','retry_pending',{job_id:x.pending.job_id});return;}
 const guide=x.guide;
 resetSection(guide?.title??'Plan the year',(guide?.moment?.headline?guide.moment.headline+goalNL+goalNL:'')+(guide?.note??x.warning??'Review the offered goals, then choose exactly one plan to advance one year.')+(x.life_path?'\\n\\n'+pathSummary(x.life_path):'')+(x.ruleset_version===1?'\\n\\n'+x.ruleset_notice:''));
 reviewPromises(x);
 const choices=x.choices??[];
 const allowed=new Set(guide?.recommended_choice_ids??[]);
 const shown=showAll||!guide?choices:choices.filter(c=>allowed.has(c.id));
 // A guide is a read-only subset of the authoritative offers. Unknown or
 // empty suggested IDs must not block real choices on older clients.
 const list=shown.length||!choices.length?shown:choices;
 for(const c of list){
  const section=document.createElement('article');section.className='plan-choice';$('choices').append(section);
  const summary=document.createElement('p');summary.textContent=(c.reason??'')+(c.tradeoff?' — '+c.tradeoff:'');section.append(summary);
  button(c.label,()=>{if(busy)return;if(confirm(promiseWarning(x)+'Use this plan and advance one fictional year?'))run('play_planned_year',{revision:x.revision,plan_id:c.id});},false,section);
 }
 if(guide&&!showAll&&list.length<choices.length)button('See all '+choices.length+' plans',()=>renderPlan(x,true),true);
 if(choices.length){
  button('Compare saving for a home and stress',()=>read('voice_plan',{objective:'home_savings',constraint:'protect_stress'},renderIntent),true);
  button('Compare career and savings',()=>read('voice_plan',{objective:'career',constraint:'protect_savings'},renderIntent),true);
 }

 if(guide?.memory_lead){
  const m=guide.memory_lead;
  button('Recall '+m.name+' · recorded '+m.year+' (evidence #'+m.event_index+')',()=>read('inspect_contact',{target_id:m.target_id,memory_year:m.year},x=>renderScene(x,m.target_id)),true);
 }
 if(guide?.moment?.contact){const c=guide.moment.contact;button('Talk to '+c.name,()=>openScene(c.target_id),true);}
 if(!choices.length&&!guide)$('story').textContent='No yearly plan is currently available.';
}
function renderIntent(x){
 const last=x.last_outcome;
 resetSection('Your goal and tradeoffs',String(x.spoken_summary??x.notice??x.error??'No current comparison.')+
   (last?goalNL+goalNL+pathSummary({recent:[last]}):'')+goalNL+(x.uncertainty??''));
 reviewPromises(x);
 for(const c of x.choices??[]){
  const section=document.createElement('article');section.className='plan-choice';$('choices').append(section);
  const line=document.createElement('p');line.textContent=c.reason+' — '+c.tradeoff;section.append(line);
  button(c.label,()=>{if(!busy&&confirm(promiseWarning(x)+'Use this exact plan and advance one fictional year?'))run('play_planned_year',{revision:x.revision,plan_id:c.id});},false,section);
 }
 button('Back to yearly choices',()=>read('year_plan',{},renderPlan),true);
}
function openScene(id,topic=''){return read('relationship_scene',{target_id:id,topic},x=>renderScene(x,id));}
function renderFamily(f){
 const by=Object.fromEntries((f.nodes??[]).map(n=>[n.id,n]));
 resetSection('Family tree',(f.nodes??[]).map(n=>n.name+' · '+n.birth_year+'–'+(n.death_year??'living')+(n.id===f.household?.spouse_id?' · spouse':'')+(n.id===f.household?.housemate_id?' · shared home':'')).join('\\n')+'\\n\\n'+(f.edges??[]).filter(e=>by[e.parent]&&by[e.child]).map(e=>by[e.parent].name+' → '+by[e.child].name).join('\\n'));
 for(const n of f.nodes??[])if(n.is_contact)button('Talk to '+n.name,()=>openScene(n.id));
}
function journalLine(e){
 const text=e.aspiration_review?.note??e.description;
 return e.year+': '+(e.title??e.kind)+' [#'+e.event_index+']'+goalNL+text+
  (e.cause?goalNL+'Earlier evidence #'+e.cause.event_index+': '+e.cause.title:'');
}
function renderJournal(x){
 resetSection('Life journal · revision '+x.revision,(x.note??'Recorded fictional history.')+'\\n\\n'+(x.events??[]).map(journalLine).join('\\n\\n'));
 button('Download this journal page',()=>{
  if(busy)return;const url=URL.createObjectURL(new Blob([JSON.stringify(x,null,2)],{type:'application/json'}));
  const a=document.createElement('a');a.href=url;a.download='aetherweave-journal-r'+x.revision+'-from-'+(x.events?.[0]?.event_index??'empty')+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 },true);
 if(x.has_more&&x.next_cursor)button('Next journal page',()=>read('life_journal',{cursor:x.next_cursor},renderJournal),true);
}
function renderRecap(x){
 resetSection('Life briefing · revision '+(x.revision??'—'),(x.note??'Read only.')+'\\n\\n'+(x.events??[]).map(journalLine).join('\\n\\n')+'\\n\\nOpen commitments:\\n'+(x.upcoming_commitments??[]).map(e=>e.contact_name+' · due '+e.due_year+' [#'+e.event_index+']').join('\\n'));
 if(x.has_more&&x.next_cursor)button('More recorded updates',()=>read('life_recap',{opt_in:true,cursor:x.next_cursor},renderRecap),true);
}
function renderAmbient(x){
 resetSection('Everyday life · revision '+x.revision,(x.enabled?'Ambient life is enabled for this year.':'Ambient life is paused or not yet enabled.')+'\\nNo year advancement, money, major relationship changes or other penalties occur while away. Moments are calculated at catch-up, never invented by chat.'+'\\n\\n'+(x.moments??[]).map(m=>m.year+' · #'+m.seq+': '+m.text).join('\\n')+(x.skipped?'\\nSome older intervals were skipped by the catch-up limit.':''));
 if(x.enabled){
  button('Collect available everyday moments',()=>{if(confirm('Collect due everyday moments? No year advances.'))run('collect_ambient',{revision:x.revision});});
  button('Pause ambient life',()=>{if(confirm('Pause everyday moments?'))run('configure_ambient',{revision:x.revision,mode:'pause'});},true);
 }else button('Enable ambient life for this year',()=>{if(confirm('Enable optional everyday moments? No year advances and major decisions remain yours.'))run('configure_ambient',{revision:x.revision,mode:'enable'});},true);
}
async function refreshConflict(message){
 $('game').hidden=true;
 try{
  render(await call('show_life_card'));
  $('status').textContent=message+' Loaded revision '+current.revision+'. Review fresh options before confirming.';
 }catch(error){
  $('status').textContent=message+' Refresh failed. '+error.message;
  $('retry-read').hidden=!$('auth').hidden;
 }
}
async function read(name,args,draw){
 if(busy)return;
 setBusy(true);const timer=progress(true);$('retry-read').hidden=true;
 try{
  const x=await call(name,args);
  if(x.epoch!==current?.epoch||(Number.isSafeInteger(x.revision)&&x.revision!==current?.revision)){
   await refreshConflict('Your saved life changed.');return;
  }
  if(x.error){
   $('status').textContent=x.error+' No decision submitted by this read.';
   $('retry-read').hidden=false;return;
  }
  draw(x);$('status').textContent='Saved world loaded. No time advanced.';
 }catch(e){
  $('game').hidden=true;
  $('status').textContent=e.message+' No decision submitted by this read.';
  $('retry-read').hidden=!$('auth').hidden;
 }finally{clearInterval(timer);setBusy(false);}
}
async function run(name,args={}){
 if(busy)return;setBusy(true);const timer=progress(name==='show_life_card');$('retry-read').hidden=true;
 try{
  const x=await call(name,args);
  const committed=x.status==='completed'&&x.card&&x.pending===null&&x.capacity&&x.epoch===x.card.epoch&&x.revision===x.card.revision;
  const card=name==='show_life_card'||committed?x:await call('show_life_card');
  render(card);
  if(goalWrites.has(name)&&!card.pending&&x.status==='completed')renderGoalStatus(await call('shared_ambition_status'));
  if(journeyWrites.has(name)&&!card.pending&&x.status==='completed')renderJourneyStatus(await call('relationship_journey_status'));
  if(name==='living_moment_decide'&&!card.pending&&x.status==='completed')renderMomentStatus(await call('living_moment_status'));
  if(name==='npc_agency_enable'&&!card.pending&&x.status==='completed')renderAgency(await call('npc_agency_status'));
  if(!card.pending&&['configure_ambient','collect_ambient'].includes(name))renderAmbient(await call('ambient_status'));
  $('status').textContent=x.status==='completed'&&card.pending?'Decision committed. Another decision is pending.':x.status==='cancelled'?'Pending decision cancelled.':x.status==='refused'?'Decision refused. The saved world is unchanged.':x.status==='already_started'?'Existing world loaded.':x.status==='no_change'?'No new everyday moments yet.':card.pending||x.status==='pending'?'Not yet committed. Retry the existing decision.':name==='show_life_card'?'Saved world loaded.':'Decision committed. Your world is saved.';
  if(x.status==='completed'&&x.card?.life_action_receipt&&x.revision===current.revision&&x.epoch===current.epoch){
   const outcome=x.card.life_action_receipt;
   for(const link of outcome.responses??[])$('story').textContent+=goalNL+actionResponseText(link);
   if(outcome.reading_hour_v1?.settled)$('story').textContent+=goalNL+readingText(outcome.reading_hour_v1);
   const task=outcome.inventory_count_v1;
   if(task?.settled)$('story').textContent+=goalNL+'Inventory job #'+task.step_index+' · Received '+goalMoney(task.task_net_cents)+
    ' after withholding '+goalMoney(task.withheld_cents)+' · Cash '+goalMoney(task.cash_before_cents)+' → '+goalMoney(task.cash_after_cents);
   const room=outcome.room_v1;
   if(room)$('story').textContent+=goalNL+(room.occupied?'Room occupied':'Room exited')+' · '+room.year+
    ' · Cash '+goalMoney(room.cash_before_cents)+' → '+goalMoney(room.cash_after_cents)+' · Payment #'+room.step_index;
   $('story').textContent+=goalNL+'Recorded #'+outcome.event_index+' · '+outcome.title+goalNL+
    Object.entries(outcome.impacts??{}).map(metricText).join(' · ');
  }
  if(x.status==='completed'&&Number.isInteger(x.before_revision)){
   $('status').textContent+=' Revision '+x.before_revision+' → '+x.after_revision+'.';
   if(current.revision!==x.after_revision)$('status').textContent+=' Now viewing revision '+current.revision+'.';
  }
  if(name==='play_planned_year'&&!card.pending&&x.card?.plan_receipt){$('status').textContent+=' The planned year completed; observed changes reflect the whole simulation year.';}
 }catch(e){
  if(e.conflict){await refreshConflict(e.message);return;}
  $('status').textContent=e.message+($('auth').hidden?' Refresh the saved world before making another decision.':'');
  // Hide all possibly stale controls until a fresh authoritative read.
  $('game').hidden=true;$('retry-read').hidden=!$('auth').hidden;
 }finally{clearInterval(timer);setBusy(false);}
}

$('export-save').onclick=async()=>{
 if(busy||!current||current.stage==='start')return;const offeredEpoch=current.epoch,offeredRevision=current.revision;setBusy(true);$('status').textContent='Preparing your save…';
 try{
  const x=await request('/save/export',{revision:offeredRevision},offeredEpoch);
  if(x.format!=='aetherweave-save'||x.version!==1||x.revision!==offeredRevision)throw new Error('Unrecognized save format');
  const url=URL.createObjectURL(new Blob([JSON.stringify(x)],{type:'application/json'}));
  const a=document.createElement('a');a.href=url;a.download='aetherweave-save-r'+x.revision+'.json';a.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);$('status').textContent='Your save file is ready to download. Keep it private.';
 }catch(e){$('status').textContent=e.message;}
 finally{setBusy(false);}
};
$('renew-save').onclick=async()=>{
 if(busy||current?.revision!==1000||!confirm('Download a backup first. Restart revision numbers and renumber paused slots? Old turn receipts expire. Fictional history and time stay unchanged.'))return;
 setBusy(true);
 try{await request('/save/renew',{revision:1000,confirmation:'RENEW'},current.epoch);render(await call('show_life_card'));}
 catch(e){$('status').textContent=e.message+' Refresh before trying again.';}
 finally{setBusy(false);}
};
$('erase').onclick=async()=>{
 if(busy||!current||current.stage==='start'||$('erase-confirm').value!=='ERASE MY WORLD'){$('status').textContent='Type ERASE MY WORLD exactly to confirm.';return;}
 const offeredEpoch=current.epoch,offeredRevision=current.revision;
 if(!confirm('Permanently erase this playtest account’s active and paused lives? A minimal generation marker is retained to reject old requests. '+($('restore')?'Download your save first if you want to keep them.':'Downloaded files cannot restore your progress here.')))return;
 setBusy(true);$('status').textContent='Erasing your game…';
 try{const r=await request('/save/erase',{revision:offeredRevision,confirmation:'ERASE MY WORLD'},offeredEpoch);
  if(r.status!=='erased')throw new Error('Erase not confirmed');
  $('erase-confirm').value='';render(await call('show_life_card'));$('status').textContent='Your active game records have been erased.';
 }catch(e){$('status').textContent=e.message+' Refresh before making another change.';$('game').hidden=true;$('retry-read').hidden=!$('auth').hidden;}
 finally{setBusy(false);}
};
if($('restore'))$('restore').onclick=async()=>{
 if(busy||!current||current.stage!=='start')return;
 const f=$('save-file').files?.[0];
 if(!f||f.size===0||f.size>1500000){$('status').textContent='Choose a JSON save file no larger than 1.5 MB.';return;}
 const offeredEpoch=current.epoch;
 if(!confirm('Restore this fictional world into your empty account? The game will refuse to overwrite any existing life.'))return;
 setBusy(true);$('status').textContent='Checking save and restoring…';$('retry-read').hidden=true;
 try{
  // Validate locally but preserve the envelope for the Worker's duplicate-key checks.
  const bytes=await f.arrayBuffer();
  let raw;
  try{
   raw=new TextDecoder('utf-8',{fatal:true}).decode(bytes);
   JSON.parse(raw);
  }catch{
   throw new Error('Choose a valid UTF-8 JSON backup. No restore request was sent.');
  }
  const result=await request('/save/import',raw,offeredEpoch);
  if(result.status!=='restored')throw new Error('Restore not confirmed');
  render(await call('show_life_card'));
  $('status').textContent='Restore complete. Your saved world is loaded.';
 }catch(e){$('status').textContent=e.message+' Refresh the saved world before making another decision.';$('game').hidden=true;$('retry-read').hidden=!$('auth').hidden;}
 finally{setBusy(false);}
};
$('goal').onclick=()=>read('shared_ambition_status',{},renderGoalStatus);
$('journey').onclick=()=>read('relationship_journey_status',{},renderJourneyStatus);
$('agency').onclick=()=>read('npc_agency_status',{},renderAgency);
$('contacts').onclick=()=>read('relationship_contacts',{},renderContacts);
$('family').onclick=()=>read('family_tree',{},renderFamily);
$('journal').onclick=()=>read('life_journal',{},renderJournal);
$('recap').onclick=()=>read('life_recap',{opt_in:true},renderRecap);
$('ambient').onclick=()=>read('ambient_status',{},renderAmbient);
$('plan').onclick=()=>read('year_plan',{},renderPlan);$('guided-open').onclick=()=>read('year_plan',{},renderPlan);
$('refresh').onclick=()=>run('show_life_card');
$('retry-read').onclick=()=>run('show_life_card');
$('start').onclick=()=>{if(confirm('Create a fresh fictional life?'))run('start_life',{seed:randomSeed()});};
$('start-seed').onclick=()=>{const i=$('seed');if(i.value!==''&&i.checkValidity()){if(confirm('Create a fresh fictional life with this seed?'))run('start_life',{seed:Number(i.value)});}else i.reportValidity();};
run('show_life_card');
`;
