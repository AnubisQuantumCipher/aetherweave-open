"""Exercise actual released headless engine decisions against candidate kernel.
Uses only local synthetic fixtures. This is a shadow check, not a live authority.
"""
from pathlib import Path
import hashlib
import json
import sys
import unittest

root = Path(__file__).resolve().parents[1]
game_root = Path(sys.argv.pop(1)).resolve()
sys.path[:0] = [str(root), str(game_root/'integrations/sites/native/source'),
                str(game_root/'integrations/chatgpt'), str(game_root/'src')]
from authority_boundary import check, decimal_text_to_cents
import engine_case
import headless_api
from continuity import Session

def apply(action,args,old=None):
    oldrev=old["card"]["revision"] if old else 0
    cp=old["checkpoint"] if old else None
    job={"job_id":"synthetic","action":action,"args":args,"base_revision":oldrev,
         "checkpoint":cp,"checkpoint_sha256":hashlib.sha256(cp.encode()).hexdigest() if cp else None}
    return engine_case.apply(job)

class ActualEngine(unittest.TestCase):
    def test_annual_and_ambient(self):
        state=apply("start_life",{"seed":42})
        for _ in range(4):
            nxt=apply("play_one_year",{"revision":state["card"]["revision"],"choice_id":"drift"},state)
            o,n=state["card"],nxt["card"]
            self.assertTrue(check("annual",o["year"],n["year"],o["revision"],n["revision"]))
            self.assertFalse(check("annual",o["year"],n["year"]+1,o["revision"],n["revision"]))
            self.assertFalse(check("annual",o["year"],n["year"],o["revision"],o["revision"]))
            state=nxt
        o=state["card"]
        nxt=apply("ambient_transition",{"revision":o["revision"],"mode":"enable","authoritative_now":1_800_000_000},state)
        n=nxt["card"]
        self.assertTrue(check("nonannual",o["year"],n["year"],o["revision"],n["revision"]))
        self.assertFalse(check("nonannual",o["year"],n["year"]+1,o["revision"],n["revision"]))
        self.assertEqual(json.loads(json.loads(state["checkpoint"])["active"])["world"],json.loads(json.loads(nxt["checkpoint"])["active"])["world"])
    def test_real_support_transfer(self):
        state=apply("start_life",{"seed":42})
        data=json.loads(state["checkpoint"])
        active=Session.model_validate_json(data["active"])
        w=active.world
        from aetherweave.simulation import living_relationships as rel
        target=rel.contacts(w)[0]["id"]
        w.current_year=w.protagonist().birth_year+18
        w.protagonist().finances.set_cents("liquid_savings",12500)
        w.characters[target].finances.set_cents("liquid_savings",1000)
        data["active"]=active.payloads()[0]
        state["checkpoint"]=json.dumps(data,separators=(",",":"))
        # Re-read actual card so synthetic fixture's age/year are consistent.
        token=headless_api.current.set(active)
        try:state["card"]=headless_api.show_life_card()
        finally:headless_api.current.reset(token)
        nxt=apply("relationship_interact",{"revision":state["card"]["revision"],"target_id":target,"action":"gift_support","evidence":None},state)
        after=Session.model_validate_json(json.loads(nxt["checkpoint"])["active"]).world
        cents=lambda value: decimal_text_to_cents(json.dumps(value))
        d,r=cents(w.protagonist().finances.liquid_savings),cents(w.characters[target].finances.liquid_savings)
        nd,nr=cents(after.protagonist().finances.liquid_savings),cents(after.characters[target].finances.liquid_savings)
        self.assertEqual((d,r,nd,nr),(12500,1000,7500,6000))
        self.assertTrue(check("transfer",d,r,5000,nd,nr))
        self.assertFalse(check("transfer",d,r,5000,nd,nr+1))
        self.assertFalse(check("transfer",d,r,5000,nd+1,nr-1))
    def test_adapter_refuses_unsupported(self):
        for x in (0.1,True,"1.001","1e3","NaN","-1","1e99","+1", "10000000001"):
            with self.assertRaises(ValueError):decimal_text_to_cents(x)
        self.assertEqual(decimal_text_to_cents("125.0"),12500)
        self.assertFalse(check("annual",2017,2018,79,80,executable=root/"does_not_exist"))
        self.assertFalse(check("annual",2017,2018,True,80))
if __name__=="__main__":unittest.main()
