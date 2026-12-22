"""Guide is a bounded read view over real offers and recorded evidence."""
from aetherweave.models import WorldState
from aetherweave.simulation import create_initial_world, default_director
from aetherweave.simulation.year_plan import describe, run
import pytest

@pytest.mark.parametrize("seed",[0,5,42,100])
def test_first_join_recommends_only_actual_distinct_choices(seed):
    w=create_initial_world(seed)
    before=w.model_dump_json()
    p=describe(w)
    ids=p["guide"]["recommended_choice_ids"]
    assert p["guide"]["phase"]=="first_year"
    assert 2<=len(ids)<=3 and len(set(ids))==len(ids)
    assert set(ids)<= {c["id"] for c in p["choices"]}
    assert p["guide"]["read_only"] and p["guide"]["recent_evidence"] is None
    assert describe(w)==p and w.model_dump_json()==before

def test_first_session_and_return_memory_are_exact_records():
    w=create_initial_world(42)
    plan=describe(w)
    chosen=next(i for i in plan["guide"]["recommended_choice_ids"] if i.startswith("bond:"))
    result,receipt=run(w,chosen)
    assert w.current_year==plan["year"]+1
    saved=w.model_dump_json()
    resumed=WorldState.model_validate_json(saved)
    guide=describe(resumed)["guide"]
    assert guide["phase"]=="returning"
    assert guide["recent_evidence"]==receipt["path_evidence"]
    lead=guide["memory_lead"]
    event=resumed.event_log[lead["event_index"]]
    assert lead["target_id"]==chosen.removeprefix("bond:")
    assert lead["target_id"] in event.involved
    assert event.actor_id==resumed.protagonist_id and event.year==result.year
    assert guide["saved_year"]==resumed.current_year
    assert w.model_dump_json()==saved
    assert describe(resumed)==describe(w)

def test_old_history_not_claimed_as_new_or_measurement():
    w=create_initial_world(42)
    for _ in range(4):default_director(w).run_year()
    p=describe(w)
    assert p["guide"]["phase"]=="unmeasured_history"
    assert p["guide"]["recent_evidence"] is None
    assert p["guide"]["memory_lead"] is None

def test_ended_guide_preserves_evidence_no_offered_year():
    w=create_initial_world(42);run(w,"health_focus")
    w.protagonist().death_year=w.current_year
    p=describe(w)
    assert p["guide"]["phase"]=="ended"
    assert p["guide"]["recommended_choice_ids"]==p["choices"]==[]
    assert p["guide"]["recent_evidence"] is not None

@pytest.mark.parametrize("reason",["legacy","favor","capacity"])
def test_adapter_blocked_guides_do_not_break_relationship_read(monkeypatch,reason):
    """Exercise both presentations, with an existing unresolved family decision."""
    from contextlib import contextmanager
    from pathlib import Path
    import importlib
    root=Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root/"integrations/chatgpt"))
    monkeypatch.syspath_prepend(str(root/"integrations/sites/native/source"))
    native=importlib.import_module("headless_api")
    server=importlib.import_module("server") if importlib.util.find_spec("mcp") else None
    from continuity import Favor, Session
    from legacy import Legacy
    w=create_initial_world(42)
    target=native.relationships.contacts(w)[0]["id"]
    state=Session(world=w,revision=1000 if reason=="capacity" else 2)
    if reason=="legacy":
        state.legacy=Legacy(target,"Synthetic parent",w.current_year,w.protagonist_id,0,None,None,0,None)
    elif reason=="favor":
        state.favor=Favor(cause=0,heir_id=w.protagonist_id,sibling_id=target,
                          ready_year=w.current_year,cents=10,offered=True)
    @contextmanager
    def read_only_session(*,write=False):
        assert not write
        yield state
    if server is not None:monkeypatch.setattr(server,"_session",read_only_session)
    token=native.current.set(state)
    before=state.model_dump_json()
    try:
        for api in (native,server) if server is not None else (native,):
            p=api.year_plan()
            assert p["choices"]==p["guide"]["recommended_choice_ids"]==[]
            assert not p["guide"]["all_choices_available"]
            rel=api.relationship_scene(target)
            assert rel["contact_id"]==target
            if reason!="capacity":assert rel["choices"]==[]
        assert state.model_dump_json()==before
    finally:
        native.current.reset(token)
