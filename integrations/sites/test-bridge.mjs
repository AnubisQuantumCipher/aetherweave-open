import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import {sign,createPrivateKey} from 'node:crypto';
import {spawnSync} from 'node:child_process';
import worker,{callTool} from './worker/index.js';
const base=process.cwd(); const engineRoot=process.argv[2];
const key=createPrivateKey(readFileSync(process.argv[3]));
const sig=(s)=>sign(null,Buffer.from(s),key).toString('base64');
const sqlite=new DatabaseSync(':memory:');sqlite.exec(readFileSync('drizzle/0000_players.sql','utf8'));sqlite.exec(readFileSync('drizzle/0001_imports.sql','utf8'));
class D1Statement {
 constructor(sql,args=[]){this.sql=sql;this.args=args;}
 bind(...args){return new D1Statement(this.sql,args)}
 async first(){return sqlite.prepare(this.sql).get(...this.args)??null}
 async all(){return {results:sqlite.prepare(this.sql).all(...this.args)}}
 async run(){const r=sqlite.prepare(this.sql).run(...this.args);return {meta:{changes:Number(r.changes)}}}
}
const db={prepare:s=>new D1Statement(s),async batch(stmts){sqlite.exec('BEGIN IMMEDIATE');try{const r=[];for(const s of stmts)r.push(await s.run());sqlite.exec('COMMIT');return r}catch(e){sqlite.exec('ROLLBACK');throw e}}};
const owner='fixture-player-A',other='fixture-player-B';
const call=(name,args={},who=owner)=>callTool(db,who,name,args);
async function refused(fn,pattern){await assert.rejects(fn,pattern);}
async function execute(jobId){
 const input=await call('runner_input',{job_id:jobId,signature:sig('aetherweave/input/v1\n'+jobId)});
 const p=spawnSync('python3',['-B','runner/execute.py','--game-root',engineRoot],{input:JSON.stringify(input),encoding:'utf8',maxBuffer:3_000_000,timeout:30_000});if(p.status!==0)throw Error(p.stderr);
 const payload=p.stdout.trim();const result=JSON.parse(payload);
 const signature=sig('aetherweave/commit/v1\n'+payload);
 await refused(()=>call('runner_commit',{payload,signature: sig('wrong')}),/signature/);
 const out=await call('runner_commit',{payload,signature});
 assert.equal(out.status,'completed');assert.equal(out.revision,input.base_revision+1);return {result,payload,signature};
}
const start=await call('show_life_card');assert.equal(start.card.revision,0);assert.equal(sqlite.prepare('select count(*) as n from players').get().n,0);console.log('PASS read-only empty world');
const first=await call('start_life',{seed:92341});assert.equal(first.status,'pending');assert.equal((await call('show_life_card')).card.revision,0);console.log('PASS queued not fabricated');
assert.equal((await call('start_life',{seed:92341})).job_id,first.job_id);
await refused(()=>call('start_life',{seed:5}),/different queued decision/);console.log('PASS identical retry idempotent; conflicting decision refused');
await refused(()=>call('runner_input',{job_id:first.job_id,signature:sig('aetherweave/input/v1\n'+first.job_id)},other),/No pending/);console.log('PASS cross-player private job refused');
const a=await execute(first.job_id);assert.equal(a.result.card.revision,1);const {card}=await call('show_life_card');assert.equal(card.revision,1);assert.equal(card.name,a.result.card.name);console.log('PASS actual Python engine starts fresh life',card.name,card.year);
assert.equal((await call('runner_commit',{payload:a.payload,signature:a.signature})).revision,1);console.log('PASS repeated signed commit idempotent');
const next=await call('play_one_year',{revision:1,choice_id:card.choices[0].id});await refused(()=>call('play_one_year',{revision:1,choice_id:'drift'}),/different queued/);const b=await execute(next.job_id);
assert.equal(b.result.card.year,card.year+1);assert.equal(b.result.card.revision,2);console.log('PASS actual engine advances exactly one year');
await refused(()=>call('play_one_year',{revision:1,choice_id:'drift'}),/Stale/);console.log('PASS stale turn rejected');
const otherCard=await call('show_life_card',{},other);assert.equal(otherCard.card.stage,'start');console.log('PASS second player remains fresh');
const missingAuth=await worker.fetch(new Request('https://example.invalid/mcp',{method:'POST',body:JSON.stringify({jsonrpc:'2.0',id:1,method:'tools/call',params:{name:'show_life_card',arguments:{}}})}),{DB:db});assert.equal(missingAuth.status,401);console.log('PASS unauthenticated tool rejected');
const fixture='f'.repeat(32);
async function service(payload, valid=true) {
 const raw=JSON.stringify(payload);const signature=sig(valid?"aetherweave/service/v1\n"+raw:"bad");
 const response=await worker.fetch(new Request('https://example.invalid/runner',{method:'POST',body:JSON.stringify({payload:raw,signature})}),{DB:db});
 return {status:response.status,body:await response.json()};
}
assert.equal((await service({method:"fixture_start",fixture,seed:1},false)).status,403);
const sr=await service({method:"fixture_start",fixture,seed:1});
assert.equal(sr.status,200);const task=sr.body.result.job_id;
const sInput=await service({method:"job_input",job_id:task});assert.equal(sInput.status,200);assert.equal(sInput.body.result.base_revision,0);
assert.equal((await call('show_life_card',{},other)).card.stage,"start");
console.log("PASS signed service endpoint; unsigned refusal and fixture isolation");
const importer='fixture-importer';const imp=await call('prepare_existing_life_import',{},importer);
await refused(()=>call('start_life',{seed:1},importer),/import pending/);
const imported=await service({method:"import_existing",ticket:imp.ticket,checkpoint:b.result.checkpoint,card:b.result.card,source_sha256:"a".repeat(64)});
assert.equal(imported.status,200);assert.equal((await call('show_life_card',{},importer)).card.revision,2);
assert.equal((await call('show_life_card',{},importer)).card.year,card.year+1);
await refused(()=>call('prepare_existing_life_import',{},importer),/exists/);console.log("PASS import preserves revision, blocks conflicting start and replacement");
const recap=await call("recap_life",{},importer);assert.equal(recap.revision,2);
const history=await call("read_life_history",{},importer);assert.equal(history.revision,2);assert.ok(history.events.length<=6);
console.log("PASS committed recap and bounded historical events");

console.log('Local bridge and Python engine passed.');
const cancelled=await call('start_life',{seed:92341},other);
const abort={job_id:cancelled.job_id,base_revision:0,confirmed:true};
await refused(()=>call('cancel_pending',abort),/Reservation changed/);
await refused(()=>call('cancel_pending',{...abort,confirmed:false},other),/Confirm/);
assert.equal((await call('cancel_pending',abort,other)).status,'cancelled');
const replacement=await call('start_life',{seed:92341},other);
assert.notEqual(cancelled.job_id,replacement.job_id);
async function signed(result,who){
 const payload=JSON.stringify(result);
 return call('runner_commit',{payload,signature:sig('aetherweave/commit/v1\n'+payload)},who);
}
await refused(()=>signed({...a.result,job_id:cancelled.job_id},other),/Unknown job/);
await refused(()=>signed({...a.result,job_id:replacement.job_id,card:{...a.result.card,name:'Mismatch'}},other),/disagree/);
assert.equal((await call('show_life_card',{},other)).card.revision,0);
assert.equal((await signed({...a.result,job_id:replacement.job_id},other)).revision,1);
await refused(()=>call('cancel_pending',{...abort,job_id:replacement.job_id},other),/Reservation changed/);
console.log('PASS signed late completion and card mismatch rejected, new attempt has fresh identity');

const space='synthetic-cancelled-import';
const orphan=await call('prepare_existing_life_import',{},space);
const cancelImport={ticket:orphan.ticket,confirmed:true};
await refused(()=>call('cancel_pending_import',cancelImport,other),/Import changed/);
await refused(()=>call('cancel_pending_import',{...cancelImport,confirmed:false},space),/Confirm/);
assert.equal((await call('cancel_pending_import',cancelImport,space)).status,'cancelled');
const late=await service({method:"import_existing",ticket:orphan.ticket,checkpoint:b.result.checkpoint,card:b.result.card,source_sha256:"a".repeat(64)});
assert.notEqual(late.status,200);
assert.equal((await call('show_life_card',{},space)).card.revision,0);
assert.equal((await call('start_life',{seed:900},space)).status,'pending');
await refused(()=>call('cancel_pending_import',{ticket:imp.ticket,confirmed:true},importer),/Import changed/);
console.log('PASS cancelled import cannot arrive late, completed import cannot be cancelled');
