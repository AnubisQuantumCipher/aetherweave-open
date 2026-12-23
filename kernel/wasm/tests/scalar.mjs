const LO=-(1n<<63n),HI=(1n<<63n)-1n;
const exportsWanted=["aw_advance_field","aw_collect_field","aw_money_borrow_field","aw_money_move_field","aw_money_post_field","aw_transfer_check","aw_turn_check"];
const kinds=new Map([["start",0n],["new",1n],["resume",2n],["year",3n],["same",4n],["tick",5n],["hold",6n]]);
const denied=()=>({returncode:1,stdout:"DENY\n",stderr:""});
function parse(s){
 if(typeof s!=="string"||s.length>20||!(/^(?:0|[1-9][0-9]*|-[1-9][0-9]*)$/u.test(s)))throw new Error("noncanonical i64");
 const n=BigInt(s);if(n<LO||n>HI)throw new Error("i64 overflow");return n;
}
export function verifyModule(module){
 if(!(module instanceof WebAssembly.Module))throw new Error("static compiled module required");
 if(WebAssembly.Module.imports(module).length!==0)throw new Error("unexpected import");
 const e=WebAssembly.Module.exports(module);
 if(e.some(x=>x.kind!=="function")||e.map(x=>x.name).sort().join(",")!==exportsWanted.join(","))throw new Error("unexpected exports");
}
export function evaluate(module,args){
 if(!Array.isArray(args)||args.length<1||args.length>6||typeof args[0]!=="string")return denied();
 const op=args[0];let v;
 try{v=args.slice(1).map(parse)}catch{return denied()}
 if(!(((kinds.has(op)||op==="money_post"||op==="money_transfer"||op==="money_borrow")&&v.length===3)||(op==="collect"&&v.length===4)||((op==="annual"||op==="nonannual")&&v.length===4)||(op==="transfer"&&v.length===5)))return denied();
 verifyModule(module);
 const e=new WebAssembly.Instance(module,{}).exports; // fresh memory per request
 let result;
 if(op==="annual"||op==="nonannual")result=e.aw_turn_check(op==="annual"?0n:1n,...v);
 else if(op==="transfer")result=e.aw_transfer_check(...v);
 else{
  const rows=op==="collect"?[0n,1n,2n,3n].map(f=>e.aw_collect_field(...v,f)):[0n,1n].map(f=>op==="money_post"?e.aw_money_post_field(...v,f):op==="money_transfer"?e.aw_money_move_field(...v,f):op==="money_borrow"?e.aw_money_borrow_field(...v,f):e.aw_advance_field(kinds.get(op),...v,f));
  if(rows.every(x=>x===-1n))return denied();
  if(rows.some(x=>typeof x!=="bigint"||x<0n))throw new Error("invalid scalar result");
  return {returncode:0,stdout:"M0 "+rows.map(String).join(" ")+"\n",stderr:""};
 }
 if(result===0n)return denied();
 if(result===1n)return {returncode:0,stdout:"ALLOW\n",stderr:""};
 throw new Error("invalid check result");
}
