"""Independent synthetic adversarial tests for M1 mandatory financial authority.

Run from any dir with AETHER_SOURCE absolute path of exact candidate.
No live files, network, actual user state, or data-dir discovery.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import sqlite3
import sys
from decimal import Decimal, ROUND_HALF_EVEN
from pathlib import Path

import pytest

ROOT = Path(os.environ.get("AETHER_SOURCE", Path(__file__).resolve().parents[1])).resolve()
sys.path[:0] = [str(ROOT/"integrations/sites/native/source"), str(ROOT/"integrations/chatgpt"), str(ROOT/"src")]
from aetherweave import authority
from aetherweave.models.finances import FinancesState
from aetherweave.models import ActionIntent, WorldState
from aetherweave.simulation.engine import create_initial_world, default_director
from aetherweave.agents.base import AgentBase
from continuity import SessionStore
import engine_case
import decisions
import headless_api

MONEY = ("liquid_savings", "real_estate_value", "depreciating_assets", "debt_principal", "annual_income")
CAP = 10**12

def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()

def encode(s):
    return json.dumps(s, ensure_ascii=False, separators=(",", ":"))

def apply(action, args, cp=None, rev=0, *, refusal=False, checksum=None):
    return engine_case.apply({"job_id":"synthetic-only", "action":action, "args":args,
        "base_revision":rev, "checkpoint":cp,
        "checkpoint_sha256":None if cp is None else (checksum or digest(cp))}, report_refusal=refusal)

def split(cp):
    blob = json.loads(cp)
    return blob, json.loads(blob["active"])

def cents(value):
    return int((Decimal(str(value))*100).to_integral_value(rounding=ROUND_HALF_EVEN))

def assert_mirrors(world):
    for cid, c in world["characters"].items():
        f = c["finances"]
        mirror = f["money_cents"]
        assert set(mirror) == set(MONEY), cid
        for key in MONEY:
            assert type(mirror[key]) is int and 0 <= mirror[key] <= CAP, (cid,key)
            assert Decimal(str(f[key])) == Decimal(mirror[key])/100, (cid,key, f[key], mirror[key])

def start(seed=42):
    return apply("start_life",{"seed":seed})

def write_raw_fixture(fixture, path):
    blob, _ = split(fixture)
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE aetherweave_alpha_v1 (id INTEGER PRIMARY KEY CHECK(id=1),data TEXT NOT NULL)")
        db.execute("CREATE TABLE aetherweave_paused_v1 (id INTEGER PRIMARY KEY CHECK(id=1),data TEXT NOT NULL)")
        db.execute("INSERT INTO aetherweave_alpha_v1 VALUES (1,?)",(blob["active"],))
        if blob["paused"] is not None:
            db.execute("INSERT INTO aetherweave_paused_v1 VALUES (1,?)",(blob["paused"],))

def raw_rows(path):
    with sqlite3.connect(path) as db:
        a = db.execute("SELECT data FROM aetherweave_alpha_v1").fetchone()
        p = db.execute("SELECT data FROM aetherweave_paused_v1").fetchone()
        return a[0], p[0] if p else None

@pytest.mark.parametrize("version",["v0.7.0","v0.7.1","v0.10.0"])
def test_legacy_read_exact_and_year_migrates_active_only(tmp_path, version):
    fixture=json.loads((ROOT/"integrations/sites/native/tests"/f"legacy-{version}-checkpoint.json").read_text())
    cp=fixture["checkpoint"]
    assert digest(cp)==fixture["checkpoint_sha256"]
    before, active=split(cp)
    path=tmp_path/"synthetic.sqlite"
    write_raw_fixture(cp,path)
    prior=raw_rows(path)
    store=SessionStore(str(path))
    with store.session() as state:
        assert state.revision == fixture["revision"]
    assert raw_rows(path)==prior
    card=engine_case.validate_portable(cp,fixture["revision"])
    assert card["revision"]==fixture["revision"] and card["year"]==fixture["year"]
    # Ambient is not a gameplay/financial mutation. Legacy money cannot
    # silently change in an otherwise read-equivalent ambient transition.
    ambient=apply("ambient_transition",{"revision":fixture["revision"],"mode":"enable","authoritative_now":1800000000},cp,fixture["revision"])
    amb_blob, amb_active=split(ambient["checkpoint"])
    assert amb_blob["paused"]==before["paused"]
    assert WorldState.model_validate(amb_active["world"]).model_dump_json()==WorldState.model_validate(active["world"]).model_dump_json()
    nxt=apply("play_one_year",{"revision":fixture["revision"],"choice_id":"drift"},cp,fixture["revision"])
    out,new_active=split(nxt["checkpoint"])
    assert out["paused"]==before["paused"]
    assert new_active["world"]["current_year"]==active["world"]["current_year"]+1
    assert_mirrors(new_active["world"])
    assert engine_case.validate_portable(nxt["checkpoint"],fixture["revision"]+1)["revision"]==fixture["revision"]+1

def test_current_exact_mirrors_and_detached_transport():
    state=start()
    cp=state["checkpoint"]
    rev=state["card"]["revision"]
    assert_mirrors(split(cp)[1]["world"])
    nxt=apply("play_one_year",{"revision":rev,"choice_id":"drift"},cp,rev)
    assert_mirrors(split(nxt["checkpoint"])[1]["world"])
    assert nxt["card"]["revision"]==rev+1
    assert apply("play_one_year",{"revision":rev,"choice_id":"drift"},cp,rev)["checkpoint"]==nxt["checkpoint"]
    with pytest.raises((ValueError,RuntimeError)):
        apply("play_one_year",{"revision":rev+1,"choice_id":"drift"},cp,rev)
    with pytest.raises((ValueError,RuntimeError)):
        apply("play_one_year",{"revision":rev,"choice_id":"drift"},cp,rev,checksum="0"*64)

def rewrite_fin(cp, edit, *, paused=False):
    blob,active=split(cp)
    if paused:
        archive=json.loads(blob["paused"])
        life=next(iter(archive["lives"].values()))
        world=life["world"]
    else:
        world=active["world"]
    f=world["characters"][world["protagonist_id"]]["finances"]
    edit(f)
    if paused:
        blob["paused"]=encode(archive)
    else:
        blob["active"]=encode(active)
    return encode(blob)

ATTACKS=[
 lambda f:f["money_cents"].__setitem__("liquid_savings",True),
 lambda f:f["money_cents"].__setitem__("annual_income",1.1),
 lambda f:f["money_cents"].__setitem__("annual_income",-1),
 lambda f:f["money_cents"].__setitem__("annual_income",CAP+1),
 lambda f:f["money_cents"].pop("annual_income"),
 lambda f:f["money_cents"].__setitem__("fabricated",0),
 lambda f:f.__setitem__("liquid_savings",float(f["liquid_savings"])+0.01),
 lambda f:f["money_cents"].__setitem__("liquid_savings",f["money_cents"]["liquid_savings"]+1),
]
@pytest.mark.parametrize("paused",[False,True])
@pytest.mark.parametrize("edit",ATTACKS)
def test_mirror_tampering_rehashed_refused(edit,paused):
    state=start()
    newer=apply("new_life",{"seed":43,"revision":1},state["checkpoint"],1)
    cp=rewrite_fin(newer["checkpoint"],edit,paused=paused)
    with pytest.raises((ValueError,RuntimeError)):
        engine_case.validate_portable(cp,2)
    with pytest.raises((ValueError,RuntimeError)):
        apply("play_one_year",{"revision":2,"choice_id":"drift"},cp,2)

class UnloggedCredit(AgentBase):
    name="synthetic-unlogged-credit"
    def __init__(self, both=True, die=False):
        super().__init__()
        self.both=both; self.die=die
    def tick(self,world,year,rng_factory):
        f=world.protagonist().finances
        # Adversarial injection without calling a financial posting helper.
        object.__setattr__(f,"liquid_savings",f.liquid_savings+1.00)
        if self.both and getattr(f,"money_cents",None) is not None:
            f.money_cents["liquid_savings"] += 100
        if self.die:
            raise RuntimeError("synthetic interruption")
        return []

@pytest.mark.parametrize("both,die",[(False,False),(True,False),(True,True)])
def test_direct_unjournaled_credit_rollback(both,die):
    world=create_initial_world(42)
    before=world.model_dump_json()
    director=default_director(world)
    director.register(UnloggedCredit(both,die))
    with pytest.raises((ValueError,RuntimeError)):
        director.run_year()
    assert world.model_dump_json()==before

def test_local_storage_stale_and_untracked_financial_change(tmp_path,monkeypatch):
    from aetherweave.persistence import store as io
    monkeypatch.setattr(io,"get_data_dir",lambda:tmp_path)
    world=create_initial_world(42)
    path=io.save_world(world,"synthetic-a")
    before=path.read_bytes()
    left=io.load_world("synthetic-a");right=io.load_world("synthetic-a")
    f=left.protagonist().finances
    # Force internally coherent balances without the actual authority.
    object.__setattr__(f,"liquid_savings",f.liquid_savings+1.0)
    if getattr(f,"money_cents",None) is not None: f.money_cents["liquid_savings"]+=100
    with pytest.raises((io.SaveError,ValueError,RuntimeError)): io.save_world(left,"synthetic-a")
    assert path.read_bytes()==before
    fresh=io.load_world("synthetic-a")
    default_director(fresh).run_year()
    io.save_world(fresh,"synthetic-a")
    committed=path.read_bytes()
    default_director(right).run_year()
    with pytest.raises((io.SaveError,ValueError,RuntimeError)): io.save_world(right,"synthetic-a")
    assert path.read_bytes()==committed

@pytest.mark.parametrize("operation,args,expected",[
 ("money_post",(0,1,0),1),("money_post",(CAP-1,1,0),CAP),("money_post",(1,0,1),0),
 ("money_transfer",(12500,1000,5000),(7500,6000)),
 ("money_transfer",(1,CAP-1,1),(0,CAP)),
])
def test_scalar_money_boundaries(operation,args,expected):
    assert getattr(authority,operation)(*args)==expected

@pytest.mark.parametrize("operation,args",[
 ("money_post",(True,1,0)),("money_post",(0,False,0)),("money_post",(0,1.0,0)),
 ("money_post",(0,-1,0)),("money_post",(CAP,1,0)),("money_post",(0,0,1)),("money_post",(5,1,1)),
 ("money_transfer",(100,0,0)),("money_transfer",(10,0,11)),("money_transfer",(10,CAP,1)),
 ("money_transfer",(1,0,True)),("money_transfer",(1,0,1.0)),("money_transfer",(1,-1,1)),
])
def test_scalar_money_invalid(operation,args):
    with pytest.raises((ValueError,RuntimeError)):
        getattr(authority,operation)(*args)

class TamperedPosting(AgentBase):
    name="synthetic-posting-tamper"
    def __init__(self,mode):
        super().__init__()
        self.mode=mode
    def tick(self,world,year,rng_factory):
        f=world.protagonist().finances
        f.post("liquid_savings",credit=100)
        assert f._money_journal
        receipt=f._money_journal[-1]
        assert receipt[0]=="post"
        if self.mode=="missing":
            f._money_journal.pop()
        elif self.mode=="wrong-source":
            broken=list(receipt);broken[2]+=1;f._money_journal[-1]=tuple(broken)
        elif self.mode=="wrong-successor":
            broken=list(receipt);broken[-1]+=1;f._money_journal[-1]=tuple(broken)
        elif self.mode=="replay":
            f._money_journal.append(receipt)
        return []

@pytest.mark.parametrize("mode",["missing","wrong-source","wrong-successor","replay"])
def test_missing_or_tampered_posting_receipt_rolls_back(mode):
    world=create_initial_world(42)
    before=world.model_dump_json()
    director=default_director(world)
    director.register(TamperedPosting(mode))
    with pytest.raises((ValueError,RuntimeError)):
        director.run_year()
    assert world.model_dump_json()==before

class TamperedPair(AgentBase):
    name="synthetic-transfer-tamper"
    def __init__(self,mode):
        super().__init__(); self.mode=mode
    def tick(self,world,year,rng_factory):
        donor=world.protagonist().finances
        others=[c for c in world.characters.values() if not c.is_protagonist]
        recipient=others[0].finances
        donor.post("liquid_savings",credit=500)
        donor.transfer_to(recipient,100,donor_id=world.protagonist_id,recipient_id=others[0].id)
        assert donor._money_journal[-1][0]=="donor" and recipient._money_journal[-1][0]=="recipient"
        if self.mode=="missing-donor":
            donor._money_journal.pop()
        elif self.mode=="missing-recipient":
            recipient._money_journal.pop()
        elif self.mode=="wrong-recipient-id":
            broken=list(recipient._money_journal[-1]);broken[3]=others[1].id;recipient._money_journal[-1]=tuple(broken)
        elif self.mode=="wrong-recipient-result":
            broken=list(recipient._money_journal[-1]);broken[-1]+=1;recipient._money_journal[-1]=tuple(broken)
        return []

@pytest.mark.parametrize("mode",["missing-donor","missing-recipient","wrong-recipient-result","wrong-recipient-id"])
def test_pair_receipt_corruption_rolls_back(mode):
    world=create_initial_world(42)
    before=world.model_dump_json()
    director=default_director(world)
    director.register(TamperedPair(mode))
    with pytest.raises((ValueError,RuntimeError)):
        director.run_year()
    assert world.model_dump_json()==before

@pytest.mark.parametrize("value",[-0.01,1e30,True,float("inf"),float("nan")])
@pytest.mark.parametrize("paused",[False,True])
def test_legacy_money_admission_invalid_bounds(value,paused):
    fixture=json.loads((ROOT/"integrations/sites/native/tests/legacy-v0.7.0-checkpoint.json").read_text())
    cp=rewrite_fin(fixture["checkpoint"],lambda f:f.__setitem__("liquid_savings",value),paused=paused)
    with pytest.raises((ValueError,RuntimeError)): engine_case.validate_portable(cp,fixture["revision"])
    with pytest.raises((ValueError,RuntimeError)): apply("play_one_year",{"revision":fixture["revision"],"choice_id":"drift"},cp,fixture["revision"])


def test_relationship_exact_transfer_on_legacy_active_only():
    # Start from public historical synthetic data so arbitrary fixture
    # modifications are admitted as legacy state, never forged current receipts.
    fixture=json.loads((ROOT/"integrations/sites/native/tests/legacy-v0.7.1-checkpoint.json").read_text())
    envelope,active=split(fixture["checkpoint"])
    w=active["world"]; prot=w["characters"][w["protagonist_id"]]
    w["current_year"]=prot["birth_year"]+18
    prot["finances"]["liquid_savings"]=125.005
    from aetherweave.simulation import living_relationships as rel
    staged=WorldState.model_validate(w)
    target=rel.contacts(staged)[0]["id"]
    w["characters"][target]["finances"]["liquid_savings"]=10.005
    envelope["active"]=encode(active)
    cp=encode(envelope)
    # Historical halfway values tie to even, then exact 50-dollar gift.
    result=apply("relationship_interact",{"revision":fixture["revision"],"target_id":target,"action":"gift_support","evidence":None},cp,fixture["revision"])
    after,active2=split(result["checkpoint"]);w2=active2["world"]
    assert_mirrors(w2)
    assert after["paused"]==envelope["paused"]
    assert w2["current_year"]==w["current_year"]
    assert w2["characters"][w["protagonist_id"]]["finances"]["money_cents"]["liquid_savings"]==7500
    assert w2["characters"][target]["finances"]["money_cents"]["liquid_savings"]==6000

@pytest.mark.parametrize("version",["v0.7.0","v0.10.0"])
def test_legacy_resume_preserves_original_world_before_financial_action(version):
    fixture=json.loads((ROOT/"integrations/sites/native/tests"/f"legacy-{version}-checkpoint.json").read_text())
    envelope,active=split(fixture["checkpoint"])
    archived=json.loads(envelope["paused"])["lives"]
    slot=int(next(iter(archived)))
    prior=archived[str(slot)]["world"]
    result=apply("resume_life",{"revision":fixture["revision"],"slot":slot},fixture["checkpoint"],fixture["revision"])
    moved, selected=split(result["checkpoint"])
    assert WorldState.model_validate(selected["world"]).model_dump_json()==WorldState.model_validate(prior).model_dump_json()
    paused=json.loads(moved["paused"])["lives"][str(fixture["revision"])]["world"]
    assert WorldState.model_validate(paused).model_dump_json()==WorldState.model_validate(active["world"]).model_dump_json()
    next_result=apply("play_one_year",{"revision":fixture["revision"]+1,"choice_id":"drift"},result["checkpoint"],fixture["revision"]+1)
    next_envelope,next_active=split(next_result["checkpoint"])
    assert next_envelope["paused"]==moved["paused"]
    assert_mirrors(next_active["world"])


def test_inheritance_and_share_settle_estate_exactly_once():
    from aetherweave.models import Character,Relationship
    world=create_initial_world(42)
    parent=world.protagonist()
    world.current_year=2061
    parent.death_year=2060
    for i in range(2):
        cid="synthetic-heir-"+str(i)
        world.characters[cid]=Character(id=cid,name="Synthetic Heir "+str(i),birth_year=2030+i)
        world.graph.upsert(Relationship(from_id=parent.id,to_id=cid,affection=80.,trust=80.,
            last_interact_year=2031,salience=2.5,history=[{"year":2030+i,"kind":"parent_child","delta_aff":0.,"delta_trust":0.,"summary":"synthetic"}]))
    active={"world":world.model_dump(mode="json"),"revision":1,"story":"synthetic death","legacy":None,"favor":None}
    w=active["world"]
    # Construct expressly historical input; an imported owner may supply
    # their fictional balances, but no current posting evidence is forged.
    for c in w["characters"].values():
        c["finances"].pop("money_cents",None)
        occupation=c["career"].get("current_occupation")
        if occupation: occupation.pop("income_cents",None)
    w["characters"][parent.id]["finances"].update(liquid_savings=100.0,real_estate_value=600.0,depreciating_assets=300.0,debt_principal=100.0,annual_income=0.0)
    w["characters"]["synthetic-heir-0"]["finances"]["liquid_savings"]=10.0
    w["characters"]["synthetic-heir-1"]["finances"]["liquid_savings"]=5.0
    cp=encode({"active":encode(active),"paused":None})
    result=apply("continue_as_heir",{"revision":1,"heir_id":"synthetic-heir-0"},cp,1)
    _,a=split(result["checkpoint"]);after=a["world"]
    assert_mirrors(after)
    def vals(cid):
        return after["characters"][cid]["finances"]["money_cents"]
    assert a["legacy"]["inherited_cents"]==45000
    assert vals(parent.id)["liquid_savings"]==0
    assert vals(parent.id)["real_estate_value"]==25000
    assert vals(parent.id)["depreciating_assets"]==30000
    assert vals(parent.id)["debt_principal"]==10000
    assert vals("synthetic-heir-0")["liquid_savings"]==46000
    assert after["current_year"]==2061
    assert after["event_log"]==w["event_log"]
    res2=apply("choose_legacy",{"revision":2,"choice_id":"share"},result["checkpoint"],2)
    _,a2=split(res2["checkpoint"]);f=a2["world"]["characters"]
    assert f["synthetic-heir-0"]["finances"]["money_cents"]["liquid_savings"]==41500
    assert f["synthetic-heir-1"]["finances"]["money_cents"]["liquid_savings"]==5000
    assert a2["world"]["current_year"]==2061
    with pytest.raises((ValueError,RuntimeError)):
        apply("choose_legacy",{"revision":3,"choice_id":"share"},res2["checkpoint"],3)


@pytest.mark.parametrize("mode",["ordinary","death_short_circuit"])
def test_sandbox_author_unlogged_money_cannot_fold_into_seal(tmp_path,monkeypatch,mode):
    from aetherweave.persistence import store as io
    from aetherweave import mcp_server
    from aetherweave.simulation.action_classifier import ClassifiedAction
    monkeypatch.setattr(io,"get_data_dir",lambda:tmp_path)
    world=create_initial_world(42)
    path=io.save_world(world,"synthetic-author")
    before=path.read_bytes()
    original=ClassifiedAction.apply_mutations
    def injected(self,w):
        original(self,w)
        f=w.protagonist().finances
        object.__setattr__(f,"liquid_savings",f.liquid_savings+1)
        if f.money_cents is not None:
            f.money_cents["liquid_savings"]+=100
    monkeypatch.setattr(ClassifiedAction,"apply_mutations",injected)
    phrase="I die peacefully" if mode=="death_short_circuit" else "donate to charity for the homeless shelter"
    with pytest.raises((ValueError,RuntimeError)):
        mcp_server.author_event(life_id="synthetic-author",description=phrase,sandbox_confirmed=True)
    assert path.read_bytes()==before


@pytest.mark.parametrize("debt,deficit,expected",[
    (0,0,(0,0)),
    (0,1,(1,1)),
    (0,1_200_001,(1_200_000,1_200_000)),
    (2_999_999,100,(3_000_000,1)),
    (3_000_000,1_200_000,(3_000_000,0)),
    (3_000_001,100,(3_000_001,0)),
    (CAP,CAP,(CAP,0)),
])
def test_consumer_credit_exact_annual_and_stock_limits(debt,deficit,expected):
    assert authority.consumer_borrow(debt,deficit)==expected

@pytest.mark.parametrize("debt,deficit",[(True,100),(0,False),(0,1.1),(-1,10),(0,-1),(CAP+1,0),(0,CAP+1)])
def test_consumer_credit_invalid_inputs_refused(debt,deficit):
    with pytest.raises((ValueError,RuntimeError)):
        authority.consumer_borrow(debt,deficit)
