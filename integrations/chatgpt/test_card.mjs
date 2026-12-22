import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const html = readFileSync(new URL("./turn.html", import.meta.url), "utf8");
const script = html.split("<script>")[1].split("</script>")[0];
const elements = new Map();
const messages = [];
const node = () => ({
  textContent:"", children:[],
  replaceChildren(){this.children=[];},
  append(item){this.children.push(item);},
  addEventListener(type, action){this[type]=action;}
});
const el = id => {
  if (!elements.has(id)) elements.set(id,node());
  return elements.get(id);
};
const parent = { postMessage: message => messages.push(message) };
let handle;
vm.runInNewContext(script,{
  document:{getElementById:el,createElement:node,documentElement:{scrollHeight:360}},
  window:{addEventListener:(_, listener) => {handle=listener;}},
  parent, setTimeout, clearTimeout,
});
const initial = messages.at(-1);
assert.equal(initial.method,"ui/initialize");
const reply = (result, id) => handle({source:parent,data:{jsonrpc:"2.0",id,result}});
const notify = structuredContent => handle({source:parent,data:{
  jsonrpc:"2.0",method:"ui/notifications/tool-result",params:{structuredContent},
}});
reply({},initial.id);
await new Promise(resolve=>setImmediate(resolve));
assert(messages.some(m=>m.method==="ui/notifications/initialized"));
notify({stage:"start"});
assert.equal(el("buttons").children[0].textContent,"Start a life");
const starting=el("buttons").children[0].click();
const start=messages.at(-1);
assert.equal(start.params.name,"start_life");
reply({structuredContent:{stage:"playing",revision:1,name:"Alex",year:2000,age:5,
  story:"<b>Literal text</b>",choices:[{id:"social",label:"Spend time with friends"}]}},start.id);
await starting;
assert.equal(el("story").textContent,"<b>Literal text</b>");
const playing=el("buttons").children[0].click();
const play=messages.at(-1);
assert.equal(play.params.arguments.choice_id,"social");
assert.equal(play.params.arguments.revision,1);
reply({structuredContent:{stage:"ended",revision:2,name:"Alex",year:2001,age:5,
  story:"A life ends.",heirs:[{id:"child-1",name:"Riley"}]}},play.id);
await playing;
const carrying=el("buttons").children[0].click();
const carry=messages.at(-1);
assert.equal(carry.params.name,"continue_as_heir");
assert.equal(carry.params.arguments.heir_id,"child-1");
reply({structuredContent:{stage:"legacy",revision:3,name:"Riley",year:2001,age:20,
  story:"The world continues.",choices:[],legacy:{parent_name:"Alex",death_year:2000,
  inherited_cents:24000,memory:{title:"A family dinner",year:1998},
  choices:[{id:"share",label:"Give my sibling a share"}]}}},carry.id);
await carrying;
assert.match(el("legacy").textContent,/A family dinner \(1998\)/);
const resolving=el("buttons").children[0].click();
const resolve=messages.at(-1);
assert.equal(resolve.params.name,"choose_legacy");
assert.equal(resolve.params.arguments.revision,3);
reply({structuredContent:{stage:"playing",revision:4,name:"Riley",year:2001,age:20,
  story:"The world continues.",choices:[]}},resolve.id);
await resolving;
assert.equal(el("title").textContent,"Riley");
assert.equal(el("story").textContent,"The world continues.");
notify({stage:"favor",revision:5,name:"Riley",year:2004,age:23,story:"A sibling remembers.",
  favor:{sibling:"Morgan",cents:30000,reason:{year:2001,description:"Riley shared the inheritance."},
    choices:[{id:"accept",label:"Accept the help"},{id:"decline",label:"Thank them and decline"}]}});
assert.match(el("legacy").textContent,/Morgan offers .*2001: Riley shared the inheritance/);
const answering=el("buttons").children[1].click();
const answer=messages.at(-1);
assert.equal(answer.params.name,"answer_family_offer");
assert.equal(answer.params.arguments.choice_id,"decline");
assert.equal(answer.params.arguments.revision,5);
reply({structuredContent:{stage:"playing",revision:6,name:"Riley",year:2004,age:23,
  story:"You thanked Morgan and declined the fictional offer.",choices:[]}},answer.id);
await answering;
assert.match(el("story").textContent,/declined/);
console.log("PASS: simulated host bridge, menu, heir and source-linked offer buttons.");
notify({stage:"playing",revision:12,name:"Riley",year:2048,age:31,choices:[],can_start_new:true});
const creating=el("buttons").children.at(-1).click();
const fresh=messages.at(-1);
assert.equal(fresh.params.name,"new_life");
assert.equal(fresh.params.arguments.revision,12);
reply({structuredContent:{stage:"playing",revision:13,name:"Kai",year:2000,age:5,choices:[],
  paused:[{slot:12,name:"Riley",year:2048}],can_start_new:true}},fresh.id);
await creating;
const resumeButton=el("buttons").children.at(-1);
assert.match(resumeButton.textContent,/Resume Riley/);
const resuming=resumeButton.click();
const resume=messages.at(-1);
assert.equal(resume.params.name,"resume_life");
assert.equal(resume.params.arguments.slot,12);
assert.equal(resume.params.arguments.revision,13);
reply({structuredContent:{stage:"playing",revision:14,name:"Riley",year:2048,age:31,choices:[]}},resume.id);
await resuming;
assert.equal(el("title").textContent,"Riley");
console.log("PASS: new and resume actions carry the displayed revision and slot.");
