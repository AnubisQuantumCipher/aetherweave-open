import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
const source=readFileSync(new URL('./chronicle.html',import.meta.url),'utf8').split('<script>')[1].split('</script>')[0];

function host(){
 const dom=new Map(),messages=[],timers=new Map();
 let n=0,receive;
 const node=()=>({textContent:'',className:'',children:[],append(x){this.children.push(x);},replaceChildren(){this.children=[];},addEventListener(type,handler){this[type]=handler;}});
 const el=id=>{if(!dom.has(id))dom.set(id,node());return dom.get(id);};
 const parent={postMessage:m=>messages.push(m)};
 const doc={scrollHeight:500,dataset:{}};
 vm.runInNewContext(source,{
  document:{getElementById:el,createElement:node,documentElement:doc},
  window:{addEventListener:(_,h)=>receive=h},parent,
  setTimeout:fn=>{timers.set(++n,fn);return n;},clearTimeout:id=>timers.delete(id)
 });
 const send=(d,src=parent)=>receive({source:src,data:{jsonrpc:'2.0',...d}});
 return {el,messages,send,doc,expire(){for(const [id,fn] of [...timers]){timers.delete(id);fn();}}};
}
const base={format:'aetherweave-chronicle-v1',view:'life',fictional:true,read_only:true,revision:4,stage:'saved',name:'Synthetic <script>',year:2001,age:21,life_status:'alive',birth_year:1980,death_year:null};
const flattened=n=>[n.textContent,...n.children.flatMap(flattened)];
function loaded(view,fixture){
 const h=host();assert.equal(h.messages[0].method,'ui/initialize');h.send({id:1,result:{hostContext:{theme:'dark'}}});assert.equal(h.doc.dataset.theme,'dark');
 h.send({method:'ui/notifications/tool-result',params:{structuredContent:fixture}},{});assert.equal(h.el('title').textContent,'');
 h.send({method:'ui/notifications/tool-result',params:{content:[{type:'text',text:JSON.stringify(fixture)}]}});
 assert.equal(h.el('title').textContent,base.name);assert.match(h.el('identity').textContent,/revision 4/);
 assert.equal(h.messages.filter(m=>m.method==='tools/call').length,0);
 assert.deepEqual(h.el('actions').children.map(b=>b.textContent),['Refresh this view']);
 h.send({method:'ui/notifications/host-context-changed',params:{theme:'light'}});assert.equal(h.doc.dataset.theme,'light');
 h.el('actions').children[0].click();const r=h.messages.find(m=>m.method==='tools/call');assert.equal(r.params.name,'chronicle_summary');assert.equal(r.params.arguments.view,view);
 h.send({id:r.id,result:{structuredContent:fixture}});assert.match(h.el('identity').textContent,/revision 4/);
 assert.ok(h.messages.filter(m=>m.method==='tools/call').every(m=>m.params.name==='chronicle_summary'&&m.params.arguments.view===view));
 return h;
}
const life=loaded('life',base);assert.ok(flattened(life.el('body')).includes('Age 21 · Alive'));
const family=loaded('family',{...base,view:'family',family:{protagonist_id:'n',nodes:[{id:'p',name:'Parent',birth_year:1950,death_year:null},{id:'n',name:base.name,birth_year:1980,is_player:true,death_year:null}],edges:[{parent:'p',child:'n'}]}});
assert.ok(flattened(family.el('body')).includes('Recorded parents'));
assert.ok(flattened(family.el('body')).includes('Parent'));assert.ok(flattened(family.el('body')).includes('Explore all 1 recorded links'));
const threads=loaded('threads',{...base,view:'threads',open_commitments:[{contact_name:'Contact',event_index:7,due_year:2002,recorded_year:2001}],recent_relationship_events:[],npc_goals:[],shared_goal:null,relationship_journey:null});
assert.ok(flattened(threads.el('body')).includes('Due 2002'));
assert.ok(flattened(threads.el('body')).includes('Promise recorded 2001 · Evidence #7'));
const money=loaded('finances',{...base,view:'finances',financial_basis:'canonical_cents',balances:{liquid_savings:123456},net_worth_cents:123456});
assert.ok(flattened(money.el('body')).includes('$1,234.56'));
money.el('actions').children[0].click();const d=money.messages.filter(m=>m.method==='tools/call').at(-1);
money.send({id:d.id,result:{structuredContent:base}});assert.match(money.el('status').textContent,/same view in text/);
assert.ok(flattened(money.el('body')).includes('$1,234.56'));
const missing=host();missing.expire();assert.match(missing.el('status').textContent,/connection unavailable/);
assert.equal(missing.messages.filter(m=>m.method==='tools/call').length,0);
console.log('PASS Chronicle focused cards: exact source, host theme change, single current-view refresh, JSON fallback, malformed/wrong view refusal, absent host, no automatic reads');
