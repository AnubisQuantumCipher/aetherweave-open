"""Versioned, bounded independent NPC ambitions and realized initiative ledger."""
from __future__ import annotations
from typing import Annotated,Literal
from pydantic import BaseModel,ConfigDict,Field,field_validator,model_validator

MAX_TRACKS=4
MAX_YEARS=3
MAX_EVENTS=20_000
Year=Annotated[int,Field(ge=1800,le=5000)]
Index=Annotated[int,Field(ge=0,lt=MAX_EVENTS)]
Person=Annotated[str,Field(min_length=1,max_length=128)]
Value=Annotated[float,Field(ge=0,le=120,allow_inf_nan=False)]
Stress=Annotated[float,Field(ge=0,le=1,allow_inf_nan=False)]
GoalKind=Literal['skill','career','wellbeing']
Status=Literal['active','achieved','expired','impossible','archived']
Action=Literal['practice','develop','rest','recover','defer','close']
TERMINAL=frozenset({'achieved','expired','impossible','archived'})
SKILLS={'music':9.,'craft':9.,'research':9.5,'writing':9.}

class Record(BaseModel):
    model_config=ConfigDict(strict=True,extra='forbid',frozen=True)

class Initiative(Record):
    year: Year
    action: Action
    reason: Literal['own_learning','own_career','own_wellbeing','high_stress','constrained','actor_death','observer_handoff']
    before_value: Value
    after_value: Value
    before_stress: Stress
    after_stress: Stress
    event_index: Index
    status: Status

class PersonalGoal(Record):
    actor_id: Person
    kind: GoalKind
    skill_id: Literal['music','craft','research','writing'] | None=None
    preference: Literal['youth_learning','curiosity','openness','conscientiousness','career_ambition','stress_priority']
    initial_value: Value
    target_value: Value
    start_year: Year
    deadline_year: Year
    activation_event_index: Index
    status: Status='active'
    initiatives: list[Initiative]=Field(default_factory=list,max_length=MAX_YEARS)

    @model_validator(mode='after')
    def valid_goal(self):
        if self.deadline_year!=self.start_year+MAX_YEARS:raise ValueError('NPC goal horizon invalid')
        if self.kind=='skill':
            if self.skill_id is None or not self.initial_value<self.target_value<=SKILLS[self.skill_id]:raise ValueError('Invalid skill goal target')
        elif self.kind=='career':
            if self.skill_id is not None or not self.initial_value<self.target_value<=120:raise ValueError('Invalid professional target')
        else:
            if self.skill_id is not None or not 0<=self.target_value<self.initial_value<=1:raise ValueError('Invalid wellbeing target')
        expected='active';last_idx=self.activation_event_index
        for i,r in enumerate(self.initiatives):
            if expected!='active' or r.year!=self.start_year+i or r.event_index<=last_idx:raise ValueError('Unordered or duplicate personal initiative')
            if self.kind=='skill' and max(r.before_value,r.after_value)>SKILLS[self.skill_id] or self.kind=='wellbeing' and max(r.before_value,r.after_value)>1:raise ValueError('Initiative outside goal domain')
            if r.action=='practice':
                valid=self.kind=='skill' and r.reason=='own_learning' and r.after_value==min(SKILLS[self.skill_id],r.before_value+.5) and r.after_stress==min(1.,r.before_stress+.02)
            elif r.action=='develop':
                valid=self.kind=='career' and r.reason=='own_career' and r.after_value==min(120.,r.before_value+2.) and r.after_stress==min(1.,r.before_stress+.03)
            elif r.action=='rest':
                valid=self.kind=='wellbeing' and r.reason=='own_wellbeing' and r.before_value==r.before_stress and r.after_value==r.after_stress==max(0.,r.before_stress-.10)
            elif r.action=='recover':
                valid=self.kind!='wellbeing' and r.reason=='high_stress' and r.before_stress>=.6 and r.after_value==r.before_value and r.after_stress==max(0.,r.before_stress-.08)
            elif r.action=='defer':
                valid=r.reason=='constrained' and r.before_value==r.after_value and r.before_stress==r.after_stress
            else:
                valid=r.reason in ('actor_death','observer_handoff') and r.before_value==r.after_value and r.before_stress==r.after_stress
            if not valid:raise ValueError('Invalid personal initiative effect')
            reached=r.after_value<=self.target_value if self.kind=='wellbeing' else r.after_value>=self.target_value
            expected=('impossible' if r.reason=='actor_death' else 'archived' if r.reason=='observer_handoff' else
                      'achieved' if reached else 'expired' if r.year+1==self.deadline_year else 'active')
            if r.status!=expected:raise ValueError('Personal goal status contradicts observed record')
            last_idx=r.event_index
        if self.status!=expected:raise ValueError('Personal goal status contradicts history')
        return self

class NpcAgency(Record):
    version: Literal[1]=1
    observer_id: Person
    started_year: Year
    tracks: list[PersonalGoal]=Field(min_length=1,max_length=MAX_TRACKS)

    @field_validator('version',mode='before')
    @classmethod
    def valid_version(cls,v):
        if type(v) is not int or v!=1:raise ValueError('Unrecognized NPC agency profile')
        return v

    @model_validator(mode='after')
    def valid_tracks(self):
        ids=[x.actor_id for x in self.tracks]
        if self.observer_id in ids or len(set(ids))!=len(ids) or any(x.start_year!=self.started_year for x in self.tracks):raise ValueError('Invalid tracked NPC cohort')
        return self
