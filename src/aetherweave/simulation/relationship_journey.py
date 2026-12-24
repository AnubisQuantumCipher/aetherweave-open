"""Bounded independent NPC invitations. Stage under existing world/host authority.

The journey records fictional consent, not a wedding, a guarantee of future
feelings, or authenticated historical gameplay. No money or score mutation.
"""
from __future__ import annotations
import hashlib,json
from typing import Any
from aetherweave.models.state import WorldState,Event
from aetherweave.models.family import FamilyTree,excludes_romance
from aetherweave.models.relationship_journey import JourneyStep,RelationshipJourney,TERMINAL

ORIGIN="rule:relationship_journey"
MAX_EVENTS=20_000
ACTIONS={"invite_date","commit_relationship","withdraw"}
ACTIVE={"dating","committed"}


def _digest(value: Any)->str:
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()).hexdigest()


def _id(world,player,target,year):return _digest([world.seed,player,target,year])


def _ref(world,index):
    if type(index) is not int or not 0<=index<min(len(world.event_log),MAX_EVENTS):raise ValueError("Missing relationship evidence")
    e=world.event_log[index]
    if e.year>world.current_year:raise ValueError("Future relationship evidence")
    return e


def _adult(world,pid):
    p=world.characters.get(pid)
    return p is not None and p.id==pid and p.death_year is None and world.current_year-p.birth_year>=18


def _kin(world,p,q):
    return excludes_romance(world.graph,FamilyTree.from_graph(world.graph,character_ids=world.characters),p,q)


def _legacy_commitment(world,pid,adopted_partner=None):
    # Conservative: legacy known or anonymous marriage is not a clearance to
    # create a second partnership. Older divorce support is not authoritative.
    if "marriage_year" in world.characters[pid].values_alignment:return True
    for (a,b),edge in world.graph.edges.items():
        if pid not in (a,b):continue
        other=b if a==pid else a
        if other not in world.characters:continue
        kinds=[h.get("kind") for h in edge.history]
        if "marriage" in kinds:return True
        if world.characters[other].death_year is not None:continue
        markers=[k for k in kinds if k in {"dating","romance","romantic_start","dating_end","romantic_end","breakup","divorce"}]
        if markers and markers[-1] in {"dating","romance","romantic_start"} and other!=adopted_partner:return True
    return False


def _legacy_commitment_at(world,pid,step,adopted_partner=None):
    """Conservative historical eligibility; later unrelated unions remain legal.

    Graph provenance is chronological by year. Same-year legacy events can
    disambiguate later writes; absent clear later evidence, refuse ambiguity.
    Portable ownership is not authentication of those records.
    """
    year=step.year
    def later_only(other=None):
        relevant=[]
        for i,e in enumerate(world.event_log):
            if e.year!=year or e.origin==ORIGIN or pid not in e.involved or (other is not None and other not in e.involved):continue
            allowed=(e.origin=="agent:family" and "marriage" in e.tags or
                     e.origin=="agent:npc_background" and "marriage" in e.tags or
                     e.origin=="agent:social" and "partner_seed" in e.tags or
                     e.origin=="agent:dating" and bool(set(e.tags)&{"dating_start","romance"}))
            if allowed:relevant.append(i)
        return bool(relevant) and all(i>step.event_index for i in relevant)
    marriage_year=world.characters[pid].values_alignment.get("marriage_year")
    if marriage_year is not None:
        if type(marriage_year) not in (int,float) or marriage_year<year or (marriage_year==year and not later_only()):return True
    for (a,b),edge in world.graph.edges.items():
        if pid not in (a,b):continue
        other=b if a==pid else a
        if other not in world.characters:continue
        kinds=[]
        marker_index=next((i for i,h in enumerate(edge.history) if h.get("event_index")==step.event_index and str(h.get("kind","")).startswith("journey_")),None)
        for i,h in enumerate(edge.history):
            k=h.get("kind")
            if k not in {"marriage","dating","romance","romantic_start","dating_end","romantic_end","breakup","divorce"}:continue
            hy=h.get("year")
            if type(hy) is not int:return True
            if hy>year:continue
            if hy==year and ((marker_index is not None and i>marker_index) or (marker_index is None and later_only(other))):continue
            kinds.append(k)
        if "marriage" in kinds:return True
        death=world.characters[other].death_year
        if death is not None and death<year:continue
        if kinds and kinds[-1] in {"dating","romance","romantic_start"} and other!=adopted_partner:return True
    return False


# Organic romance requires both a genuine agent event and the matching
# active graph marker, not a user-supplied romantic narrative or bare tag.
# Existing saves have actor_id=None for these old agents. Their exact
# description identifies the protagonist and target, with the target alone
# in involved. The relationship edge additionally anchors both identities.
_ROMANTIC_KINDS={"dating","romance","romantic_start","dating_end","romantic_end","breakup","divorce","marriage"}
_ACTIVE_ORGANIC={"dating","romance","romantic_start"}


def _organic_evidence(world,p,n,step=None):
    edge=world.graph.get(p,n)
    reverse=world.graph.get(n,p)
    if edge is None or reverse is None or p==n or p not in world.characters or n not in world.characters:
        return None
    if len(world.event_log)>MAX_EVENTS:
        return None
    year=world.current_year if step is None else step.year
    end=len(world.event_log) if step is None else step.proposal_event_index
    if end is None:
        return None
    # For historical admission use only markers preceding the explicit
    # acknowledgment. Later same-year history cannot fabricate consent.
    histories=[]
    for rel in (edge,reverse):
        found=[]
        for h in rel.history:
            if step is not None and h.get("event_index")==step.event_index and str(h.get("kind","")).startswith("journey_"):
                break
            if h.get("kind") in _ROMANTIC_KINDS:
                hy=h.get("year")
                if type(hy) is not int:
                    return None
                if hy<=year:
                    found.append(h)
        histories.append(found)
    forward,backward=histories
    if not forward or forward[-1]["kind"] not in _ACTIVE_ORGANIC:
        return None
    if any(h["kind"]=="marriage" for h in forward+backward):
        return None
    if backward and backward[-1]["kind"] not in _ACTIVE_ORGANIC:
        return None
    mark=forward[-1]
    source_year=mark["year"]
    player,npc=world.characters[p],world.characters[n]
    if source_year<max(player.birth_year,npc.birth_year)+18:
        return None
    if any(c.death_year is not None and c.death_year<source_year for c in (player,npc)):
        return None
    specs={
        "dating":("agent:dating",["social","dating","dating_start"],f"Started dating {npc.name}",f"{player.name} starts seeing {npc.name}."),
        "romance":("agent:dating",["social","dating","romance"],f"Falling for {npc.name}",f"{player.name} and {npc.name} grow closer — dating becomes romance."),
        "romantic_start":("agent:social",["family","romance","partner_seed"],"Began a relationship",f"{player.name} starts seeing {npc.name}."),
    }
    origin,tags,title,description=specs[mark["kind"]]
    matches=[i for i,e in enumerate(world.event_log[:end]) if e.year==source_year and e.origin==origin
        and e.tags==tags and e.title==title and e.description==description and e.involved==[n]
        and e.actor_id in (None,p)]
    if len(matches)!=1:return None
    # No later organically recorded end of this specific pair before consent.
    i=matches[0]
    if any(e.origin=="agent:dating" and e.involved==[n] and e.tags==["social","dating","dating_end"]
           for e in world.event_log[i+1:end]):
        return None
    return i


def _positive(world,index,player,target):
    e=_ref(world,index)
    if e.actor_id!=player:return False
    direct=e.origin=="rule:living_relationships" and e.tags in (["living_relationship","appreciate"],["living_relationship","kept"]) and e.involved==[player,target]
    annual=e.origin=="rule:engine" and e.tags[:1]==["player_action"] and len(e.tags)>1 and e.tags[1] in {"family","social"} and target in e.involved
    moment=e.origin=="rule:living_moments" and e.tags[:2]==["living_moment","completed"] and e.involved==[player,target] and e.impacts.get("enjoyment",0)>0
    travel=e.origin=="rule:shared_journeys" and e.tags[:3]==["shared_journey","travel","completed"] and e.involved==[player,target] and e.impacts.get("enjoyment",0)>0
    if not (direct or annual or moment or travel):return False
    # Authentic simulation source event AND specifically linked positive NPC
    # memory. Money gifts, promises not yet kept, mere score, secret claims,
    # shared financial goals and narrative statements cannot qualify.
    return any(m.year==e.year and m.valence>0 and m.involved==[player,target] and f"event_index:{index}" in m.tags and
               ((direct and m.tags[:2]==e.tags) or (annual and m.tags[:1]==["annual_contact"]) or (moment and m.tags[:2]==["living_moment","completed"]) or (travel and m.tags[:2]==["shared_journey","completed"]))
               for m in world.characters[target].memories)


def _evidence(world,player,target,after=-1):
    if len(world.event_log)>=MAX_EVENTS:raise ValueError("Relationship evidence capacity exhausted")
    for i in range(len(world.event_log)-1,max(after,-1),-1):
        e=world.event_log[i]
        if 0<=world.current_year-e.year<=3 and _positive(world,i,player,target):return i
    return None


def _marker_kind(step):
    if step.action=="invite_date":return "journey_dating" if step.response=="accept" else "journey_declined"
    if step.action=="commit_relationship":return "journey_commitment" if step.response=="accept" else "journey_commit_declined"
    return {"withdraw":"journey_withdrawn","npc_end":"journey_ended","close_impossible":"journey_impossible"}[step.action]


def _marker(j,step,event):
    return {"kind":_marker_kind(step),"year":step.year,"delta_aff":0.0,"delta_trust":0.0,"summary":event.description,
            "event_index":step.event_index,"journey_id":j.journey_id,"actor_id":event.actor_id}


def _organic_closure_marker(world,j,step):
    """End the previously adopted legacy marker, without erasing it.

    Explicit decline of the acknowledgment is not an invented breakup.
    Only a later, authoritative journey closure supersedes the old marker.
    """
    first=j.steps[0]
    if (first.response!="accept" or step.action not in {"withdraw","npc_end","close_impossible"}
            or _organic_evidence(world,j.protagonist_id,j.participant_id,first)!=first.evidence_index):
        return None
    return {"kind":"romantic_end","year":step.year,"delta_aff":0.0,"delta_trust":0.0,
            "summary":"explicit journey closed the adopted organic relationship",
            "event_index":step.event_index,"journey_id":j.journey_id,"actor_id":_actor(j,step)}


def _actor(j,step):
    return j.participant_id if step.action in {"invite_date","commit_relationship","npc_end"} else j.protagonist_id if step.action=="withdraw" else None


def _event_tags(jid,action,phase,digest,reason):return ["relationship_journey",jid,action,phase,digest,reason]


def validate_world(world: WorldState)->None:
    """Exact structural provenance; no orphan/reused events or graph markers."""
    journeys = [*world.closed_journeys,world.relationship_journey]
    ids = set()
    pairs = set()
    end = -1
    for j in journeys:
        if j is None:
            if ids:
                raise ValueError("Missing latest relationship")
            continue
        pair = (j.protagonist_id,j.participant_id)
        if pair in pairs or j.journey_id in ids or type(j.steps[0].proposal_event_index) is not int or j.steps[0].proposal_event_index<=end:
            raise ValueError("Repeated or overlapping partnership")
        if j is not world.relationship_journey and j.status not in TERMINAL:
            raise ValueError("Open partnership in archive")
        ids.add(j.journey_id)
        pairs.add(pair)
        end = j.steps[-1].event_index
        _validate_one(world,j)
    if any(e.origin==ORIGIN and (len(e.tags)!=6 or e.tags[1] not in ids) for e in world.event_log):
        raise ValueError("Orphan journey history")
    for edge in world.graph.edges.values():
        if any(str(h.get("kind","")).startswith("journey_") and h.get("journey_id") not in ids for h in edge.history):
            raise ValueError("Orphan journey marker")


def at_event(world,p,n,index):
    return next((j for j in [*world.closed_journeys, world.relationship_journey] if j
                 and (j.protagonist_id,j.participant_id)==(p,n) and j.steps[0].event_index<index
                 and (j.status in ACTIVE or j.steps[-1].event_index>=index)),None)


def _validate_one(world,j):
    events={i for i,e in enumerate(world.event_log) if e.origin==ORIGIN and e.tags[1:2]==[j.journey_id]}
    markers={(a,b):[h for h in edge.history if str(h.get("kind","")).startswith("journey_") and h.get("journey_id")==j.journey_id] for (a,b),edge in world.graph.edges.items()}
    markers={k:v for k,v in markers.items() if v}
    if j is None:
        if events or markers:raise ValueError("Orphan journey history")
        return
    j=RelationshipJourney.model_validate(j.model_dump());p,n=j.protagonist_id,j.participant_id
    if world.schema_version!=2 or j.journey_id!=_id(world,p,n,j.start_year) or any(x not in world.characters or world.characters[x].id!=x for x in (p,n)):
        raise ValueError("Invalid journey identity or ruleset")
    if _kin(world,p,n):raise ValueError("Journey participants are kin")
    declared=[];expected=[];prior=None
    first=j.steps[0]
    organic = _organic_evidence(world,p,n,first)==first.evidence_index
    for step in j.steps:
        e=_ref(world,step.event_index);declared.append(step.event_index)
        if e.year!=step.year or e.origin!=ORIGIN or e.involved!=[p,n] or e.actor_id!=_actor(j,step) or e.tags!=_event_tags(j.journey_id,step.action,step.response,step.offer_digest,step.reason) or e.impacts:
            raise ValueError("Journey response evidence mismatch")
        if step.action in {"invite_date","commit_relationship"}:
            request=_ref(world,step.proposal_event_index);declared.append(step.proposal_event_index)
            if (request.year!=step.year or request.origin!=ORIGIN or request.involved!=[p,n] or request.actor_id!=p or
                request.tags!=_event_tags(j.journey_id,step.action,"request",step.offer_digest,step.reason) or request.impacts or request.cause_id!=step.evidence_index or e.cause_id!=step.proposal_event_index):
                raise ValueError("Invitation request evidence mismatch")
            if not (organic and step is first):
                if not _positive(world,step.evidence_index,p,n) or not 0<=step.year-_ref(world,step.evidence_index).year<=3:
                    raise ValueError("Invitation lacks positive recorded contact")
            for pid in (p,n):
                partner=(n if pid==p else p) if organic else None
                if _legacy_commitment_at(world,pid,step,partner):raise ValueError("Historical invitation conflicts with recorded prior relationship")
                person=world.characters[pid]
                if step.year-person.birth_year<18:raise ValueError("Minor in romantic journey")
                d=person.death_year
                if d is not None and (d<step.year or (d==step.year and not any(i>step.event_index and v.year==d and "death" in v.tags and pid in v.involved for i,v in enumerate(world.event_log)))):
                    raise ValueError("Consent after participant death")
        else:
            if e.cause_id!=step.evidence_index or prior is None:
                raise ValueError("Journey closure evidence mismatch")
            if step.action=="withdraw" and step.evidence_index!=prior.event_index:
                raise ValueError("Withdrawal lacks current journey evidence")
            if step.action=="npc_end":
                cause=_ref(world,step.evidence_index)
                if cause.origin!="rule:living_relationships" or cause.tags not in (["living_relationship","broken"],["living_relationship","missed"]) or cause.involved!=[p,n] or step.evidence_index<=j.steps[0].event_index:
                    raise ValueError("NPC ending lacks recorded conflict evidence")
            if step.action=="close_impossible":
                if step.evidence_index!=prior.event_index and not set(_ref(world,step.evidence_index).involved)&{p,n}:
                    raise ValueError("Unrelated impossible closure evidence")
                if world.protagonist_id==p and not any(world.characters[pid].death_year is not None and world.characters[pid].death_year<=step.year for pid in (p,n)):
                    raise ValueError("Impossible closure lacks death or succession")
        expected.append(_marker(j,step,e));prior=step
    if len(set(declared))!=len(declared) or set(declared)!=events:raise ValueError("Missing or orphan journey events")
    if markers!={(p,n):expected,(n,p):expected}:raise ValueError("Journey directional relationship history mismatch")
    if organic:
        closing=_organic_closure_marker(world,j,j.steps[-1])
        for a,b in ((p,n),(n,p)):
            records=[h for h in world.graph.get(a,b).history if h.get("kind")=="romantic_end" and h.get("journey_id")==j.journey_id]
            if records!=([closing] if closing else []):
                raise ValueError("Adopted organic closure marker mismatch")
    if j.status in ACTIVE and (world.protagonist_id!=p or not _adult(world,p) or not _adult(world,n) or _legacy_commitment(world,p,n if organic else None) or _legacy_commitment(world,n,p if organic else None)):
        raise ValueError("Active journey has ineligible or conflicting participants")


def validate_committed_world(world: WorldState)->None:
    validate_world(world)


def recorded_commitment_contacts(world: WorldState, pid: str) -> list[dict]:
    """Conservative evidence from the same markers used by eligibility."""
    found: dict[str, str] = {}
    for (a, b), edge in world.graph.edges.items():
        if pid not in (a, b):
            continue
        other = b if a == pid else a
        if other == pid or other not in world.characters:
            continue
        kinds = [h.get("kind") for h in edge.history]
        markers = [k for k in kinds if k in {"dating", "romance", "romantic_start", "dating_end", "romantic_end", "breakup", "divorce"}]
        if "marriage" in kinds:
            found[other] = "recorded marriage marker"
        elif world.characters[other].death_year is None and markers and markers[-1] in {"dating", "romance", "romantic_start"}:
            found.setdefault(other, "recorded romance marker")
    return [{"target_id": i, "name": world.characters[i].name, "basis": found[i]}
            for i in sorted(found)[:12]]


def invitation_blocker(world: WorldState, target: str) -> str | None:
    """Use the same eligibility rules in the read-only offer and preview."""
    p = world.protagonist_id
    if world.schema_version != 2 or getattr(world, "_historical_money_replay", False):
        return "An explicit invitation requires current corrected rules."
    if not _adult(world, p):
        return "Your character must be a living adult."
    prior = world.relationship_journey
    if prior is not None:
        if prior.status in ACTIVE:
            return "End the current relationship before another invitation."
        if len(world.closed_journeys)>=15:
            return "Relationship history capacity reached."
        if any((j.protagonist_id,j.participant_id)==(p,target) for j in [*world.closed_journeys,prior]):
            return "A closed partnership cannot be reopened."
    if len(world.event_log)+2 >= MAX_EVENTS:
        return "Journey evidence capacity exhausted."
    if p == target:
        return "A dating invitation requires another person."
    person = world.characters.get(target)
    if person is None or person.id != target:
        return "This contact does not resolve to a recorded person."
    if person.death_year is not None:
        return "This contact is deceased."
    age = world.current_year - person.birth_year
    if age < 18:
        return f"This contact is {age} years old in the recorded year; dating requires a living adult age 18 or older."
    if _kin(world, p, target):
        return "This contact is excluded by the recorded kinship rules."
    if world.graph.get(p, target) is None or world.graph.get(target, p) is None:
        return "Known reciprocal contact required."
    organic = _organic_evidence(world,p,target) is not None
    if _legacy_commitment(world, p,target if organic else None):
        known = recorded_commitment_contacts(world, p)
        detail = (" Recorded marker involving " + ", ".join(x["name"] for x in known) + ".") if known else " No named counterpart is established by the blocking marker."
        return "Your character has an existing recorded relationship; this invitation cannot start a second partnership." + detail
    if _legacy_commitment(world, target,p if organic else None):
        return "This contact has an existing recorded relationship; a new invitation is unavailable."
    return None


def status(world: WorldState)->dict[str,Any]:
    validate_world(world);j=world.relationship_journey
    from .personal_contracts import stage,union_record
    record=union_record(world,j)
    inherited=bool(j and j.protagonist_id!=world.protagonist_id)
    marriage={"union":record} if record and not inherited else {}
    history=[x.model_dump() for x in world.closed_journeys]
    if inherited:
        history.append(j.model_dump())
    if j is None or j.status in TERMINAL:
        from aetherweave.simulation.living_relationships import contacts
        candidates = []
        for contact in contacts(world):
            blocker = invitation_blocker(world, contact["id"])
            candidates.append({**contact, "eligible": blocker is None, "reason": blocker})
        eligible = [c for c in candidates if c["eligible"]]
        return {**marriage,"stage":stage(world,j) if j and not inherited else "unstarted",
                "participant_name":world.characters[j.participant_id].name if j and not inherited else None,
                "journey":j.model_dump() if j and not inherited else None,"history":history,"choices":["invite_date"] if eligible else [],
                "invitation_contacts":candidates,
                "recorded_commitments":recorded_commitment_contacts(world, world.protagonist_id),
                "note":"Eligibility is not acceptance. Preview an eligible contact for their independent response."
                       if eligible else "No invitation is currently offered. Inspect an existing relationship or spend time with a contact instead; no romance changes automatically from this read."}
    from .personal_contracts import married
    choices=[]
    if j.status in ACTIVE and world.protagonist_id==j.protagonist_id:
        choices=["withdraw"]
        if j.status=="dating" and not any(s.action=="commit_relationship" for s in j.steps) and world.current_year>j.start_year:choices.insert(0,"commit_relationship")
    return {**marriage,"stage":stage(world,j),"history":[x.model_dump() for x in world.closed_journeys],"journey":j.model_dump(),"journey_digest":j.digest(),"choices":choices,
            "participant_name":world.characters[j.participant_id].name,"note":("Married. Withdrawal ends this marriage and any shared household. Parenting is not authorized."
                   if married(world,j) else "Ceremony and household decisions each require a separate invitation.")}


def preview(world: WorldState,target_id: str,action: str)->dict[str,Any]:
    validate_world(world)
    if (world.schema_version!=2 or getattr(world,"_historical_money_replay",False) or type(target_id) is not str or not 1<=len(target_id)<=128 or type(action) is not str or action not in ACTIONS):raise ValueError("Invalid relationship invitation")
    p=world.protagonist_id;n=target_id;j=world.relationship_journey
    if not _adult(world,p) or not _adult(world,n) or p==n or _kin(world,p,n):raise ValueError("Only distinct living non-kin adults may participate")
    if world.graph.get(p,n) is None or world.graph.get(n,p) is None:raise ValueError("Known reciprocal contact required")
    if len(world.event_log)+2>=MAX_EVENTS:raise ValueError("Journey evidence capacity exhausted")
    if action=="invite_date":
        blocker = invitation_blocker(world, n)
        if blocker is not None:
            raise ValueError(blocker)
        after=-1
    else:
        if j is None or j.status not in ACTIVE or (p,n)!=(j.protagonist_id,j.participant_id):raise ValueError("No current journey for this contact")
        if action=="withdraw":after=-1
        else:
            if j.status!="dating" or any(s.action=="commit_relationship" for s in j.steps) or world.current_year<=j.start_year:raise ValueError("Commitment invitation is not available")
            after=j.steps[0].event_index
    if action=="withdraw":
        response,reason,evidence="withdraw","player_choice",j.steps[-1].event_index
    else:
        organic_source = _organic_evidence(world,p,n) if action=="invite_date" else None
        evidence=organic_source if organic_source is not None else _evidence(world,p,n,after)
        if evidence is None:
            response,reason="refuse","missing_positive_contact"
        else:
            # NPC's own recorded attitudes and values. No gender/orientation
            # inference, no player-supplied answer, no assets used as affection.
            incoming=world.graph.get(n,p);outgoing=world.graph.get(p,n);npc=world.characters[n]
            trust=32 if action=="invite_date" else 50
            affection=5 if action=="invite_date" else 15
            if incoming.conflict>=50 or incoming.trust<trust or incoming.affection<affection or outgoing.trust<20:
                response,reason="decline","not_ready"
            elif npc.values_alignment.get("family",0.5)<0.15:
                response,reason="decline","different_priorities"
            else:response,reason="accept","recorded_readiness"
    offer={"target_id":n,"protagonist_id":p,"action":action,"year":world.current_year,"journey_digest":j.digest() if j else None,
           "evidence_index":evidence,"response":response,"reason":reason}
    if action=="withdraw":
        from .personal_contracts import married
        if married(world,j):
            offer["divorce"]=True
            offer["effect"]="End the fictional marriage and shared household. Individual title and balances remain unchanged."
    if action=="invite_date" and organic_source is not None:
        offer["existing_recorded_romance"]=True
        offer["acknowledgment_note"]="Existing recorded relationship; this asks the same partner for an independent acknowledgment, not a second relationship."
    # Same-year change of attitudes invalidates even a coincidentally identical
    # answer; financial status intentionally excluded.
    incoming=world.graph.get(n,p);outgoing=world.graph.get(p,n)
    basis=[incoming.trust,incoming.affection,incoming.conflict,outgoing.trust,world.characters[n].values_alignment.get("family",0.5)]
    offer["offer_digest"]=_digest([offer,basis])
    return {**offer,"note":"Fictional engine response. Present exact proposed step and ask the player before committing."}


def _append(world,events,jid,p,n,action,phase,digest,reason,actor,cause,description):
    i=len(world.event_log)+len(events)
    if i>=MAX_EVENTS:raise ValueError("Journey evidence capacity exhausted")
    events.append(Event(year=world.current_year,category="social",title="Relationship journey: "+action,description=description,
        involved=[p,n],actor_id=actor,cause_id=cause,origin=ORIGIN,tags=_event_tags(jid,action,phase,digest,reason),ripple_horizon=0))
    return i


def _install(world,new,events):
    trial=world.model_copy(deep=False);trial.graph=world.graph.model_copy(deep=True)
    trial.event_log=[*world.event_log,*events];trial.relationship_journey=new
    if world.relationship_journey and world.relationship_journey.journey_id!=new.journey_id:
        trial.closed_journeys=[*world.closed_journeys,world.relationship_journey]
    step=new.steps[-1];event=trial.event_log[step.event_index]
    closure=_organic_closure_marker(trial,new,step)
    for a,b in ((new.protagonist_id,new.participant_id),(new.participant_id,new.protagonist_id)):
        edge=trial.graph.get(a,b)
        if edge is None:raise ValueError("Missing reciprocal relationship")
        edge.history.append(_marker(new,step,event))
        if closure is not None:edge.history.append(dict(closure))
    validate_world(trial)
    world.closed_journeys=trial.closed_journeys
    world.graph,world.event_log,world.relationship_journey=trial.graph,trial.event_log,new
    return event


def decide(world: WorldState,target_id: str,action: str,offer_digest: str)->Event:
    offer=preview(world,target_id,action)
    if type(offer_digest) is not str or offer_digest!=offer["offer_digest"] or offer["response"]=="refuse":raise ValueError("Stale or unavailable relationship offer")
    j=world.relationship_journey;p,n=world.protagonist_id,target_id;year=world.current_year
    if action=="invite_date":j=None
    jid=j.journey_id if j else _id(world,p,n,year);events=[];response=offer["response"];reason=offer["reason"];evidence=offer["evidence_index"]
    name=world.characters[n].name;proposal=None
    if action=="withdraw":
        desc=offer.get("effect","The player ended the fictional relationship. No blame or payment is inferred.");status_value="withdrawn";actor=p;cause=evidence
    else:
        proposal=_append(world,events,jid,p,n,action,"request",offer_digest,reason,p,evidence,
            "Player explicitly asked the existing fictional partner to acknowledge their recorded relationship."
            if offer.get("existing_recorded_romance") else "Player explicitly asked about a fictional relationship step.")
        actor=n;cause=proposal
        if action=="invite_date":status_value="dating" if response=="accept" else "declined"
        else:status_value="committed" if response=="accept" else "dating"
        subject="existing relationship acknowledgment" if offer.get("existing_recorded_romance") else ("dating invitation" if action=="invite_date" else "relationship commitment")
        desc=f"{name} {'accepted' if response=='accept' else 'declined'} the {subject}: {reason.replace('_',' ')}. This is not marriage."
    idx=_append(world,events,jid,p,n,action,response,offer_digest,reason,actor,cause,desc)
    step=JourneyStep(action=action,response=response,reason=reason,year=year,evidence_index=evidence,proposal_event_index=proposal,event_index=idx,offer_digest=offer_digest)
    updated=RelationshipJourney(journey_id=jid,protagonist_id=p,participant_id=n,start_year=j.start_year if j else year,status=status_value,steps=[*(j.steps if j else []),step])
    return _install(world,updated,events)


def close_invalid(world: WorldState,*,cause_id: int|None=None)->Event|None:
    j=world.relationship_journey
    if j is None or j.status in TERMINAL:return None
    p,n=j.protagonist_id,j.participant_id;events=[]
    if world.protagonist_id!=p or not _adult(world,p) or not _adult(world,n):
        action,response,reason,actor,status_value="close_impossible","impossible","life_ended_or_succeeded",None,"impossible"
        evidence=cause_id if cause_id is not None else j.steps[-1].event_index
        desc="The relationship closed because a participant died or the player's identity changed. Consent cannot pass to an heir."
    else:
        # No invented breakup: severe recorded NPC conflict AND a later
        # actual broken/missed commitment are required for independent ending.
        rel=world.graph.get(n,p)
        if rel is None or (rel.trust>=15 and rel.conflict<75):return None
        evidence=next((i for i in range(len(world.event_log)-1,j.steps[0].event_index,-1) if world.event_log[i].origin=="rule:living_relationships" and world.event_log[i].tags in (["living_relationship","broken"],["living_relationship","missed"]) and world.event_log[i].involved==[p,n]),None)
        if evidence is None:return None
        action,response,reason,actor,status_value="npc_end","end","recorded_broken_commitment",n,"ended"
        desc=f"{world.characters[n].name} ended the fictional relationship after a recorded broken or missed commitment and serious conflict or low trust."
    from .personal_contracts import union_record
    if union_record(world,j):
        desc=("The spouse ended the fictional marriage after a recorded breach and serious conflict. The shared household, if any, ended."
              if action=="npc_end" else "The marriage and any shared household ended. Neither consent nor title transfers to an heir.")
    digest=_digest([j.digest(),action,reason,evidence,world.current_year])
    idx=_append(world,events,j.journey_id,p,n,action,response,digest,reason,actor,evidence,desc)
    step=JourneyStep(action=action,response=response,reason=reason,year=world.current_year,evidence_index=evidence,event_index=idx,offer_digest=digest)
    updated=RelationshipJourney(journey_id=j.journey_id,protagonist_id=p,participant_id=n,start_year=j.start_year,status=status_value,steps=[*j.steps,step])
    return _install(world,updated,events)


def verify_journey_transition(before: WorldState,after: WorldState,action: str)->None:
    validate_committed_world(before);validate_committed_world(after)
    old,new=before.relationship_journey,after.relationship_journey
    if after.event_log[:len(before.event_log)]!=before.event_log:raise ValueError("Earlier journey evidence changed")
    if before.closed_journeys!=after.closed_journeys:
        if (not old or old.status not in TERMINAL or not new or
            after.closed_journeys!=[*before.closed_journeys,old] or action!="relationship_journey_decide"):
            raise ValueError("Unauthorized relationship archive change")
        trial=before.model_copy(deep=True)
        decide(trial,new.participant_id,"invite_date",new.steps[0].offer_digest)
        if trial.model_dump()!=after.model_dump():
            raise ValueError("Relationship succession differs from replay")
        return
    if old is None:
        if new is None:
            if action=="relationship_journey_decide":raise ValueError("Explicit step must append one decision")
            return
        if action!="relationship_journey_decide" or len(new.steps)!=1:raise ValueError("Only explicit invitation can create journey")
    elif new is None:raise ValueError("Journey history removed")
    elif old.status in TERMINAL:
        if old!=new or action=="relationship_journey_decide":raise ValueError("Terminal journey immutable")
        return
    elif old==new:
        if action=="relationship_journey_decide":raise ValueError("Explicit step must append one decision")
        return
    else:
        if old.model_dump(exclude={"steps","status"})!=new.model_dump(exclude={"steps","status"}) or new.steps[:-1]!=old.steps or len(new.steps)!=len(old.steps)+1:
            raise ValueError("Earlier journey decisions changed")
        if action=="relationship_journey_decide":
            if new.steps[-1].action not in ACTIONS:raise ValueError("Unapproved NPC closure")
        elif action in {"play_one_year","play_planned_year","continue_as_heir"}:
            if new.steps[-1].action not in {"npc_end","close_impossible"}:raise ValueError("Only independent closure may occur on annual progression")
        else:raise ValueError("Unrelated writer changed journey")
    if action=="relationship_journey_decide":
        if before.current_year!=after.current_year:raise ValueError("Relationship invitation changed time")
        expected=before.graph.model_copy(deep=True);step=new.steps[-1];event=after.event_log[step.event_index]
        closure=_organic_closure_marker(after,new,step)
        for a,b in ((new.protagonist_id,new.participant_id),(new.participant_id,new.protagonist_id)):
            expected.get(a,b).history.append(_marker(new,step,event))
            if closure is not None:expected.get(a,b).history.append(dict(closure))
        if after.graph!=expected or before.model_dump(exclude={"relationship_journey","event_log","graph"})!=after.model_dump(exclude={"relationship_journey","event_log","graph"}):raise ValueError("Explicit invitation changed unrelated state")
        if len(after.event_log)-len(before.event_log)!=(2 if step.action in {"invite_date","commit_relationship"} else 1):raise ValueError("Unexpected invitation event count")
        # Explicit transition can be checked against the authoritative current
        # preview, including whether the legacy exception was justified.
        trial=before.model_copy(deep=True)
        decide(trial,new.participant_id,step.action,step.offer_digest)
        if trial.model_dump()!=after.model_dump():raise ValueError("Journey response differs from exact replay")


def verify_journey_persistence(before: WorldState,after: WorldState)->None:
    """Monotonic local snapshot sink, including several unsaved real turns."""
    validate_committed_world(before);validate_committed_world(after)
    old,new=before.relationship_journey,after.relationship_journey
    if before.closed_journeys!=after.closed_journeys:
        if after.closed_journeys[:len(before.closed_journeys)]!=before.closed_journeys or len(after.closed_journeys)<=len(before.closed_journeys):
            raise ValueError("Relationship archive removed or changed")
        if after.event_log[:len(before.event_log)]!=before.event_log:
            raise ValueError("Relationship history changed")
        archived=after.closed_journeys[len(before.closed_journeys)]
        if old and (archived.journey_id!=old.journey_id or archived.steps[:len(old.steps)]!=old.steps):
            raise ValueError("Previous partnership changed")
        if before.current_year==after.current_year:
            verify_journey_transition(before,after,"relationship_journey_decide")
        return
    if old is None and new is None:return
    if after.event_log[:len(before.event_log)]!=before.event_log:raise ValueError("Persisted journey event prefix changed")
    if old is not None:
        if new is None or old.model_dump(exclude={"steps","status"})!=new.model_dump(exclude={"steps","status"}) or new.steps[:len(old.steps)]!=old.steps:
            raise ValueError("Persisted journey history removed or rewritten")
        if old.status in TERMINAL and old!=new:raise ValueError("Persisted terminal journey immutable")
    if old!=new and before.current_year==after.current_year:
        if before.protagonist_id!=after.protagonist_id:
            verify_journey_transition(before,after,"continue_as_heir")
        else:
            verify_journey_transition(before,after,"relationship_journey_decide")
