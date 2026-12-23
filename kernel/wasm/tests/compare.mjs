import fs from 'node:fs';import assert from 'node:assert/strict';import {evaluate,verifyModule} from './scalar.mjs';
const module=new WebAssembly.Module(fs.readFileSync(process.argv[2]));
verifyModule(module);
const rows=fs.readFileSync(process.argv[3],'utf8').trimEnd().split('\n').map(x=>JSON.parse(x));
const counts={};for(const x of rows){
 const actual=evaluate(module,x.args);
 assert.deepEqual(actual,{returncode:x.returncode,stdout:x.stdout,stderr:x.stderr},JSON.stringify(x.args));
 const key=x.args[0]??"<none>";counts[key]=(counts[key]??0)+1;
}
for(const args of [["annual",1,2017,79,80],["year","2017","9223372036854775808","0"],["collect","0","72057594037927936","0","0"],["year","2017","-0","0"],["year","2017","01","0"],["year","2017","+"+"1","0"],["year","2017","1e0","0"],["year","2017","1","0n"],["year","2017","1","0\n"]])assert.equal(evaluate(module,args).returncode,1);
console.log("PASS Node native/Wasm parity",rows.length,JSON.stringify(counts),"plus exact-i64 hostile controls");
