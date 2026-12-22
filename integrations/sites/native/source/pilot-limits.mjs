/* Fixed pilot bounds, not a paid-capacity or unlimited-service promise. */
export const MAX_PILOT_ACCOUNTS=100;
export const MAX_PILOT_REQUESTS_PER_HOUR=360;
function validOwner(owner){if(typeof owner!=="string"||!owner.length||owner.length>256||owner.startsWith("fixture:"))throw Error("Authentication required");}
export async function admitPlayer(db,owner){
 validOwner(owner);
 // A prior player (including imported worlds) can continue. New admissions
 // are serialized by the database's write statement, not an in-memory count.
 await db.prepare("INSERT OR IGNORE INTO pilot_accounts(owner) SELECT ? WHERE EXISTS(SELECT 1 FROM players WHERE owner=?) OR (SELECT COUNT(*) FROM pilot_accounts) < ?").bind(owner,owner,MAX_PILOT_ACCOUNTS).run();
 const row=await db.prepare("SELECT owner FROM pilot_accounts WHERE owner=?").bind(owner).first();
 if(!row)throw Error("This limited playtest is full. Existing players can still continue.");
}
export async function allowPilotRequest(db,owner,now=Date.now()){
 validOwner(owner);
 if(!Number.isFinite(now)||now<0)throw Error("Invalid server time");
 const bucket=Math.floor(now/3600000);
 // One conditional write per expensive/mutating request. Refresh uses server
 // time only, so client-supplied values cannot replenish capacity.
 const r=await db.prepare("INSERT INTO pilot_rate(owner,bucket,requests) VALUES(?,?,1) ON CONFLICT(owner) DO UPDATE SET bucket=excluded.bucket,requests=CASE WHEN pilot_rate.bucket<excluded.bucket THEN 1 ELSE pilot_rate.requests+1 END WHERE pilot_rate.bucket<excluded.bucket OR (pilot_rate.bucket=excluded.bucket AND pilot_rate.requests<?)").bind(owner,bucket,MAX_PILOT_REQUESTS_PER_HOUR).run();
 if(r.meta?.changes!==1)throw Error("Playtest request limit reached. Try again next hour.");
}
