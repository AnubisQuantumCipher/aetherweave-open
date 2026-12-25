"""Bounded same-year, consented fictional outings; no calendar clock or free prose writes."""
from __future__ import annotations

import hashlib
import json
import math
from collections import Counter
from typing import Literal

from aetherweave.models.state import Event, Memory, WorldState
from aetherweave.models.family import FamilyTree, excludes_romance
from aetherweave.simulation.life_context import derive_life_context

Activity = Literal["gym", "healthy_dinner", "movie", "walk", "coffee", "museum", "cook_together", "study", "park"]
Mode = Literal["social", "date"]
# label, fictional total cost in cents (player pays for both), minutes, fitness, stress relief
CATALOG = {
    "gym": ("gym workout", 2000, 60, 0.4, 0.004),
    "healthy_dinner": ("healthy dinner", 4500, 75, 0.1, 0.003),
    "movie": ("movie", 2400, 120, 0., 0.005),
    "walk": ("walk", 0, 45, 0.2, 0.005),
    "coffee": ("coffee and conversation", 1200, 45, 0., 0.003),
    "museum": ("museum visit", 3000, 90, 0., 0.004),
    "cook_together": ("cook together", 1600, 75, 0.1, 0.004),
    "study": ("study together", 0, 60, 0., 0.001),
    "park": ("time at the park", 0, 60, 0.1, 0.004),
}
ORIGIN = "rule:living_moments"
MAX_EVENTS = 20_000
MAX_PER_YEAR = 8
MAX_PER_CONTACT = 2


def _digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode()).hexdigest()


def _agenda(activities):
    if (type(activities) is not list or not 1 <= len(activities) <= 3
            or any(type(a) is not str or a not in CATALOG for a in activities)
            or len(set(activities)) != len(activities)):
        raise ValueError("Choose one to three distinct activities from the catalog.")
    return [CATALOG[a] for a in activities]


def _unavailable(person, year):
    return (person.death_year is not None or person.birth_year > year or
            any(c.caught and c.sentence_years > 0 and c.year <= year < c.year+c.sentence_years
                for c in person.criminal_history) or
            any(c.severity >= 0.5 for c in person.health.chronic_conditions))


def _record_tags(phase, mode, activities, digest, response, reason):
    return ["living_moment", phase, mode, ",".join(activities), digest, response, reason]


def _records(world):
    return [(i,e) for i,e in enumerate(world.event_log[:MAX_EVENTS]) if e.origin == ORIGIN]


TIME_TAG = "social_time_v1"
TIME_INDEX = "social_completion_index"


def _matches_time(promise, index, done, pair, year, completion):
    # The caller validates the full request -> NPC response -> completion chain.
    return (promise.origin == "rule:living_relationships" and promise.tags == ["living_relationship", "promise"]
            and promise.actor_id == pair[0] and promise.involved == pair and promise.cause_id is None
            and promise.year + 1 == year == promise.impacts.get("due_year") and index < completion - 2
            and done.origin == ORIGIN and done.year == year and done.involved == pair
            and done.tags[:3] == ["living_moment", "completed", "social"]
            and done.tags[5:] == ["accept", "ready"])


def _validate_time_links(events):
    used = set()
    resolutions = Counter(e.cause_id for e in events if e.origin == "rule:living_relationships"
                          and e.tags[:1] == ["living_relationship"]
                          and e.tags[1:2] in (["kept"], ["broken"], ["missed"], ["cancelled"]))
    for i, event in enumerate(events):
        marked = TIME_TAG in event.tags or TIME_INDEX in event.impacts
        if event.origin != "rule:living_relationships" or event.tags[:2] != ["living_relationship", "kept"]:
            if marked:
                raise ValueError("Unexpected shared-time evidence")
            continue
        if not marked:
            if event.title == "Promise kept through recorded outing":
                raise ValueError("Missing shared-time evidence")
            continue  # Historical keeps cannot establish a new outing.
        source = event.cause_id
        value = event.impacts.get(TIME_INDEX)
        if (event.tags != ["living_relationship", "kept", TIME_TAG] or len(event.involved) != 2
                or set(event.impacts) != {"trust_delta", "affection_delta", TIME_INDEX}
                or not 0 <= event.impacts["trust_delta"] <= 8.000001
                or not 0 <= event.impacts["affection_delta"] <= 6.500001
                or event.actor_id != event.involved[0] or type(source) is not int
                or type(value) not in (float, int) or not 0 <= source < value < i
                or value != int(value) or value in used or resolutions[source] != 1
                or not _matches_time(events[source], source, events[int(value)], event.involved, event.year, value)):
            raise ValueError("Invalid or reused shared-time evidence")
        used.add(value)


def completed_time(world, target, source):
    """Return one unused due-year social completion, never a preview or an intention."""
    validate_committed_world(world)
    events = world.event_log
    pair = [world.protagonist_id, target]
    if type(source) is not int or not 0 <= source < len(events) <= MAX_EVENTS:
        raise ValueError("Invalid promise reference")
    used = {e.impacts[TIME_INDEX] for e in events if TIME_INDEX in e.impacts}
    return next((i for i, e in _records(world) if i not in used and
                 _matches_time(events[source], source, e, pair, world.current_year, i)), None)


def validate_committed_world(world: WorldState):
    if any(e.origin == ORIGIN or TIME_TAG in e.tags or TIME_INDEX in e.impacts for e in world.event_log[MAX_EVENTS:]):
        raise ValueError("Moment exceeds evidence limit")
    rows = _records(world)
    # No new moment records can be created beyond the bounded evidence domain.
    if not rows:
        _validate_time_links(world.event_log[:MAX_EVENTS])
        return
    all_rows = {i:e for i,e in rows}
    counts, pairs = Counter(), Counter()
    seen = set()
    reading_steps = {(r.year, r.actor_id, r.contact_id): r.step_index
                     for r in world.reading_hours_v1 if r.contact_id is not None}
    for r in world.reading_hours_v1:
        if r.shared_minutes:
            counts[r.year, r.actor_id] += 1
            pairs[r.year, r.actor_id, r.contact_id] += 1
    for index, event in rows:
        if index in seen:
            continue
        if len(event.tags) != 7 or event.tags[:2] != ["living_moment","request"]:
            raise ValueError("Orphan moment event")
        _,_,mode,sequence,digest,response,reason = event.tags
        activities = sequence.split(",")
        specs = _agenda(activities)
        if (mode not in ("social","date") or response not in ("accept","decline","alternative") or
                reason not in ("ready","low_trust","different_preference","needs_rest") or
                len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest) or
                len(event.involved)!=2 or len(set(event.involved))!=2 or
                not all(pid in world.characters for pid in event.involved) or
                event.actor_id!=event.involved[0] or event.year>world.current_year or event.cause_id is not None):
            raise ValueError("Invalid moment request")
        p,n=event.involved
        for pid in (p,n):
            person=world.characters[pid]
            if event.year-person.birth_year < (18 if mode=="date" else 5) or (
                person.death_year is not None and person.death_year<event.year):
                raise ValueError("Ineligible historic moment participant")
        if mode=="date":
            from .relationship_journey import at_event
            journey=at_event(world,p,n,index)
            if (excludes_romance(world.graph,FamilyTree.from_graph(world.graph,character_ids=world.characters),p,n)
                or journey is None or (journey.protagonist_id,journey.participant_id)!=(p,n)
                or not any(step.action=="invite_date" and step.response=="accept" and step.event_index<index and step.year<=event.year for step in journey.steps)
                or any(step.action in ("withdraw","npc_end","close_impossible") and step.event_index<index for step in journey.steps)):
                raise ValueError("Romantic moment lacks active historic consent")
        if event.impacts!={"quoted_cents":float(sum(s[1] for s in specs)),"minutes":float(sum(s[2] for s in specs))}:
            raise ValueError("Moment quote mismatch")
        counts[(event.year,p)]+=1;pairs[(event.year,p,n)]+=1
        if counts[(event.year,p)]>MAX_PER_YEAR or pairs[(event.year,p,n)]>MAX_PER_CONTACT:
            raise ValueError("Moment capacity exceeded")
        reply=all_rows.get(index+1)
        if (reply is None or reply.tags!=_record_tags("response",mode,activities,digest,response,reason) or
                reply.year!=event.year or reply.involved!=event.involved or reply.actor_id!=n or
                reply.cause_id!=index or reply.impacts):
            raise ValueError("Missing exact moment response")
        if response == "decline" and reading_steps.get((event.year, p, n), -1) > index:
            raise ValueError("Reading contact follows a recorded outing refusal.")
        seen.update((index,index+1))
        if response=="accept":
            done=all_rows.get(index+2)
            if (done is None or done.tags!=_record_tags("completed",mode,activities,digest,response,reason) or
                    done.year!=event.year or done.involved!=event.involved or done.actor_id!=p or
                    done.cause_id!=index+1 or set(done.impacts)!={"spent_cents","minutes","vitality_delta","stress_delta","trust_delta","affection_delta","enjoyment"}):
                raise ValueError("Missing moment completion evidence")
            v=done.impacts
            if (v["spent_cents"]!=event.impacts["quoted_cents"] or v["minutes"]!=event.impacts["minutes"] or
                    not all(math.isfinite(x) for x in v.values()) or not -1<=v["enjoyment"]<=1 or
                    not 0<=v["vitality_delta"]<=0.71 or not -0.016<=v["stress_delta"]<=0.006 or
                    not -1.01<=v["trust_delta"]<=2.01 or not -1.01<=v["affection_delta"]<=3.01):
                raise ValueError("Moment completion outside measured bounds")
            seen.add(index+2)
    if seen!=set(all_rows):
        raise ValueError("Unpaired moment evidence")
    _validate_time_links(world.event_log[:MAX_EVENTS])


def status(world: WorldState):
    validate_committed_world(world)
    p=world.protagonist_id
    recent=[{"event_index":i,"year":e.year,"participants":e.involved,"activities":e.tags[3].split(","),
              "mode":e.tags[2],"response":e.tags[5],"description":e.description,"impacts":e.impacts}
             for i,e in _records(world) if p in e.involved and e.tags[1] in ("completed","response")]
    used=sum(1 for _,e in _records(world) if e.year==world.current_year and e.actor_id==p and e.tags[1]=="request")
    used += len(_discussions(world))
    return {"year":world.current_year,"remaining_proposals":max(0,MAX_PER_YEAR-used),"catalog":[
        {"id":a,"label":s[0],"cost_cents":s[1],"minutes":s[2]} for a,s in CATALOG.items()],
        "recent":recent[-8:],"note":"One bounded outing, not a new calendar clock. Read-only; preview exact sequence before confirming."}


def relationship_barriers(edge):
    """Shared social readiness checks on the contact's directed relationship."""
    conditions = []
    if edge.trust < 25:
        conditions.append("trust is low")
    if edge.affection < -10:
        conditions.append("affection is strained")
    if edge.conflict >= 55:
        conditions.append("conflict is high")
    return conditions


def _decline_feedback(edge):
    """Explain only active game checks. Never infer an NPC's motives."""
    conditions = relationship_barriers(edge)
    if not conditions:
        return ""
    return ("The current relationship record shows " + " and ".join(conditions)
            + ". Recording a refusal uses one proposal, costs $0 and takes no outing time. "
            "Give this person space for the rest of the year.")


def outing_refusals(world: WorldState) -> dict[str, int]:
    """First current-year response per contact, bounded by MAX_PER_YEAR."""
    validate_committed_world(world)
    refused = {}
    for index, event in _records(world):
        if (event.year == world.current_year and event.involved[0] == world.protagonist_id
                and event.tags[1] == "response" and event.tags[5] == "decline"):
            refused.setdefault(event.involved[1], index)
    return refused


def outing_boundary(world: WorldState, target: str) -> dict | None:
    """A recorded no closes this pair's outings in either mode until year end."""
    index = outing_refusals(world).get(target) if type(target) is str else None
    if index is None:
        return None
    return {"event_index": index, "year": world.current_year,
            "note": f"Outing declined in {world.current_year} (response #{index}). "
                    "No more outings with this person this year. You can leave it here. "
                    "A kind gesture does not imply agreement to a future outing."}


def _discussions(world):
    return [r.contact_id for r in world.reading_hours_v1
            if r.actor_id == world.protagonist_id and r.year == world.current_year and r.shared_minutes]


class OutingContextError(ValueError):
    """Player-safe precondition failure before an independent response is requested."""


def _mixed_age_context(world, player, npc, edge):
    """Only called for a reciprocal pair with exactly one adult."""
    actor, target = player.id, npc.id
    tree = FamilyTree.from_graph(world.graph, character_ids=world.characters)
    if excludes_romance(world.graph, tree, actor, target):
        return True
    # MentorAgent tags the pupil's outgoing edge. An arbitrary coaching
    # description, affection level or gift does not establish this role.
    if world.current_year - npc.birth_year >= 18 and len(edge.history) <= 128:
        tags = [h for h in edge.history if h.get("kind") == "mentor_tagged"]
        if len(tags) == 1:
            year = tags[0].get("year")
            if (type(year) is int and max(player.birth_year, npc.birth_year + 18) <= year
                    <= world.current_year and tags[0].get("summary") == f"recognized {npc.name} as a mentor"):
                return True
    # Keep an existing childhood friendship as the older friend turns 18.
    # Use the same two-year cohort as the initial world's seeded friends.
    if abs(player.birth_year - npc.birth_year) > 2:
        return False
    if target in {f"friend_{i}_of_{actor}" for i in range(3)}:
        return True
    from .living_relationships import _life_start
    for event in world.event_log[_life_start(world):MAX_EVENTS]:
        if (event.origin == "agent:social" and event.tags == ["social", "new_tie"]
                and event.involved == [target] and event.category == "social"
                and max(player.birth_year, npc.birth_year) + 5 <= event.year
                < min(player.birth_year, npc.birth_year) + 18 and event.year <= world.current_year):
            return True
    return False


def _participants(world: WorldState, target_id: str, mode: Mode):
    p=world.protagonist_id
    if (world.schema_version!=2 or type(target_id) is not str or not 1<=len(target_id)<=128 or
        p==target_id or target_id not in world.characters or mode not in ("social","date") or
        len(world.event_log)+3>MAX_EVENTS):
        raise ValueError("Invalid or unavailable outing proposal.")
    player,npc=world.protagonist(),world.characters[target_id]
    a,b=world.graph.get(p,target_id),world.graph.get(target_id,p)
    if a is None or b is None or min(world.current_year-player.birth_year,world.current_year-npc.birth_year)<5:
        raise ValueError("Choose a known reciprocal living contact age five or older.")
    if derive_life_context(world).status in ("deceased","hospitalized","incarcerated") or _unavailable(npc,world.current_year):
        raise ValueError("An outing is not available in the participants' present circumstances.")
    age=world.current_year-player.birth_year
    if (mode == "social" and (age < 18) != (world.current_year - npc.birth_year < 18)
            and not _mixed_age_context(world, player, npc, a)):
        raise OutingContextError(
            "A child and an adult need a recorded family, mentoring or childhood friendship "
            "connection for an outing. Choose another eligible contact. No invitation was sent.")
    if mode=="date":
        j=world.relationship_journey
        if (age<18 or world.current_year-npc.birth_year<18 or
            excludes_romance(world.graph,FamilyTree.from_graph(world.graph,character_ids=world.characters),p,target_id) or
            j is None or j.status not in ("dating","committed") or (j.protagonist_id,j.participant_id)!=(p,target_id)):
            raise ValueError("A date requires an active recorded journey between distinct living non-kin adults.")
    requests=[e for _,e in _records(world) if e.year==world.current_year and e.actor_id==p and e.tags[1]=="request"]
    discussions = _discussions(world)
    if (len(requests) + len(discussions) >= MAX_PER_YEAR or
            sum(e.involved == [p,target_id] for e in requests) + discussions.count(target_id) >= MAX_PER_CONTACT):
        raise ValueError("Yearly outing limit reached. Make other choices or advance explicitly.")
    return player, npc, a, b, age, len(requests) + len(discussions)


def outing_options(world: WorldState, target: str) -> dict:
    """Offer modes and age-appropriate activities. Preview still checks aggregate cost."""
    boundary = outing_boundary(world, target)
    if boundary:
        return {"modes": [], "activities": [], "boundary": boundary}
    modes = []
    activities = []
    for mode in ("social", "date"):
        try:
            player, _, _, _, age, _ = _participants(world, target, mode)
        except OutingContextError as exc:
            return {"modes": [], "activities": [], "blocker": str(exc)}
        except ValueError:
            continue
        modes.append(mode)
        paid = age >= 18 and player.finances.money_cents is not None
        activities = [key for key, spec in CATALOG.items() if paid or spec[1] == 0]
    return {"modes": modes, "activities": activities}


def preview(world: WorldState,target_id: str,activities: list[Activity],mode: Mode,budget_cents: int):
    specs=_agenda(activities)
    if type(budget_cents) is not int or not 0 <= budget_cents <= 100_000:
        raise ValueError("Invalid or unavailable outing proposal.")
    boundary = outing_boundary(world, target_id)
    if boundary:
        raise OutingContextError(boundary["note"] + " No new invitation was sent.")
    player, npc, a, b, age, count = _participants(world, target_id, mode)
    p = world.protagonist_id
    cost=sum(s[1] for s in specs);minutes=sum(s[2] for s in specs)
    if cost and (age<18 or player.finances.money_cents is None):
        raise OutingContextError(
            "Paid outings require an adult player with a verified fictional cash balance. No invitation was sent.")
    cash=player.finances.cents("liquid_savings")
    if cost>budget_cents or cost>cash:
        reason = ("your spending cap" if cost > budget_cents else "available savings")
        if cost > budget_cents and cost > cash:
            reason = "both your spending cap and available savings"
        raise OutingContextError(
            f"The outing costs ${cost // 100}.{cost % 100:02d}, above {reason}. "
            "No invitation was sent. Check living_moment_status for costs before choosing another agenda.")
    openness,_,extraversion,_,_=npc.traits.to_ocean_unit()
    pref=(openness+extraversion)/2
    feedback = _decline_feedback(b)
    if feedback:
        response, reason = "decline", "relationship_boundary"
    elif "gym" in activities and (npc.health.vitality<40 or player.health.vitality<40):
        response,reason="alternative","needs_rest"
    elif ("museum" in activities and openness<0.25 or "movie" in activities and pref<0.2):
        response,reason="alternative","different_preference"
    else:
        response,reason="accept","ready"
    offer={"target_id":target_id,"participant_name":npc.name,"protagonist_id":p,"year":world.current_year,
           "activities":activities,"labels":[s[0] for s in specs],"mode":mode,
           "budget_cents":budget_cents,"quoted_cents":cost,"minutes":minutes,
           "payer":"player for both","response":response,"reason":reason,
           "alternative_activities":["walk"] if response=="alternative" else [],
           "remaining_proposals":MAX_PER_YEAR-count}
    if feedback:
        offer["feedback"] = feedback
    offer["offer_digest"]=_digest([offer,world.seed,len(world.event_log),cash,
        b.trust,b.affection,b.conflict,a.trust,npc.traits.model_dump(),
        player.health.model_dump(),npc.health.model_dump(),world.relationship_journey.digest() if world.relationship_journey else None])
    return {**offer,"note":"This is a read-only fictional proposal, not consent or completion. Confirm the exact displayed agenda and cost; a decline or alternative costs nothing. A suggested alternative requires a fresh preview."}


def decide(world: WorldState,target_id:str,activities:list[Activity],mode:Mode,budget_cents:int,offer_digest:str):
    offer=preview(world,target_id,activities,mode,budget_cents)
    if type(offer_digest) is not str or offer_digest!=offer["offer_digest"]:
        raise ValueError("Stale or altered moment offer; preview again.")
    p=world.protagonist_id;n=target_id;year=world.current_year
    response=offer["response"];reason=offer["reason"];name=world.characters[n].name
    # Preserve the legacy wire vocabulary. The old aggregate code does
    # not identify which checks fired. Only the fresh forecast does.
    if response == "decline":
        reason = "low_trust"
    agenda=", then ".join(offer["labels"])
    def append(phase,actor,cause,desc,impacts=None):
        i=len(world.event_log)
        world.event_log.append(Event(year=year,category="social",title="Living moment: "+phase,
            description=desc,involved=[p,n],actor_id=actor,cause_id=cause,origin=ORIGIN,
            tags=_record_tags(phase,mode,activities,offer_digest,response,reason),impacts=impacts or {},ripple_horizon=0))
        return i
    request=append("request",p,None,f"You invited {name} to {agenda}.",
                   {"quoted_cents":float(offer["quoted_cents"]),"minutes":float(offer["minutes"])})
    answer=append("response",n,request,f"{name} "+("accepted the exact outing." if response=="accept" else
        "declined the outing. No time or money spent. Give them space this year." if response=="decline" else "suggested a different outing; a new proposal is needed."))
    if response!="accept":
        validate_committed_world(world)
        return world.event_log[answer]
    person=world.protagonist();npc=world.characters[n];rel=world.graph.get(n,p)
    specs=_agenda(activities);cost=offer["quoted_cents"]
    if cost:person.finances.post("liquid_savings",debit=cost)
    # Small measurable effects, with variable enjoyment from the NPC's own traits and stress.
    _,_,extraversion,agreeableness,_=npc.traits.to_ocean_unit()
    enjoyment=max(-1.,min(1.,(extraversion+agreeableness)/2 - npc.health.stress_load*0.6 + 0.15))
    old_v,old_s=person.health.vitality,person.health.stress_load
    old_t,old_a=rel.trust,rel.affection
    person.health.vitality=min(100.,old_v+sum(s[3] for s in specs))
    person.health.stress_load=max(0.,min(1.,old_s-sum(s[4] for s in specs)*(0.5+enjoyment*0.5)))
    summary=f"You and {name} completed the {agenda} outing. {name} "+("enjoyed the time together." if enjoyment>=0.25 else "found the time together mixed.")
    rel=world.graph.update_from_event(n,p,year,ORIGIN,1.5+enjoyment,1.+enjoyment,summary)
    idx=append("completed",p,answer,summary,{"spent_cents":float(cost),"minutes":float(offer["minutes"]),
          "vitality_delta":person.health.vitality-old_v,"stress_delta":person.health.stress_load-old_s,
          "trust_delta":rel.trust-old_t,"affection_delta":rel.affection-old_a,"enjoyment":enjoyment})
    for who in (person,npc):
        who.memories.append(Memory(year=year,text=summary,valence=enjoyment,salience=2.,
             tags=["living_moment","completed",f"event_index:{idx}"],involved=[p,n]))
    validate_committed_world(world)
    return world.event_log[idx]


def verify_transition(before,after,action,args):
    validate_committed_world(before);validate_committed_world(after)
    if action=="living_moment_decide":
        expected=before.model_copy(deep=True)
        decide(expected,args["target_id"],args["activities"],args["mode"],args["budget_cents"],args["offer_digest"])
        if expected.model_dump()!=after.model_dump():
            raise ValueError("Moment candidate differs from exact deterministic replay.")
    elif any(e.origin==ORIGIN for e in after.event_log[len(before.event_log):]):
        raise ValueError("Moment evidence requires explicitly confirmed outing.")
