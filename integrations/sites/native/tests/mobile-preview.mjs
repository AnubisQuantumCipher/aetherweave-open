// Disposable LOCAL fixture only. Never copy this test adapter into a deployed Worker.
// No real identity, credentials, external connections, or upstream game data.
if(process.argv[2]!=='--synthetic-test-only')throw Error('Explicit synthetic-test-only flag required');
import {Miniflare} from 'miniflare';
import fs from 'node:fs';
import http from 'node:http';
const dir='build/worker';
const names=['index.js','dashboard.mjs','web.mjs','pilot-limits.mjs','native-engine.mjs','registry.mjs','pyodide.mjs','pyodide.asm.mjs',...fs.readdirSync(dir+'/assets').filter(p=>p.endsWith('.wasm')||p.endsWith('.bin')).map(p=>'assets/'+p)];
const modules=names.map(p=>({type:p.endsWith('.wasm')?'CompiledWasm':p.endsWith('.bin')?'Data':'ESModule',path:p,contents:fs.readFileSync(dir+'/'+p)}));
const mf=new Miniflare({modules,compatibilityDate:'2026-07-01',compatibilityFlags:['nodejs_compat'],d1Databases:['DB']});
const db=await mf.getD1Database('DB');
for(const f of fs.readdirSync('source').filter(n=>/^\d{4}_.+\.sql$/.test(n)).sort())for(const q of fs.readFileSync('source/'+f,'utf8').split('--> statement-breakpoint'))if(q.trim())await db.prepare(q.trim()).run();
const origin='http://127.0.0.1:8789';
const server=http.createServer(async(req,res)=>{try{
 if(req.headers.host!=='127.0.0.1:8789'||!['GET','POST'].includes(req.method)){res.writeHead(403);res.end();return;}
 const u=new URL(req.url,origin);
 if(u.origin!==origin||!['/','/game.js','/play','/mcp','/save/export','/save/import'].includes(u.pathname)){res.writeHead(404);res.end();return;}
 let chunks=[],n=0;
 for await(const c of req){n+=c.length;if(n>1500000){res.writeHead(413);res.end();return;}chunks.push(c);}
 // Only two fixed synthetic players are supported. This adapter never
 // accepts a real visitor identity and must remain loopback-only.
 const identity=req.headers['x-aetherweave-test-owner']??'synthetic-local-browser-a';
 if(!['synthetic-local-browser-a','synthetic-local-browser-b'].includes(identity)){res.writeHead(403);res.end();return;}
 const headers={'oai-authenticated-user-id':identity};
 if(req.method==='POST'){if(req.headers.origin!==origin){res.writeHead(403);res.end();return;}headers.Origin=origin;headers['Content-Type']='application/json';if(typeof req.headers['x-aetherweave-epoch']==='string')headers['X-AetherWeave-Epoch']=req.headers['x-aetherweave-epoch'];if(typeof req.headers['mcp-method']==='string')headers['Mcp-Method']=req.headers['mcp-method'];}
 const response=await mf.dispatchFetch(u.href,{method:req.method,headers,...(req.method==='POST'?{body:Buffer.concat(chunks)}:{})});
 res.writeHead(response.status,{'Content-Type':response.headers.get('content-type')||'text/plain','Cache-Control':'no-store'});res.end(Buffer.from(await response.arrayBuffer()));
 }catch(e){res.writeHead(500);res.end(String(e));}});
server.listen(8789,'127.0.0.1',()=>console.log('SYNTHETIC ONLY',origin));
process.on('SIGTERM',async()=>{server.close();await mf.dispose();});
