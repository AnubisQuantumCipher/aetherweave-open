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
 vm.runInNewContext(source,{
  document:{getElementById:el,createElement:node,documentElement:{scrollHeight:500}},
  window:{addEventListener:(_,h)=>receive=h},parent,
  setTimeout:fn=>{timers.set(++n,fn);return n;},clearTimeout:id=>timers.delete(id)
 });
 const send=(d,src=parent)=>receive({source:src,data:{jsonrpc:'2.0',...d}});
 return {el,messages,send,expire(){for(const [id,fn] of [...timers]){timers.delete(id);fn();}}};
}
const base={format:'aetherweave-chronicle-v1',view:'life',fictional:true,read_only:true,revision:4,stage:'saved',name:'Synthetic <script>',year:2001,age:21,life_status:'alive',birth_year:1980,death_year:null};
const h=host();assert.equal(h.messages[0].method,'ui/initialize');
h.send({id:1,result:{}});
h.send({method:'ui/notifications/tool-result',params:{structuredContent:base}},{});
assert.equal(h.el('title').textContent,'');
h.send({method:'ui/notifications/tool-result',params:{structuredContent:base}});
assert.equal(h.el('title').textContent,base.name);
assert.match(h.el('identity').textContent,/revision 4/);
assert.equal(h.messages.filter(m=>m.method==='tools/call').length,0);
const click=label=>h.el('tabs').children.find(b=>b.textContent===label).click();
click('Family');
const a=h.messages.at(-1);assert.equal(a.params.name,'chronicle_summary');assert.equal(a.params.arguments.view,'family');
const family={...base,view:'family',family:{nodes:[{id:'p',name:'Parent',birth_year:1950,death_year:null},{id:'n',name:base.name,birth_year:1980,is_player:true,death_year:null}],edges:[{parent:'p',child:'n'}]}};
h.send({id:a.id,result:{content:[{type:'text',text:JSON.stringify(family)}]}});
const flattened=n=>[n.textContent,...n.children.flatMap(flattened)];
assert.ok(flattened(h.el('body')).includes('Recorded parents: Parent'));
click('Life threads');
const b=h.messages.at(-1);h.send({id:b.id,result:{structuredContent:{...base,view:'threads',open_commitments:[{contact_name:'Contact',event_index:7,due_year:2002,recorded_year:2001}],recent_relationship_events:[],npc_goals:[],shared_goal:null,relationship_journey:null}}});
assert.ok(flattened(h.el('body')).includes('Contact · Due 2002'));
click('Finances');const c=h.messages.at(-1);
h.send({id:c.id,result:{structuredContent:{...base,view:'finances',financial_basis:'canonical_cents',balances:{liquid_savings:123456},net_worth_cents:123456}}});
assert.ok(flattened(h.el('body')).includes('$1,234.56'));
click('Life');const d=h.messages.at(-1);
h.send({id:d.id,result:{content:[{type:'text',text:'Invented prose'}]}});
assert.match(h.el('status').textContent,/same view in text/);
assert.ok(flattened(h.el('body')).includes('$1,234.56'));
assert.ok(h.messages.filter(m=>m.method==='tools/call').every(m=>m.params.name==='chronicle_summary'));
const missing=host();missing.expire();assert.match(missing.el('status').textContent,/connection unavailable/);
assert.equal(missing.messages.filter(m=>m.method==='tools/call').length,0);
console.log('PASS Chronicle synthetic host: initialization, no automatic reads, source isolation, exact JSON fallback, read-only views, malformed response and absent host');
