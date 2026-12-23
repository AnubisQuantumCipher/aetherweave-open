import pytest
from aetherweave.simulation import life_journal as j, living_relationships as rel
from aetherweave.simulation.engine import create_initial_world

def test_exact_evidence_corpus_read_only():
    w=create_initial_world(42)
    t=next(c['id'] for c in rel.contacts(w) if c['alive'] and any(o['id']=='make_promise' for o in rel.scene(w,c['id'])['choices']))
    rel.interact(w,t,'make_promise')
    idx=len(w.event_log)-1; e=w.event_log[idx]
    args=dict(committed_revision=2,revision=2,protagonist_id=w.protagonist_id,event_index=idx,event_year=e.year,expected_title=e.title[:120],actor_id=w.protagonist_id,participant_id=t)
    before=w.model_dump_json(); result=j.recorded_event_evidence(w,**args)
    assert result['event']['actor_id']==w.protagonist_id and result['event']['recorded_participant_ids']==[w.protagonist_id,t]
    assert result['status']=='recorded_fields_match'
    for change in ({'revision':1},{'revision':True},{'protagonist_id':t},{'event_index':idx+1},{'event_index':-1},{'event_index':True},{'event_year':e.year+1},{'event_year':True},{'actor_id':t},{'participant_id':'not-a-person'},{'expected_title':'Invented marriage'},{'expected_title':''}):
        with pytest.raises(ValueError): j.recorded_event_evidence(w,**(args|change))
        assert w.model_dump_json()==before
    for _ in range(1000): j.recorded_event_evidence(w,**args)
    assert w.model_dump_json()==before
    restored=type(w).model_validate_json(before)
    assert j.recorded_event_evidence(restored,**args)==result and restored.model_dump_json()==before
