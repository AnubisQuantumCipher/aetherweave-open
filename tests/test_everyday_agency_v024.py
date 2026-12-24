"""Independent synthetic fixtures; confirms exact same-year plans and replay."""
import pytest

from aetherweave.models.state import Character, WorldState
from aetherweave.models.career import Occupation
from aetherweave.models.health import Condition
from aetherweave.models.money import verify_transition as verify_money
from aetherweave.simulation import everyday_agency as agency


def fixture(seed=42):
    p=Character(id="p",name="Person",birth_year=1980,is_protagonist=True)
    world=WorldState(seed=seed,current_year=2000,protagonist_id="p",characters={"p":p},schema_version=2)
    p.finances.post("liquid_savings",credit=10_000_000)
    p.finances.post("debt_principal",credit=100_000)
    p.health.stress_load=.4
    p.career.human_capital=65.
    p.career.current_occupation=Occupation(title="junior developer",sector="tech",income=60000.,
                                            income_unit="usd",income_cents=6_000_000)
    p.skills["programming"]=4.
    p.education_record.years_attended=16
    return world


def step(kind,subject="",minutes=60,amount_cents=0):
    return dict(kind=kind,subject=subject,minutes=minutes,amount_cents=amount_cents)


def execute(world,actions,budget=0):
    q=agency.preview(world,actions,budget)
    before=world.model_copy(deep=True)
    receipt=agency.decide(world,actions,budget,q["offer_digest"])
    verify_money(before,world)
    agency.verify_transition(before,world,agency.ACTION,
        dict(actions=actions,budget_cents=budget,offer_digest=q["offer_digest"]))
    assert world.current_year==before.current_year
    assert world.event_log[:len(before.event_log)]==before.event_log
    agency.validate_committed_world(WorldState.model_validate_json(world.model_dump_json()))
    return q,receipt


def test_composed_real_state_and_no_time_advance():
    w=fixture()
    actions=[step("exercise"),step("practice","programming",90),step("hobby","painting"),step("rest",minutes=120)]
    raw=w.model_dump_json()
    q=agency.preview(w,actions,0)
    assert raw==w.model_dump_json()
    q,e=execute(w,actions)
    p=w.protagonist()
    assert p.health.vitality==pytest.approx(85.2)
    assert p.health.stress_load<.4
    assert p.skills["programming"]>4 and p.skills_ladder["programming"].level==p.skills["programming"]
    assert p.hobbies[0].id=="painting" and p.hobbies[0].engagement_level>0
    assert e.impacts=={"spent_cents":0.,"minutes":330.,"completed_steps":4.}
    assert [x.cause_id for x in w.event_log]==[None,0,1,2,3,4]
    assert p.memories[-1].tags[-1]=="event_index:5"
    assert agency.status(w)["remaining_plans"]==agency.MAX_PLANS-1


def test_purchase_and_repayment_exact_conservation():
    w=fixture()
    actions=[step("buy_asset","starter_home",120),step("repay_debt",amount_cents=90_000)]
    q,e=execute(w,actions,8_090_000)
    p=w.protagonist()
    assert q["quoted_cents"]==8_090_000
    assert p.finances.cents("liquid_savings")==1_910_000
    assert p.finances.cents("real_estate_value")==7_600_000
    assert p.finances.cents("debt_principal")==10_000
    assert e.impacts["spent_cents"]==8_090_000


def test_work_study_budget_do_not_mint_wage_or_degree():
    w=fixture()
    before=w.protagonist().career.model_dump()
    fin=w.protagonist().finances.model_dump()
    education=w.protagonist().education_record.model_dump()
    _,e=execute(w,[step("work",minutes=240),step("study",minutes=120),step("budget",minutes=120)])
    p=w.protagonist()
    assert p.career.performance_score>before["performance_score"]
    assert p.career.human_capital>before["human_capital"]
    assert p.finances.model_dump()==fin
    assert p.education_record.model_dump()==education
    assert p.values_alignment["stability"]>.5 and e.impacts["minutes"]==480


def test_employer_can_accept_and_decline_without_fabricated_earnings():
    seen=set()
    for seed in range(100):
        w=fixture(seed)
        q,e=execute(w,[step("apply_job","software_engineer")])
        accept=q["outcomes"][0]["impacts"]["accepted"]
        p=w.protagonist()
        seen.add(accept)
        assert p.finances.cents("annual_income")==0
        if accept:
            assert p.career.current_occupation.title=="Software Engineer"
            assert p.career.wage_cents()==9_800_000
            assert p.career.history[-1].kind=="pivot"
        else:
            assert p.career.current_occupation.title=="junior developer"
            assert not p.career.history
        with pytest.raises(ValueError,match="already"):
            agency.preview(w,[step("apply_job","software_engineer")],0)
        if seen=={0.,1.}:
            break
    assert seen=={0.,1.}


@pytest.mark.parametrize("actions,budget",[
    ([step("exercise",minutes=True)],0),
    ([step("unknown")],0),
    ([step("practice","made_up")],0),
    ([step("buy_asset","laptop")],99_999),
    ([step("repay_debt",amount_cents=100_001)],100_001),
    ([step("rest",minutes=480),step("rest")],0),
    ([step("apply_job","doctor")],0),
    ([step("apply_job","software_engineer"),step("apply_job","software_engineer")],0),
    ([step("apply_job","professor")],0),
    ([step("exercise",minutes=181)],0),
    ([step("work")],True),
    ([step("exercise",amount_cents=1)],1),
    ([step("rest","unexpected")],0),
])
def test_malformed_ineligible_and_unaffordable_refuse_atomically(actions,budget):
    w=fixture();raw=w.model_dump_json()
    with pytest.raises(ValueError):
        agency.preview(w,actions,budget)
    with pytest.raises(ValueError):
        agency.decide(w,actions,budget,"0"*64)
    assert raw==w.model_dump_json()


@pytest.mark.parametrize("defect",("dead","minor","hospitalized","legacy","cash","unemployed"))
def test_contextual_blockers(defect):
    w=fixture();p=w.protagonist()
    actions=[step("work")]
    budget=0
    if defect=="dead":
        p.death_year=2000
    elif defect=="minor":
        p.birth_year=1986
    elif defect=="hospitalized":
        p.health.chronic_conditions.append(Condition(name="severe illness",severity=.8,onset_year=1999))
    elif defect=="legacy":
        w.schema_version=1
    elif defect=="cash":
        actions=[step("buy_asset","starter_home")];budget=8_000_000
        p.finances.post("liquid_savings",debit=9_000_000)
    else:
        p.career.current_occupation=None
    raw=w.model_dump_json()
    with pytest.raises(ValueError):
        agency.preview(w,actions,budget)
    assert raw==w.model_dump_json()


def test_stale_digest_and_no_other_operation_emits_activity():
    w=fixture()
    args=[step("rest"),step("study")]
    q=agency.preview(w,args,0)
    w.protagonist().health.stress_load=.5
    raw=w.model_dump_json()
    with pytest.raises(ValueError,match="Stale"):
        agency.decide(w,args,0,q["offer_digest"])
    assert raw==w.model_dump_json()
    before=w.model_copy(deep=True)
    execute(w,args)
    with pytest.raises(ValueError,match="requires"):
        agency.verify_transition(before,w,"play_planned_year",{})
    forged=w.model_copy(deep=True)
    forged.protagonist().health.vitality+=.1
    argsdict=dict(actions=args,budget_cents=0,offer_digest=agency.preview(before,args,0)["offer_digest"])
    with pytest.raises(ValueError,match="exact deterministic replay"):
        agency.verify_transition(before,forged,agency.ACTION,argsdict)


@pytest.mark.parametrize("defect",("orphan","wrong_actor","wrong_cost","wrong_minutes","digest","age","overbound"))
def test_portable_tamper_refused(defect):
    w=fixture();execute(w,[step("buy_asset","laptop"),step("exercise")],100_000)
    if defect=="orphan":
        w.event_log.pop(1)
    elif defect=="wrong_actor":
        w.event_log[1].actor_id="n"
    elif defect=="wrong_cost":
        w.event_log[1].impacts["spent_cents"]=0.
    elif defect=="wrong_minutes":
        w.event_log[-1].impacts["minutes"]=100.
    elif defect=="digest":
        w.event_log[-1].tags[3]="0"*64
    elif defect=="age":
        w.protagonist().birth_year=1986
    else:
        w.event_log[2].impacts["vitality_delta"]=100.
    with pytest.raises(ValueError):
        agency.validate_committed_world(w)


def test_activity_allowance_and_round_trip():
    w=fixture()
    # Each confirmed plan consumes one of a finite number of personal
    # sessions; the independent minute cap is tested separately.
    for _ in range(agency.MAX_PLANS):
        q=agency.preview(w,[step("rest",minutes=15)],0)
        agency.decide(w,[step("rest",minutes=15)],0,q["offer_digest"])
    assert agency.status(w)["remaining_plans"]==0
    with pytest.raises(ValueError,match="allowance"):
        agency.preview(w,[step("rest")],0)
    restored=WorldState.model_validate_json(w.model_dump_json())
    agency.validate_committed_world(restored)
    assert restored.model_dump_json()==w.model_dump_json()


def test_year_minutes_exhausted_before_plan_count():
    w=fixture()
    for _ in range(agency.MAX_YEAR_MINUTES//agency.MAX_PLAN_MINUTES):
        q=agency.preview(w,[step("rest",minutes=480)],0)
        agency.decide(w,[step("rest",minutes=480)],0,q["offer_digest"])
    assert agency.status(w)["remaining_activity_minutes"]==0
    assert agency.status(w)["remaining_plans"]>0
    with pytest.raises(ValueError,match="allowance"):
        agency.preview(w,[step("rest")],0)


def gift_fixture():
    from aetherweave.models.relationships import Relationship
    w=fixture()
    npc=Character(id="n",name="Friend",birth_year=1981)
    npc.finances.post("liquid_savings",credit=7000)
    w.characters["n"]=npc
    for a,b in [("p","n"),("n","p")]:
        w.graph.upsert(Relationship(from_id=a,to_id=b,trust=70.,affection=40.,last_interact_year=2000))
    return w


@pytest.mark.parametrize("amount",(2000,20000))
def test_variable_exact_gift_support_preserves_accounts_and_agency(amount):
    w=gift_fixture()
    before=w.model_copy(deep=True)
    raw=w.model_dump_json()
    actions=[step("gift_support","n",minutes=30,amount_cents=amount)]
    q=agency.preview(w,actions,amount)
    assert q["quoted_cents"]==amount and q["outcomes"][0]["impacts"]["recipient_delta_cents"]==amount
    assert q["outcomes"][0]["recipient_name"]=="Friend"
    assert w.model_dump_json()==raw
    _,receipt=execute(w,actions,amount)
    donor,target=w.protagonist().finances,w.characters["n"].finances
    assert donor.cents("liquid_savings")==10_000_000-amount
    assert target.cents("liquid_savings")==7000+amount
    assert donor.cents("liquid_savings")+target.cents("liquid_savings")==10_007_000
    assert w.graph==before.graph and w.relationship_journey==before.relationship_journey
    assert w.event_log[-2].involved==["p","n"] and w.event_log[-2].actor_id=="p"
    assert receipt.impacts["spent_cents"]==amount
    assert any(c["target_id"]=="n" and not c["blocker"] for c in agency.status(w)["gift_recipients"])


@pytest.mark.parametrize("case",("self","missing","minor","dead","unrelated","insufficient","overbudget","overlimit","zero","legacyrecipient","overflow"))
def test_gift_refuses_invalid_or_unaffordable_recipient(case):
    w=gift_fixture();p=w.protagonist();n=w.characters["n"]
    subject="n";amount=2000;budget=2000
    if case=="self":subject="p"
    elif case=="missing":subject="unknown"
    elif case=="minor":n.birth_year=1983
    elif case=="dead":n.death_year=1999
    elif case=="unrelated":
        w.graph.edges.pop(("n","p"))
    elif case=="insufficient":
        p.finances.post("liquid_savings",debit=9_999_000)
    elif case=="overbudget":budget=1000
    elif case=="overlimit":amount=budget=agency.MAX_GIFT_CENTS+1
    elif case=="zero":amount=budget=0
    elif case=="legacyrecipient":
        from aetherweave.models.finances import FinancesState
        n.finances=FinancesState(liquid_savings=70.)
    else:
        from aetherweave.models.money import MAX_CENTS
        n.finances.set_cents("liquid_savings",MAX_CENTS-1000)
    raw=w.model_dump_json()
    with pytest.raises(ValueError):
        agency.preview(w,[step("gift_support",subject,minutes=30,amount_cents=amount)],budget)
    assert raw==w.model_dump_json()


@pytest.mark.parametrize("defect",("recipient","received_cents","minor","description"))
def test_historic_gift_recipient_and_amount_are_bound(defect):
    w=gift_fixture()
    execute(w,[step("gift_support","n",amount_cents=2000)],2000)
    if defect=="recipient":
        w.event_log[-2].involved=["p","p"]
    elif defect=="received_cents":
        w.event_log[-2].impacts["recipient_delta_cents"]=1900.
    elif defect=="minor":
        w.characters["n"].birth_year=1983
    else:
        w.event_log[-2].description+=" and the recipient fell in love."
    with pytest.raises(ValueError):
        agency.validate_committed_world(w)


def test_gift_amount_cannot_be_changed_after_preview():
    w=gift_fixture();steps=[step("gift_support","n",amount_cents=2000)]
    q=agency.preview(w,steps,20000)
    raw=w.model_dump_json()
    with pytest.raises(ValueError,match="Stale"):
        agency.decide(w,[step("gift_support","n",amount_cents=20000)],20000,q["offer_digest"])
    assert raw==w.model_dump_json()


@pytest.mark.parametrize("label",("tennis","knitting","birdwatching","pétanque","囲碁"))
def test_arbitrary_safe_recreation_labels_stress_only(label):
    w=fixture();before=w.model_copy(deep=True)
    actions=[step("recreation",label,minutes=120)]
    q,receipt=execute(w,actions)
    assert q["quoted_cents"]==0
    assert q["outcomes"][0]["subject"]==label
    assert "Recorded generic recreational session: "+label in receipt.description
    assert "no specialized skill, equipment, achievement, or relationship outcome" in receipt.description
    old,new=before.protagonist(),w.protagonist()
    assert new.health.stress_load==pytest.approx(old.health.stress_load-.005)
    assert new.health.model_dump(exclude={"stress_load"})==old.health.model_dump(exclude={"stress_load"})
    assert new.model_dump(exclude={"health","memories"})==old.model_dump(exclude={"health","memories"})
    assert w.graph==before.graph and w.relationship_journey==before.relationship_journey
    assert receipt.impacts["spent_cents"]==0.


@pytest.mark.parametrize("label",("", " ", " tennis", "tennis ", "tennis\n", "https://tennis",
                                  "<tennis>", "tennis;run()", "tennis  match", "12345", "a"*61,
                                  "tennis\u202e", "tennis\tmatch"))
def test_recreation_uses_bounded_plain_inert_label(label):
    w=fixture();raw=w.model_dump_json()
    with pytest.raises(ValueError):
        agency.preview(w,[step("recreation",label)],0)
    assert raw==w.model_dump_json()


def test_recreation_context_and_stale_guard():
    w=fixture();p=w.protagonist()
    q=agency.preview(w,[step("recreation","tennis")],0)
    with pytest.raises(ValueError,match="Stale"):
        agency.decide(w,[step("recreation","knitting")],0,q["offer_digest"])
    p.health.vitality=20.
    with pytest.raises(ValueError):
        agency.preview(w,[step("recreation","tennis")],0)
    p.health.vitality=70.
    p.birth_year=1996
    with pytest.raises(ValueError):
        agency.preview(w,[step("recreation","tennis")],0)
    p.birth_year=1990
    p.health.chronic_conditions.append(Condition(name="severe illness",severity=.8,onset_year=1999))
    with pytest.raises(ValueError):
        agency.preview(w,[step("recreation","tennis")],0)


def test_recreation_receipt_cannot_claim_specific_achievement_or_effect():
    w=fixture()
    execute(w,[step("recreation","tennis")])
    for defect in ("description","delta"):
        tampered=w.model_copy(deep=True)
        if defect=="description":
            tampered.event_log[-2].description+=" Won a tournament."
        else:
            tampered.event_log[-2].impacts["stress_delta"]=-.03
        with pytest.raises(ValueError):
            agency.validate_committed_world(tampered)
