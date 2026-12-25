"""Independent synthetic life and receipt checks. No user saves."""
import pytest
from aetherweave.models.state import Character, WorldState
from aetherweave.models.relationships import Relationship
from aetherweave.models.money import verify_transition
from aetherweave.simulation import living_moments as m, relationship_journey as j, living_relationships as r

def fixture(dating=True):
    p=Character(id='p',name='Person',birth_year=1980,is_protagonist=True)
    n=Character(id='n',name='Friend',birth_year=1981)
    w=WorldState(seed=42,current_year=2000,protagonist_id='p',characters={'p':p,'n':n},schema_version=2)
    p.finances.post('liquid_savings',credit=100000)
    for a,b in [('p','n'),('n','p')]:
        w.graph.upsert(Relationship(from_id=a,to_id=b,trust=70.,affection=40.,last_interact_year=2000))
    if dating:
        r.interact(w,'n','appreciate')
        q=j.preview(w,'n','invite_date');j.decide(w,'n','invite_date',q['offer_digest'])
    return w

def test_exact_first_date_measured_and_replayable():
    w=fixture();before=w.model_copy(deep=True);args=dict(target_id='n',activities=['gym','healthy_dinner','movie'],mode='date',budget_cents=10000)
    offer=m.preview(w,**args)
    assert offer['response']=='accept' and offer['minutes']==255 and offer['quoted_cents']==8900
    assert w.model_dump_json()==before.model_dump_json()
    e=m.decide(w,**args,offer_digest=offer['offer_digest'])
    assert w.current_year==2000 and w.relationship_journey==before.relationship_journey
    assert e.tags[1]=='completed' and e.impacts['spent_cents']==8900
    assert w.protagonist().finances.cents('liquid_savings')==before.protagonist().finances.cents('liquid_savings')-8900
    assert w.characters['n'].finances==before.characters['n'].finances
    assert w.protagonist().health.stress_load<=before.protagonist().health.stress_load
    assert e.cause_id==len(w.event_log)-2 and w.event_log[e.cause_id].actor_id=='n'
    assert all(any(f'event_index:{len(w.event_log)-1}' in x.tags for x in c.memories) for c in w.characters.values())
    verify_transition(before,w);m.verify_transition(before,w,'living_moment_decide',{**args,'offer_digest':offer['offer_digest']})
    restored=WorldState.model_validate_json(w.model_dump_json());m.validate_committed_world(restored)
    assert restored.model_dump_json()==w.model_dump_json()
    assert m.status(restored)['recent'][-1]['activities']==args['activities']
    assert j._positive(w,len(w.event_log)-1,'p','n')
    raw=w.model_dump_json()
    with pytest.raises(ValueError):m.decide(w,**args,offer_digest=offer['offer_digest'])
    assert w.model_dump_json()==raw

@pytest.mark.parametrize('response',['decline','alternative'])
def test_independent_refusal_no_expense(response):
    w=fixture()
    if response=='decline':w.graph.get('n','p').trust=10.
    else:w.characters['n'].health.vitality=30.
    args=dict(target_id='n',activities=['gym','healthy_dinner'],mode='date',budget_cents=10000)
    before=w.model_copy(deep=True);offer=m.preview(w,**args);assert offer['response']==response
    e=m.decide(w,**args,offer_digest=offer['offer_digest'])
    assert e.actor_id=='n' and e.tags[1]=='response' and not e.impacts
    assert before.model_dump(exclude={'event_log'})==w.model_dump(exclude={'event_log'})
    assert len(w.event_log)==len(before.event_log)+2

@pytest.mark.parametrize('defect',['minor','kin','dead','unknown','budget','duplicate','uncanonical','nojourney','stale','too_many'])
def test_fail_closed(defect):
    w=fixture();args=dict(target_id='n',activities=['gym','healthy_dinner','movie'],mode='date',budget_cents=10000)
    offer=m.preview(w,**args)
    if defect=='minor':w.characters['n'].birth_year=1990
    elif defect=='kin':w.graph.get('p','n').history.append({'kind':'parent_child','year':1980})
    elif defect=='dead':w.characters['n'].death_year=1999
    elif defect=='unknown':args['target_id']='fake'
    elif defect=='budget':args['budget_cents']=1
    elif defect=='duplicate':args['activities']=['gym','gym']
    elif defect=='uncanonical':w=fixture();w.protagonist().finances=type(w.protagonist().finances)(liquid_savings=1000.)
    elif defect=='nojourney':w=fixture(False)
    elif defect=='stale':w.graph.get('n','p').trust-=1
    else:args['activities']=['gym','walk','park','movie']
    raw=w.model_dump_json()
    with pytest.raises(ValueError):m.decide(w,**args,offer_digest=offer['offer_digest'])
    assert w.model_dump_json()==raw

def test_limited_social_and_forged_receipts():
    w=fixture(False)
    args=dict(target_id='n',activities=['walk'],mode='social',budget_cents=0)
    for _ in range(2):
        offer=m.preview(w,**args);m.decide(w,**args,offer_digest=offer['offer_digest'])
    with pytest.raises(ValueError):m.preview(w,**args)
    for defect in ('orphan','actor','amount','agenda'):
        copy=w.model_copy(deep=True)
        if defect=='orphan':copy.event_log.pop(-2)
        elif defect=='actor':copy.event_log[-2].actor_id='p'
        elif defect=='amount':copy.event_log[-1].impacts['spent_cents']=1.
        else:copy.event_log[-1].tags[3]='movie'
        with pytest.raises(ValueError):m.validate_committed_world(copy)


@pytest.mark.parametrize("field,value,reason", [
    ("trust", 23, "trust is low"), ("affection", -11, "affection is strained"),
    ("conflict", 55, "conflict is high"),
])
def test_outing_boundary_is_scoped_and_gifts_are_neutral(field, value, reason):
    w = fixture(False)
    setattr(w.graph.get("n", "p"), field, float(value))
    args = ("n", ["walk"], "social", 0)
    forecast = m.preview(w, *args)
    assert forecast["response"] == "decline" and forecast["reason"] == "relationship_boundary"
    assert reason in forecast["feedback"] and "preference" not in forecast["feedback"]
    graph = w.graph.model_dump()
    gift = r.interact(w, "n", "gift_support")
    assert gift.impacts == {"trust_delta": 0.0, "affection_delta": 0.0, "gift_amount": 50.0}
    assert w.graph.model_dump() == graph
    assert w.protagonist().finances.cents("liquid_savings") == 95000
    assert w.characters["n"].finances.cents("liquid_savings") == 5000
    with pytest.raises(ValueError, match="Stale"):
        m.decide(w, *args, forecast["offer_digest"])
    q = m.preview(w, *args)
    assert q["response"] == "decline"
    event = m.decide(w, *args, q["offer_digest"])
    assert event.actor_id == "n" and not event.impacts and w.graph.model_dump() == graph
    assert m.status(w)["remaining_proposals"] == 7
    assert m.outing_boundary(w, "another") is None
    w.current_year += 1
    assert m.outing_boundary(w, "n") is None and m.preview(w, *args)["response"] == "decline"


def test_refusal_blocks_other_mode_but_alternative_allows_new_choice():
    w = fixture()
    w.characters["n"].health.vitality = 30
    args = ("n", ["gym"], "date", 2000)
    q = m.preview(w, *args)
    assert q["response"] == "alternative"
    m.decide(w, *args, q["offer_digest"])
    assert m.preview(w, "n", ["walk"], "date", 0)["response"] == "accept"
    w = fixture()
    w.graph.get("n", "p").conflict = 55
    w.graph.get("n", "p").trust = 24
    q = m.preview(w, *args)
    assert "trust is low and conflict is high" in q["feedback"]
    m.decide(w, *args, q["offer_digest"])
    assert not m.outing_options(w, "n")["modes"]
    with pytest.raises(ValueError, match="No more outings"):
        m.preview(w, "n", ["park"], "social", 0)
    w.event_log[-1].cause_id = None
    with pytest.raises(ValueError, match="Missing exact"):
        r.scene(w, "n")


@pytest.mark.parametrize("damage", ["actor", "parent", "duplicate", "year", None])
def test_apology_requires_single_linked_unkept_promise(damage):
    w = fixture(False)
    r.interact(w, "n", "make_promise")
    w.current_year += 1
    hurt = r.interact(w, "n", "break_promise", 0)
    w.current_year += 1
    if damage == "actor":
        hurt.actor_id = "n"
    elif damage == "parent":
        hurt.cause_id = 1
    elif damage == "duplicate":
        w.event_log.append(hurt.model_copy(deep=True))
    elif damage == "year":
        w.event_log[0].year += 1
    before = w.model_dump_json()
    choices = [x for x in r.scene(w, "n")["choices"] if x["id"] == "apologize"]
    assert w.model_dump_json() == before
    if damage:
        assert not choices
        with pytest.raises(ValueError):
            r.interact(w, "n", "apologize", 1)
        assert w.model_dump_json() == before
    else:
        assert choices[0]["evidence"] == 1 and "2001" in choices[0]["label"]
        assert r.interact(w, "n", "apologize", 1).impacts["trust_delta"] == 2
        w.current_year += 1
        with pytest.raises(ValueError):
            r.interact(w, "n", "apologize", 1)


def due_walk():
    w = fixture(False)
    r.interact(w, "n", "make_promise")
    w.current_year += 1
    return w, ("n", ["walk"], "social", 0)


@pytest.mark.parametrize("damage", ["source", "year", "actor", "duplicate", "link", "missing", "reason", "marker", "both"])
def test_social_time_cannot_be_reassigned_or_reused(damage):
    w, args = due_walk()
    m.decide(w, *args, m.preview(w, *args)["offer_digest"])
    kept = r.interact(w, "n", "keep_promise", 0)
    assert kept.impacts[m.TIME_INDEX] == 3 and kept.cause_id == 0
    m.validate_committed_world(w)
    if damage == "source":
        kept.cause_id = 1
    elif damage == "year":
        w.event_log[0].year += 1
    elif damage == "actor":
        w.event_log[2].actor_id = "p"
    elif damage == "duplicate":
        w.event_log.append(kept.model_copy(deep=True))
    elif damage == "link":
        kept.impacts[m.TIME_INDEX] = 2
    elif damage == "missing":
        del kept.impacts[m.TIME_INDEX]
    elif damage == "reason":
        for event in w.event_log[1:4]:
            event.tags[-1] = "low_trust"
    elif damage in ("marker", "both"):
        kept.tags.pop()
        if damage == "both":
            del kept.impacts[m.TIME_INDEX]
    with pytest.raises(ValueError):
        m.validate_committed_world(w)


@pytest.mark.parametrize("explicit", [True, False])
def test_declined_meeting_allows_penalty_free_closure(explicit):
    w, args = due_walk()
    w.graph.get("n", "p").trust = 20
    q = m.preview(w, *args)
    assert q["response"] == "decline"
    m.decide(w, *args, q["offer_digest"])
    graph = w.graph.model_dump()
    with pytest.raises(ValueError):
        r.interact(w, "n", "keep_promise", 0)
    event = (r.interact(w, "n", "close_promise", 0) if explicit
             else r.settle_promises(w, completed_year=w.current_year)[0])
    assert event.tags[-1] == "cancelled" and event.cause_id == 0
    assert graph == w.graph.model_dump() and not r.settle_promises(w, completed_year=w.current_year)
    assert not r.scene(w, "n")["pending_promises"]


def test_date_and_other_year_are_not_ordinary_time_evidence():
    w = fixture()
    original = ("n", ["walk"], "social", 0)
    m.decide(w, *original, m.preview(w, *original)["offer_digest"])
    w.current_year += 1
    r.interact(w, "n", "make_promise")
    source = len(w.event_log) - 1
    w.current_year += 1
    args = ("n", ["walk"], "date", 0)
    m.decide(w, *args, m.preview(w, *args)["offer_digest"])
    assert m.completed_time(w, "n", source) is None
    with pytest.raises(ValueError):
        r.interact(w, "n", "keep_promise", source)


def test_other_contact_and_alternative_do_not_count_as_meeting():
    w, args = due_walk()
    other = Character(id="o", name="Other", birth_year=1980)
    w.characters["o"] = other
    for a, b in [("p", "o"), ("o", "p")]:
        w.graph.upsert(Relationship(from_id=a, to_id=b, trust=70, affection=40))
    other_walk = ("o", ["walk"], "social", 0)
    m.decide(w, *other_walk, m.preview(w, *other_walk)["offer_digest"])
    w.characters["n"].health.vitality = 30
    gym = ("n", ["gym"], "social", 2000)
    forecast = m.preview(w, *gym)
    assert forecast["response"] == "alternative"
    m.decide(w, *gym, forecast["offer_digest"])
    assert m.completed_time(w, "n", 0) is None
    with pytest.raises(ValueError):
        r.interact(w, "n", "keep_promise", 0)
    m.decide(w, *args, m.preview(w, *args)["offer_digest"])
    event = r.interact(w, "n", "keep_promise", 0)
    assert event.impacts[m.TIME_INDEX] == len(w.event_log) - 2
    event.impacts[m.TIME_INDEX] = 3
    with pytest.raises(ValueError):
        m.validate_committed_world(w)


@pytest.mark.parametrize("condition", ["missing", "conflict", "trust", "affection"])
def test_unwilling_annual_target_has_no_synthetic_contact_or_side_effect(condition):
    from aetherweave.simulation import annual_choices, year_plan

    w = fixture(False)
    if condition == "missing":
        del w.graph.edges["n", "p"]
    else:
        setattr(w.graph.get("n", "p"), condition,
                {"conflict": 100., "trust": 24., "affection": -11.}[condition])
    raw = w.model_dump_json()
    offers = {c["id"] for c in year_plan.describe(w)["choices"]}
    assert "bond:n" not in offers and "social_time" not in offers
    effects, contacts, memories = annual_choices.deepen_contacts(w, 2000, "social", 1., ["n"])
    assert not contacts and not memories and not any("Spent time" in e for e in effects)
    assert w.model_dump_json() == raw
