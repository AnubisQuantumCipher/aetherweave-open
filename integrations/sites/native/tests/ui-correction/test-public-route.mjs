import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
// v0.19 adds standalone dashboard recovery and conservative contact eligibility.
// Both metadata variants must serve the exact independently hashed new dashboard.
// The former v0.16-v0.17 dashboard blob was c9b6ead48ed2709508010d37ab360670161dc86e.
const expected='8cbf84daa0a2a27b64e3d0f705a3a717349a81de';
const strict=r=>r?.resultType==="complete"&&r.ttlMs===0&&r.cacheScope==="private";
let count=0;
for(const kind of ["public"]){
 const versions={};
 for(const version of ["baseline","candidate"]){
  const worker=(await import('./'+version+'.mjs')).default;
  const request=async(method,params={})=>{
   const req=new Request("https://synthetic.invalid/mcp",{method:"POST",headers:{"Content-Type":"application/json","Mcp-Method":method},body:JSON.stringify({jsonrpc:"2.0",id:1,method,params})});
   const response=await worker.fetch(req,{}); assert.equal(response.headers.get("cache-control"),"no-store"); return await response.json();
  };
  const discovery=(await request('server/discover')).result, tools=(await request('tools/list')).result, resources=(await request('resources/list')).result;
  const uri=resources.resources[0].uri;
  assert.ok(tools.tools.some(t=>t.name==='open_dashboard'&&t._meta.ui.resourceUri===uri));
  for(const name of ['show_life_card','relationship_scene','relationship_contacts','family_tree','chronicle_summary']){
   assert.ok(tools.tools.find(t=>t.name===name)?.annotations.readOnlyHint);
   assert.equal(tools.tools.find(t=>t.name===name)._meta,undefined);
  }
  const cr=resources.resources.find(r=>r.uri==='ui://aetherweave/chronicle.html').uri;
  const ct=tools.tools.find(t=>t.name==='render_chronicle');
  assert.equal(ct._meta.ui.resourceUri,cr);assert.equal(ct.annotations.readOnlyHint,true);
  const cv=(await request('resources/read',{uri:cr})).result.contents[0];
  assert.equal(cv.mimeType,'text/html;profile=mcp-app');assert.match(cv.text,/The Living Chronicle/);
  assert.deepEqual(cv._meta.ui.csp,{connectDomains:[],resourceDomains:[]});
  const data=(await request('resources/read',{uri})).result, card=data.contents[0];
  assert.equal(card.mimeType,'text/html;profile=mcp-app'); assert.deepEqual(card._meta.ui.csp,{connectDomains:[],resourceDomains:[]});
  const bytes=Buffer.from(card.text,'utf8'); assert.equal(createHash('sha1').update('blob '+bytes.length+'\0').update(bytes).digest('hex'),expected);
  const invalid=await request('resources/read',{uri:'ui://aetherweave/unknown'});
  assert.equal(invalid.error.code,-32602);
  if(version==='baseline'){
   assert.ok(!strict(discovery)&&!strict(tools)&&!strict(resources)&&!strict(data));assert.equal(discovery.capabilities.extensions,undefined);
  } else {
   assert.ok([discovery,tools,resources,data].every(strict)); assert.deepEqual(discovery.capabilities.extensions["io.modelcontextprotocol/ui"],{});
   versions.candidate={uri,card,tools:tools.tools,resources:resources.resources};
  }
  if(version==='baseline')versions.baseline={uri,card,tools:tools.tools,resources:resources.resources};
 }
 assert.deepEqual(versions.baseline,versions.candidate,"Metadata fix must not alter dashboard, tool descriptors, historical URI or CSP");
 count++;
 console.log(kind+": baseline defects reproduced, candidate envelopes valid, card/URI/tool schema/CSP unchanged");
}
console.log("PASS public source: "+count+" checks; synthetic metadata routes only; no game engine invoked");
