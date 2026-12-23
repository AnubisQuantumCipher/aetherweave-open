import sys
from pathlib import Path
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'integrations/sites/native/source'),str(ROOT/'integrations/chatgpt')]
import headless_api as api
from continuity import Session
from engine_case import validate_portable
import json


def test_actual_ordinary_npc_enable_annual_replay_and_recovery():
    token=api.current.set(Session())
    try:
        c=api.start_life(1)
        for _ in range(13):
            c=api.play_one_year(c['revision'],'drift')
        before=api.current.get().model_dump_json()
        offer=api.npc_agency_status()
        assert offer['can_enable'] and not offer['enabled']
        assert api.current.get().model_dump_json()==before
        world=api.current.get().world.model_copy(deep=True)
        c=api.npc_agency_enable(c['revision'])
        assert c['year']==2013
        after=api.current.get().world
        assert after.model_dump(exclude={'npc_agency','event_log'})==world.model_dump(exclude={'npc_agency','event_log'})
        snapshot=api.current.get().model_dump_json()
        with pytest.raises(ValueError):api.npc_agency_enable(c['revision'])
        assert api.current.get().model_dump_json()==snapshot
        status=api.npc_agency_status()
        assert 1<=len(status["goals"])<=4
        assert all(g["actor_id"]!=after.protagonist_id for g in status["goals"])
        for _ in range(3):
            c=api.play_one_year(c['revision'],'drift')
        exact=api.current.get().model_dump_json()
        assert all(g['initiatives'] for g in api.npc_agency_status()['goals'])
        api.current.set(Session.model_validate_json(snapshot))
        for _ in range(3):
            c=api.play_one_year(api.show_life_card()['revision'],'drift')
        assert api.current.get().model_dump_json()==exact
        a,p=api.current.get().payloads()
        cp=json.dumps({'active':a,'paused':None},separators=(',',':'))
        assert validate_portable(cp,c['revision'])['year']==c['year']
    finally:
        api.current.reset(token)
