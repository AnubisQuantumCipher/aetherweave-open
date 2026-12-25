// Execute the same embedded Site function on every measured movement projection.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {pathToFileURL} from 'node:url';
import {join} from 'node:path';
const {script}=await import(pathToFileURL(join(process.cwd(),'integrations/sites/native/source/web.mjs')));
const context=vm.createContext({document:{getElementById:()=>({}),querySelectorAll:()=>[]},crypto});
const marker=script.lastIndexOf("run('show_life_card');");
assert.ok(marker>0);
vm.runInContext(script.slice(0,marker),context,{timeout:3600000});
const evaluate=new vm.Script('annualMovementLines(summary)');
const data=readFileSync(join(process.argv[2],'audit.jsonl'),'utf8');
assert.ok(data.length<3000000);
const rows=data.trim().split('\n').map(x=>JSON.parse(x));
assert.ok(rows.length<=5000);
const commits=new Map(rows.filter(r=>r.rev).map(r=>[r.seed+'-'+r.rev,r]));
const seen=new Set();
let shown=0, extras=0, clears=0;
for(const r of rows){
 if(!r.movements)continue;
 const key=r.seed+'-'+r.posting_rev;
 if(seen.has(key))continue;
 seen.add(key);
 const m=r.movements,turn=commits.get(key);
 context.summary={revision:turn.rev,from_year:turn.year-1,protagonist_id:turn.actor,finances:{
  movements_v1:m,budget:turn.budget,cash_open_cents:r.opening.liquid_savings,cash_close_cents:r.closing.liquid_savings,
  debt_open_cents:r.opening.debt_principal,debt_close_cents:r.closing.debt_principal}};
 const lines=evaluate.runInContext(context);
 assert.doesNotMatch(lines.join(' '),/unavailable|undefined|NaN|not measured/);
 assert.equal(lines.length,m.entries.length+(m.entries.length?1:0)+(m.income_cleared_at_close?1:0));
 if(turn.other.some(v=>v!==0)){assert.ok(lines.length>1);extras++;}
 if(m.income_cleared_at_close){assert.match(lines.at(-1),/No cash was taken back/);clears++;}
 shown+=m.entries.length;
}
assert.deepEqual([seen.size,extras,clears],[677,266,11]);
console.log(JSON.stringify({annual:seen.size,extras,clears,shown}));
