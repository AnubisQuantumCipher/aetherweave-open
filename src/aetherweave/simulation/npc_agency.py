"""Small opt-in cohort of independently choosing fictional people.

No LLM writes, new income, pooling, romantic consent, player-selected goal,
clock advancement or autonomous external calls. Engine calls once per staged
annual turn. NPC actions alter only their own bounded skill/capital/stress.
"""
from __future__ import annotations
from typing import Any
from aetherweave.models.state import WorldState,Event
from aetherweave.models.skill_progress import SkillProgress
from aetherweave.models.npc_agency import NpcAgency,PersonalGoal,Initiative,MAX_TRACKS,MAX_YEARS,MAX_EVENTS,SKILLS,TERMINAL

ORIGIN='rule:npc_agency'
ACTION='npc_agency_enable'


def _ref(w,i):
    if type(i) is not int or not 0<=i<min(len(w.event_log),MAX_EVENTS):raise ValueError('Missing NPC initiative evidence')
    e=w.event_log[i]
    if e.year>w.current_year:raise ValueError('Future NPC initiative evidence')
    return e


def _skill_value(c,skill):
    value=c.skills.get(skill,0.)
    ladder=c.skills_ladder.get(skill)
    if ladder is not None and (ladder.level!=value or ladder.ceiling!=SKILLS[skill]):raise ValueError('Inconsistent independent skill opening record')
    if not 0<=value<=SKILLS[skill]:raise ValueError('Independent skill outside catalog capacity')
    return value


def _value(c,g):
    return _skill_value(c,g.skill_id) if g.kind=='skill' else c.career.human_capital if g.kind=='career' else c.health.stress_load


def _choose(c,year):
    """Persistent goal direction derives only from this NPC's actual state."""
    age=year-c.birth_year
    if age<8 or c.death_year is not None or c.is_protagonist:return None
    if c.health.stress_load>=.45:
        v=c.health.stress_load
        return dict(kind='wellbeing',preference='stress_priority',initial_value=v,target_value=max(0.,v-.15))
    traits=c.traits
    if 18<=age<=66 and traits.ambition>=max(traits.openness,traits.curiosity) and c.career.human_capital<120.:
        v=c.career.human_capital
        return dict(kind='career',preference='career_ambition',initial_value=v,target_value=min(120.,v+4.))
    ranked=sorted([(-traits.curiosity,'research','curiosity'),(-traits.openness,'music','openness'),(-traits.conscientiousness,'craft','conscientiousness'),(-(traits.openness+traits.curiosity)/2.,'writing','openness')])
    for _,skill,pref in ranked:
        try:v=_skill_value(c,skill)
        except ValueError:continue
        if v<SKILLS[skill]:return dict(kind='skill',skill_id=skill,preference='youth_learning' if age<18 else pref,initial_value=v,target_value=min(SKILLS[skill],v+1.))
    return None


def _cohort(world):
    p=world.protagonist_id;rank={}
    for (a,b),rel in world.graph.edges.items():
        if p not in (a,b) or a==b:continue
        other=b if a==p else a
        if world.graph.get(p,other) is None or world.graph.get(other,p) is None:continue
        rank[other]=max(rank.get(other,0.),rel.salience)
    priority=set()
    g=world.shared_ambition
    if g is not None and g.status=='active':priority.add(g.current_terms.participant_id)
    j=world.relationship_journey
    if j is not None and j.status in {'dating','committed'}:priority.add(j.participant_id)
    out=[]
    for cid in sorted(rank,key=lambda x:(x not in priority,-rank[x],x)):
        char=world.characters.get(cid)
        if char is None or char.id!=cid:continue
        facts=_choose(char,world.current_year)
        if facts is not None:out.append((cid,facts))
        if len(out)>=MAX_TRACKS:break
    return out


def _activation_impacts(g):return {'agency_initial_value':g.initial_value,'agency_target_value':g.target_value}


def _step_impacts(r):return {'agency_before_value':r.before_value,'agency_after_value':r.after_value,'agency_before_stress':r.before_stress,'agency_after_stress':r.after_stress}


def _activation_tags(g):return ['npc_agency','activate',g.kind,g.preference,g.skill_id or 'none']
def _step_tags(g,r):return ['npc_agency','initiative',g.kind,r.action,r.reason,r.status,g.skill_id or 'none']


def validate_world(world):
    """Transient structural check; annual record may precede clock increment."""
    agency=world.npc_agency
    refs={i for i,e in enumerate(world.event_log) if e.origin==ORIGIN}
    if agency is None:
        if refs:raise ValueError('Orphan NPC agency evidence')
        return
    agency=NpcAgency.model_validate(agency.model_dump())
    if world.schema_version!=2 or agency.observer_id not in world.characters:raise ValueError('Invalid agency observer')
    seen=[]
    for g in agency.tracks:
        c=world.characters.get(g.actor_id)
        if c is None or c.id!=g.actor_id or g.start_year-c.birth_year<8:raise ValueError('Invalid enrolled NPC identity or age')
        if g.kind=='career' and not 18<=g.start_year-c.birth_year<=66:raise ValueError('Invalid career goal age')
        expected_target=min(SKILLS[g.skill_id],g.initial_value+1.) if g.kind=='skill' else min(120.,g.initial_value+4.) if g.kind=='career' else max(0.,g.initial_value-.15)
        if g.target_value!=expected_target:raise ValueError('Goal target contradicts fixed policy')
        if (g.kind=='career' and g.preference!='career_ambition') or (g.kind=='wellbeing' and g.preference!='stress_priority') or (g.kind=='skill' and g.preference in {'career_ambition','stress_priority'}):raise ValueError('Goal preference mismatch')
        e=_ref(world,g.activation_event_index);seen.append(g.activation_event_index)
        if (e.origin!=ORIGIN or e.actor_id!=g.actor_id or e.involved!=[g.actor_id] or e.year!=g.start_year or e.cause_id is not None or e.tags!=_activation_tags(g) or e.impacts!=_activation_impacts(g)):
            raise ValueError('NPC goal selection evidence mismatch')
        prev=g.activation_event_index
        for r in g.initiatives:
            e=_ref(world,r.event_index);seen.append(r.event_index)
            if (e.origin!=ORIGIN or e.actor_id!=(None if r.action=='close' else g.actor_id) or e.involved!=[g.actor_id] or e.year!=r.year or e.cause_id!=prev or e.tags!=_step_tags(g,r) or e.impacts!=_step_impacts(r)):
                raise ValueError('NPC initiative evidence mismatch')
            if c.death_year is not None and c.death_year<=r.year and r.reason!='actor_death':raise ValueError('NPC action recorded after death')
            if r.reason=='actor_death' and (c.death_year is None or c.death_year>r.year):raise ValueError('NPC death closure lacks death record')
            if r.reason=='observer_handoff':
                observer=world.characters[agency.observer_id]
                if observer.death_year is None or observer.death_year>r.year:raise ValueError('Observation closure lacks terminal observer evidence')
            prev=r.event_index
        if g.status=='active' and (c.death_year is not None or c.is_protagonist or world.protagonist_id!=agency.observer_id):raise ValueError('Unclosed NPC agency observation')
    if len(seen)!=len(set(seen)) or set(seen)!=refs:raise ValueError('Missing/reused/orphan NPC initiative evidence')


def validate_committed_world(world):
    validate_world(world)
    a=world.npc_agency
    if a is None:return
    for g in a.tracks:
        if any(r.year>=world.current_year for r in g.initiatives):raise ValueError('NPC initiative has not completed its year')
        if g.status=='active' and world.current_year!=g.start_year+len(g.initiatives):raise ValueError('Active NPC goal calendar gap')


def status(world,target_id=None)->dict[str,Any]:
    validate_committed_world(world);a=world.npc_agency
    if target_id is not None and (type(target_id) is not str or len(target_id)>128):raise ValueError('Invalid NPC identity')
    if a is None:return {'enabled':False,'goals':[],'note':'No independent NPC cohort activated. Enabling selects its own goals; it does not advance a year.'}
    goals=[]
    for g in a.tracks:
        if target_id is not None and g.actor_id!=target_id:continue
        c=world.characters[g.actor_id]
        goals.append({**g.model_dump(),'name':c.name,'current_value':_value(c,g) if g.status=='active' and c.death_year is None else None,
                      'basis':'Own modeled preference, actual past initiative records; no inferred future choice.'})
    return {'enabled':True,'observer_id':a.observer_id,'started_year':a.started_year,'goals':goals,'note':'These fictional people choose and act independently. Closed observation is not a claim their personal life ended. No pooled money or relationship consent.'}


def _install(world,agency,events,characters=None):
    trial=world.model_copy(deep=False);trial.npc_agency=agency;trial.event_log=[*world.event_log,*events]
    if characters is not None:trial.characters=characters
    validate_world(trial)
    world.npc_agency,world.event_log,world.characters=trial.npc_agency,trial.event_log,trial.characters
    return events


def activate(world)->list[Event]:
    validate_committed_world(world)
    if world.npc_agency is not None or world.schema_version!=2 or getattr(world,'_historical_money_replay',False) or world.protagonist().death_year is not None or world.current_year+MAX_YEARS>5000:
        raise ValueError('Independent NPC cohort cannot be activated')
    selected=_cohort(world)
    if not selected:raise ValueError('No eligible known fictional contacts')
    # Reserve worst-case agency event capacity; ordinary world events still
    # share overall host bounds, checked separately by persistence.
    if len(world.event_log)+len(selected)*(MAX_YEARS+1)>=MAX_EVENTS:raise ValueError('NPC evidence capacity exhausted')
    tracks=[];events=[]
    for cid,facts in selected:
        idx=len(world.event_log)+len(events)
        g=PersonalGoal(actor_id=cid,start_year=world.current_year,deadline_year=world.current_year+MAX_YEARS,activation_event_index=idx,**facts)
        tracks.append(g);c=world.characters[cid]
        desc=f'{c.name} adopted an independent modeled {g.kind} goal based on recorded personal circumstances. No future success is promised.'
        events.append(Event(year=world.current_year,category='world',title='Independent personal goal',description=desc,involved=[cid],actor_id=cid,origin=ORIGIN,tags=_activation_tags(g),impacts=_activation_impacts(g),ripple_horizon=0))
    return _install(world,NpcAgency(observer_id=world.protagonist_id,started_year=world.current_year,tracks=tracks),events)


def _constrained(c,year):
    from aetherweave.simulation.participant_budget import HOSPITALIZED_SEVERITY_THRESHOLD
    return any(k.caught and k.sentence_years>0 and k.year<=year<k.year+k.sentence_years for k in c.criminal_history) or any(k.severity>=HOSPITALIZED_SEVERITY_THRESHOLD for k in c.health.chronic_conditions)


def _apply(c,g,year,observer_dead):
    v=_value(c,g);s=c.health.stress_load
    if c.death_year is not None:act,reason='close','actor_death'
    elif observer_dead:act,reason='close','observer_handoff'
    elif _constrained(c,year):act,reason='defer','constrained'
    elif g.kind!='wellbeing' and s>=.6:
        act,reason='recover','high_stress';c.health.stress_load=max(0.,s-.08)
    elif g.kind=='wellbeing':
        act,reason='rest','own_wellbeing';c.health.stress_load=max(0.,s-.10)
    elif g.kind=='career':
        act,reason='develop','own_career';c.career.human_capital=min(120.,v+2.);c.health.stress_load=min(1.,s+.03)
    else:
        act,reason='practice','own_learning';value=min(SKILLS[g.skill_id],v+.5);c.skills[g.skill_id]=value
        if g.skill_id in c.skills_ladder:c.skills_ladder[g.skill_id].level=value
        else:c.skills_ladder[g.skill_id]=SkillProgress(skill=g.skill_id,level=value,ceiling=SKILLS[g.skill_id])
        c.health.stress_load=min(1.,s+.02)
    av,astress=_value(c,g),c.health.stress_load
    reached=av<=g.target_value if g.kind=='wellbeing' else av>=g.target_value
    status_value='impossible' if reason=='actor_death' else 'archived' if reason=='observer_handoff' else 'achieved' if reached else 'expired' if year+1==g.deadline_year else 'active'
    return dict(year=year,action=act,reason=reason,before_value=v,after_value=av,before_stress=s,after_stress=astress,status=status_value)


def advance_year(world,*,completed_year:int)->list[Event]:
    """Once per staged annual after ordinary specialists, before increment."""
    a=world.npc_agency
    if a is None:return []
    if type(completed_year) is not int or completed_year!=world.current_year:raise ValueError('Invalid independent NPC annual boundary')
    if not any(g.status=='active' for g in a.tracks):return []
    if world.protagonist_id!=a.observer_id:raise ValueError('Unclosed agency observer handoff')
    characters=dict(world.characters);tracks=[];events=[]
    for g in a.tracks:
        if g.status in TERMINAL:tracks.append(g);continue
        if completed_year!=g.start_year+len(g.initiatives):raise ValueError('Duplicate or missing NPC initiative year')
        c=characters[g.actor_id].model_copy(deep=True);characters[g.actor_id]=c
        vals=_apply(c,g,completed_year,world.protagonist().death_year is not None)
        idx=len(world.event_log)+len(events)
        if idx>=MAX_EVENTS:raise ValueError('NPC evidence capacity exhausted')
        r=Initiative(event_index=idx,**vals)
        cause=g.initiatives[-1].event_index if g.initiatives else g.activation_event_index
        desc=(f'{c.name} pursued an independent modeled {g.kind} goal: {r.action.replace("_"," ")} ({r.reason.replace("_"," ")}). '
              f'Recorded value {r.before_value:.4g} → {r.after_value:.4g}; outcome {r.status}.')
        if r.reason=='observer_handoff':desc=f'{c.name}’s goal observation closed because the player life ended. No claim that their personal ambition stopped.'
        if r.reason=='actor_death':desc=f'{c.name}’s recorded death closed the goal.'
        events.append(Event(year=completed_year,category='world',title='Independent NPC initiative',description=desc,involved=[g.actor_id],actor_id=None if r.action=='close' else g.actor_id,origin=ORIGIN,tags=_step_tags(g,r),impacts=_step_impacts(r),cause_id=cause,ripple_horizon=0))
        tracks.append(PersonalGoal.model_validate({**g.model_dump(),'status':r.status,'initiatives':[*(x.model_dump() for x in g.initiatives),r.model_dump()]}))
    return _install(world,NpcAgency(observer_id=a.observer_id,started_year=a.started_year,tracks=tracks),events,characters)


def verify_agency_transition(before,after,action):
    validate_committed_world(before);validate_committed_world(after)
    old,new=before.npc_agency,after.npc_agency
    if old is None:
        if new is None:
            if action==ACTION:raise ValueError('Agency activation did not create cohort')
            return
        if action!=ACTION:raise ValueError('Only explicit agency activation may enroll cohort')
        # Recompute exact selection and source events from prior real state;
        # a self-labelled forged NPC preference cannot enter via live writer.
        candidate=before.model_copy(deep=True);activate(candidate)
        if candidate.model_dump()!=after.model_dump():raise ValueError('Agency activation changed unrelated state or goals')
        return
    if new is None:raise ValueError('NPC agency history removed')
    if after.event_log[:len(before.event_log)]!=before.event_log:raise ValueError('NPC agency event history changed')
    if action==ACTION:raise ValueError('Agency already activated')
    if action not in {'play_one_year','play_planned_year'}:
        if old!=new:raise ValueError('Unrelated writer modified NPC independent goals')
        return
    if old.model_dump(exclude={'tracks'})!=new.model_dump(exclude={'tracks'}) or len(old.tracks)!=len(new.tracks):raise ValueError('NPC cohort changed')
    for a,b in zip(old.tracks,new.tracks):
        if a.model_dump(exclude={'status','initiatives'})!=b.model_dump(exclude={'status','initiatives'}) or b.initiatives[:len(a.initiatives)]!=a.initiatives:
            raise ValueError('NPC goal history changed')
        if a.status in TERMINAL:
            if a!=b:raise ValueError('Terminal NPC goal modified')
        else:
            if len(b.initiatives)!=len(a.initiatives)+1 or b.initiatives[-1].year!=before.current_year:raise ValueError('NPC annual initiative missing or repeated')
            r=b.initiatives[-1];c=after.characters[b.actor_id]
            if _value(c,b)!=r.after_value or c.health.stress_load!=r.after_stress:raise ValueError('NPC initiative does not match actual final stock')
            # The just-completed year's actual circumstances must agree with
            # the selected initiative, not just a self-labelled receipt. The
            # historical/import verifier intentionally does not infer past
            # clinical/custodial state from later mutable records.
            observer_dead=after.characters[new.observer_id].death_year is not None
            expected_action=('close' if c.death_year is not None or observer_dead else
                             'defer' if _constrained(c,r.year) else
                             'recover' if b.kind!='wellbeing' and r.before_stress>=.6 else
                             'rest' if b.kind=='wellbeing' else 'develop' if b.kind=='career' else 'practice')
            if r.action!=expected_action:raise ValueError('NPC initiative contradicts actual recorded circumstances')


def verify_agency_persistence(before,after):
    """Local persistence prefix guard, including several validated annuals."""
    validate_committed_world(before);validate_committed_world(after)
    old,new=before.npc_agency,after.npc_agency
    if old is None and new is None:return
    if after.event_log[:len(before.event_log)]!=before.event_log:raise ValueError('Persisted NPC agency event prefix changed')
    if new is None:raise ValueError('Persisted NPC cohort removed')
    if before.current_year==after.current_year and old!=new:
        verify_agency_transition(before,after,ACTION);return
    if old is None:return
    if old.model_dump(exclude={'tracks'})!=new.model_dump(exclude={'tracks'}) or len(old.tracks)!=len(new.tracks):raise ValueError('Persisted NPC cohort changed')
    for a,b in zip(old.tracks,new.tracks):
        if a.model_dump(exclude={'status','initiatives'})!=b.model_dump(exclude={'status','initiatives'}) or b.initiatives[:len(a.initiatives)]!=a.initiatives or (a.status in TERMINAL and a!=b):raise ValueError('Persisted NPC independent history changed')
