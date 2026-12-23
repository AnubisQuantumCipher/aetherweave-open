import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const script=readFileSync(new URL('./turn.html',import.meta.url),'utf8').split('<script>')[1].split('</script>')[0];
function fixture(){
 const elements=new Map(), messages=[], timers=new Map();
 let nextTimer=0,handle;
 const node=()=>({textContent:'',children:[],replaceChildren(){this.children=[];},append(x){this.children.push(x);},addEventListener(type,action){this[type]=action;}});
 const el=id=>{if(!elements.has(id))elements.set(id,node());return elements.get(id);};
 const parent={postMessage:m=>messages.push(m)};
 vm.runInNewContext(script,{
  document:{getElementById:el,createElement:node,documentElement:{scrollHeight:360}},
  window:{addEventListener:(_,listener)=>{handle=listener;}},parent,
  setTimeout:fn=>{const id=++nextTimer;timers.set(id,fn);return id;},
  clearTimeout:id=>timers.delete(id)
 });
 const send=data=>handle({source:parent,data:{jsonrpc:'2.0',...data}});
 return {el,messages,send,timers,expire(){for(const [id,fn] of [...timers]){timers.delete(id);fn();}}};
}
const flush=()=>new Promise(r=>setImmediate(r));
const card={stage:'playing',name:'Synthetic Mira',year:2001,age:6,revision:2,epoch:'initial',story:'Recorded world',choices:[]};
const f=fixture();
assert.equal(f.messages[0].method,'ui/initialize');
f.send({id:f.messages[0].id,result:{}});
await flush();
const load=f.el('buttons').children.find(x=>x.textContent==='Load saved life');
assert.ok(load,'Global dashboard entry without an initial tool result must offer a real read');
const open=load.click();
const read=f.messages.at(-1);
assert.equal(read.params.name,'show_life_card');
assert.deepEqual(JSON.parse(JSON.stringify(read.params.arguments)),{});
f.send({id:read.id,result:{structuredContent:{card}}});
await open;
assert.equal(f.el('title').textContent,card.name);
assert.match(f.el('when').textContent,/2001/);
assert.equal(f.messages.filter(x=>x.method==='tools/call').length,1);

const nohost=fixture();nohost.expire();await flush();
assert.match(nohost.el('story').textContent,/ChatGPT|Dot/);
assert.match(nohost.el('story').textContent,/saved life|same Site|same signed-in/i);
assert.equal(nohost.messages.filter(x=>x.method==='tools/call').length,0);

const malformed=fixture();malformed.send({id:malformed.messages[0].id,result:{}});await flush();
malformed.send({method:'ui/notifications/tool-result',params:{structuredContent:{unknown:true}}});
assert.ok(malformed.el('buttons').children.some(x=>x.textContent==='Load saved life'));
assert.equal(malformed.messages.filter(x=>x.method==='tools/call').length,0);

const late=fixture();late.send({method:'ui/notifications/tool-result',params:{structuredContent:{card}}});
late.send({id:late.messages[0].id,result:{}});await flush();
assert.equal(late.el('title').textContent,card.name,'Initialization must not overwrite already recorded tool result');
assert.equal(late.messages.filter(x=>x.method==='tools/call').length,0);
console.log('PASS dashboard standalone entry, exact read-only recovery, no-host explanation, unsupported notification, and late initialization');
const child=fixture();child.send({id:child.messages[0].id,result:{}});await flush();
child.send({method:'ui/notifications/tool-result',params:{structuredContent:{contact_id:'parent',name:'Known parent',alive:true,revision:1,year:2000,reply:'Hello',choices:[],invitation_blocker:'Your character must be a living adult.',shared_goal_participant_blocker:'Two distinct known living adult participants required'}}});
assert.ok(!child.el('buttons').children.some(x=>/Preview inviting|preview shared goal/.test(x.textContent)));
assert.match(child.el('legacy').textContent,/Invitation unavailable: Your character must be a living adult/);
const missing=fixture();missing.send({id:missing.messages[0].id,result:{}});await flush();
missing.send({method:'ui/notifications/tool-result',params:{structuredContent:{contact_id:'unknown',name:'Known person',alive:true,revision:1,year:2000,reply:'Hello',choices:[]}}});
assert.ok(!missing.el('buttons').children.some(x=>/Preview inviting|preview shared goal/.test(x.textContent)));
const textOnly=fixture();textOnly.send({id:textOnly.messages[0].id,result:{}});await flush();
textOnly.send({method:'ui/notifications/tool-result',params:{content:[{type:'text',text:JSON.stringify({card})}]}});
assert.equal(textOnly.el('title').textContent,card.name);
console.log('PASS exact JSON text fallback, conservative missing eligibility, and age-five refusal');
