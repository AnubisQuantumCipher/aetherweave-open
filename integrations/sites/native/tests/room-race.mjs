import assert from 'node:assert/strict';

export async function roomRace(request,state,epoch,db,owner){
 for(let revision=5;revision<19;revision++){
  const turn=(await request(true,'play_one_year',{epoch,revision,choice_id:'drift'})).result;
  assert.equal(turn.revision,revision+1);
 }
 const catalog=(await request(true,'life_action_catalog')).result;
 const room=catalog.kinds[0].availability.contracts.room_v1;
 const args={kind:'everyday',parameters:{budget_cents:120000,
  actions:[{kind:'rent_room_v1',subject:room.location_id,minutes:30,amount_cents:0}]}};
 const before=await state();
 const offer=(await request(true,'preview_life_action',args)).result;
 assert.equal(offer.quoted_cents,120000);
 assert.deepEqual(await state(),before);
 const write={...args,revision:19,epoch,offer_digest:offer.offer_digest};
 const [web,chat]=await Promise.all([request(true,'life_action_decide',write),request(false,'life_action_decide',write)]);
 const receipts=[web.result,chat.structuredContent].filter(r=>r?.card?.life_action_receipt);
 // Both surfaces may receive the same idempotent completion.
 assert.ok(receipts.length>=1);
 const job=await db.prepare("SELECT job_id,result_sha256,status FROM jobs WHERE owner=? AND base_revision=?").bind(owner,19).first();
 assert.equal(job.status,'completed');
 for(const reply of receipts){
  assert.equal(reply.job_id,job.job_id);
  assert.equal(reply.checkpoint_sha256,job.result_sha256);
  assert.deepEqual(reply.card.life_action_receipt.room_v1,offer.room_v1);
 }
 const current=(await request(true,'life_action_catalog')).result.kinds[0].availability.contracts.room_v1;
 assert.equal(current.cash_cents,room.cash_cents-120000);
 assert.equal(current.occupied,true);
 const after=await state();
 assert.equal(after.revision,20);
 assert.equal((await request(false,'life_action_decide',write)).isError,true);
 assert.deepEqual(await state(),after);
 const settled=(await request(false,'play_one_year',{epoch,revision:20,choice_id:'drift'})).structuredContent;
 const b=settled.card.year_summary.finances.budget;
 assert.equal(b.rent_step_index,offer.room_v1.step_index);
 assert.equal(b.essential_cents+120000,b.full_essential_cents);
 assert.equal((await state()).revision,21);
 console.log('PASS Site/MCP room race, repeated confirmation and annual credit');
}
