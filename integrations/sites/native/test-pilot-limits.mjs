import {Miniflare} from "miniflare";
import fs from "node:fs";
import assert from "node:assert/strict";
import {admitPlayer,allowPilotRequest,MAX_PILOT_ACCOUNTS,MAX_PILOT_REQUESTS_PER_HOUR} from "./source/pilot-limits.mjs";
const mf=new Miniflare({modules:true,script:"export default {fetch(){return new Response('test')}}",compatibilityDate:"2026-07-01",d1Databases:["DB"]});
try {
 const db=await mf.getD1Database("DB");
 for(const f of ["0000_players.sql","0001_pilot_limits.sql","0002_owner_incarnations.sql"])for(const q of fs.readFileSync("source/"+f,"utf8").split("--> statement-breakpoint"))if(q.trim())await db.prepare(q.trim()).run();
 await assert.rejects(admitPlayer(db,""));
 await Promise.all(Array.from({length:MAX_PILOT_ACCOUNTS},(_,i)=>admitPlayer(db,"owner-"+i)));
 const count=await db.prepare("SELECT count(*) AS n FROM pilot_accounts").first();
 assert.equal(count.n,MAX_PILOT_ACCOUNTS);
 await admitPlayer(db,"owner-0");
 await assert.rejects(admitPlayer(db,"owner-extra"),/full/);
 const now=3600000*100;
 // Real D1 writes: exactly the configured maximum within the server-side bucket.
 const outcomes=await Promise.allSettled(Array.from({length:MAX_PILOT_REQUESTS_PER_HOUR+1},()=>allowPilotRequest(db,"owner-0",now)));
 assert.equal(outcomes.filter(x=>x.status==="fulfilled").length,MAX_PILOT_REQUESTS_PER_HOUR);
 await allowPilotRequest(db,"owner-1",now);
 await assert.rejects(allowPilotRequest(db,"owner-0",now),/limit/);
 await allowPilotRequest(db,"owner-0",now+3600000);
 console.log("PASS: real D1 pilot admission cap, authenticated owner enforcement, concurrent quota and bucket rollover.");
}finally {await mf.dispose()}
