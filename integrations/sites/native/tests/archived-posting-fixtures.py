"""Derive disposable exact natural succession fixtures; no user data."""
import json, sys
from pathlib import Path
from test_archived_posting import ArchivedPosting, HEIR, FOUNDER
from test_outing_context import act, digest, engine, world
from history_pages import pack, unpack
if not __debug__: raise RuntimeError("Assertions required")
out=Path(sys.argv[1]); out.mkdir(parents=True,exist_ok=False)
ArchivedPosting.setUpClass()
c=ArchivedPosting
assert digest(c.raw)=="a47252ca9b7f9544464b578e59acb5629dc48ef841e7a07926bc95cfe812d72b"
assert digest(unpack(c.cp))=="797a5468fcae5a6736275c30d43e86fd2ebe89ab7ecca3aa43d0ab0016b0677c"
args=dict(kind="everyday",parameters=dict(actions=[dict(kind="pay_bill",subject="communications",minutes=15,amount_cents=4500)],budget_cents=4500))
q=engine.inspect(c.cp,operation="preview_life_action",args=args)
r=act(c.cp,84,"life_action_decide",dict(args,offer_digest=q["offer_digest"]))
idx=r["card"]["life_action_receipt"]["event_index"]-1
renew=json.loads(unpack(c.cp));active=json.loads(renew["active"]);active["revision"]=1000
renew["active"]=json.dumps(active,ensure_ascii=False,separators=(",",":"))
rcp=pack(json.dumps(renew,ensure_ascii=False,separators=(",",":")))
for rev,cp in ((82,c.dead),(83,c.pending),(84,c.cp),(85,r["checkpoint"]),(1000,rcp)):
 raw=unpack(cp)
 card=engine.validate_portable(cp,rev)
 assert engine.validate_portable(raw,rev)==card
 (out/f"s{rev}.cp").write_text(cp);(out/f"s{rev}.raw").write_text(raw)
 (out/f"s{rev}.card").write_text(json.dumps(card,ensure_ascii=False,separators=(",",":")))
(out/"expected.json").write_text(json.dumps({"heir_payment_event":idx,"founder":FOUNDER,"heir":HEIR}))
print("PASS generated synthetic r82-85 exact succession and explicit renewal fixture; not live saves")
