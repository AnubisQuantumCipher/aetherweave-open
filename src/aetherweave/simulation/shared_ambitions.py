"""One bounded, consensual home-readiness arc. All writers require staging.

No balance/relationship mutations, no automatic time, no random retry. The
outer authority must bind owner, revision, confirmed offer, and transaction.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from aetherweave.models.state import WorldState, Event
from aetherweave.models.shared_ambition import (
    Consent, Terms, TermRecord, SharedAmbition, Measurement, TERMINAL, MAX_TERMS, Guardrail,
)

ORIGIN = "rule:shared_ambition"
MAX_EVENTS = 20_000


def _goal_id(world: WorldState, target: str) -> str:
    raw = json.dumps([world.seed, world.protagonist_id, target, world.current_year], separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def make_terms(world: WorldState, target: str, *, protagonist_target_cents: int,
               participant_target_cents: int, protagonist_reserve_cents: int,
               participant_reserve_cents: int, review_year: int, deadline_year: int, guardrail: Guardrail | None = None) -> Terms:
    current = world.shared_ambition
    preference = (current.current_terms.guardrail if current else "") if guardrail is None else guardrail
    return Terms(guardrail=preference,goal_id=current.current_terms.goal_id if current else _goal_id(world, target),
                 version=len(current.terms_history)+1 if current else 1,
                 protagonist_id=world.protagonist_id, participant_id=target,
                 start_year=current.current_terms.start_year if current else world.current_year,
                 review_year=review_year, deadline_year=deadline_year,
                 protagonist_target_cents=protagonist_target_cents, participant_target_cents=participant_target_cents,
                 protagonist_reserve_cents=protagonist_reserve_cents, participant_reserve_cents=participant_reserve_cents,
                 combined_target_cents=protagonist_target_cents+participant_target_cents)


def _adult(world: WorldState, pid: str) -> bool:
    p = world.characters.get(pid)
    return p is not None and p.id == pid and p.death_year is None and world.current_year - p.birth_year >= 18


def _ref(world: WorldState, i: int) -> Event:
    if type(i) is not int or not 0 <= i < min(len(world.event_log), MAX_EVENTS):
        raise ValueError("Missing causal record")
    e = world.event_log[i]
    if e.year > world.current_year:
        raise ValueError("Future causal record")
    return e


def _validate_ref(world: WorldState, i: int, *, kind: str, t: Terms, actor: str | None = None) -> None:
    e = _ref(world, i)
    if (e.origin != ORIGIN or e.tags != ["shared_ambition", kind, t.digest()] or
            e.involved != [t.protagonist_id, t.participant_id] or e.actor_id != actor):
        raise ValueError("Goal evidence does not match record")


def validate_world(world: WorldState) -> None:
    """Validate goal records and their causal references; old absent state unchanged."""
    goal = world.shared_ambition
    if goal is None:
        return
    # Revalidate even mutated list containers before storage.
    goal = SharedAmbition.model_validate(goal.model_dump())
    current = goal.current_terms
    prior_record = None
    for r in goal.terms_history:
        t = r.terms
        if any(p not in world.characters or world.characters[p].id != p for p in (t.protagonist_id, t.participant_id)):
            raise ValueError("Unknown goal identity")
        contact = _ref(world, r.contact_event_index)
        if (contact.origin == ORIGIN or not {t.protagonist_id, t.participant_id} <= set(contact.involved) or
                contact.year > _ref(world, r.proposal_event_index).year or r.contact_event_index >= r.proposal_event_index):
            raise ValueError("Goal contact evidence invalid")
        proposal = _ref(world, r.proposal_event_index)
        _validate_ref(world, r.proposal_event_index, kind="counter_proposed" if proposal.actor_id == t.participant_id else "proposed", t=t, actor=proposal.actor_id)
        if proposal.actor_id == t.protagonist_id:
            if proposal.cause_id!=r.contact_event_index:
                raise ValueError("Proposal lacks matching contact provenance")
        elif proposal.actor_id == t.participant_id:
            if prior_record is None or not any(c.decision=="counter" and c.actor_id==t.participant_id and c.event_index==proposal.cause_id for c in prior_record.consents):
                raise ValueError("Counter lacks preceding participant decision")
            if t.guardrail != prior_record.terms.guardrail:
                raise ValueError("Counter cannot silently change player guardrail")
        else:raise ValueError("Invalid proposer")
        if prior_record is not None and r.proposal_event_index <= max(c.event_index for c in prior_record.consents):
            raise ValueError("Term versions out of chronological order")
        prior_record=r
        for c in r.consents:
            _validate_ref(world, c.event_index, kind=c.decision, t=t, actor=c.actor_id)
            if c.event_index <= r.proposal_event_index or _ref(world,c.event_index).cause_id != r.proposal_event_index:
                raise ValueError("Consent provenance invalid")
    for m in goal.measurements:
        t = next(r.terms for r in goal.terms_history if r.terms.digest() == m.terms_digest)
        budget = _ref(world, m.budget_event_index)
        if (budget.origin != "rule:participant_budget" or budget.involved != [t.participant_id] or budget.year != m.year or
                budget.tags[:2]!=["participant_budget","participant_independent_budget_v1"] or
                budget.impacts.get("budget_cash_after_cents")!=m.participant_liquid_cents or
                budget.impacts.get("budget_debt_after_cents")!=m.participant_debt_cents or budget.impacts.get("budget_borrowing_cents")!=0):
            raise ValueError("Incorrect participant budget evidence")
        _validate_ref(world, m.event_index, kind="annual_measurement", t=t)
        if (_ref(world,m.event_index).year != m.year or _ref(world,m.event_index).cause_id != m.budget_event_index or m.event_index <= m.budget_event_index or
                _ref(world,m.event_index).impacts != _measurement_impacts(m)):
            raise ValueError("Annual settlement provenance invalid")
    if goal.closed_event_index is not None:
        event = _ref(world, goal.closed_event_index)
        _validate_ref(world, goal.closed_event_index, kind=goal.status, t=current, actor=event.actor_id)
        expected = current.protagonist_id if goal.status == "withdrawn" else current.participant_id if goal.status == "declined" else None
        if event.actor_id != expected:
            raise ValueError("Invalid goal closure actor")
        if goal.closed_event_index <= max(c.event_index for c in goal.terms_history[-1].consents):
            raise ValueError("Closure precedes latest consent")
        if goal.status=="achieved" and event.cause_id != goal.measurements[-1].event_index:
            raise ValueError("Achievement lacks settlement evidence")
        if goal.status=="expired" and event.cause_id not in ({goal.measurements[-1].event_index} if goal.measurements else {goal.terms_history[-1].proposal_event_index}):
            # An expired counter after earlier years may bind current terms.
            if event.cause_id!=goal.terms_history[-1].proposal_event_index:
                raise ValueError("Expiration lacks terminal evidence")
    elif world.protagonist_id != current.protagonist_id or not _adult(world,current.protagonist_id) or not _adult(world,current.participant_id):
        raise ValueError("Unclosed goal has invalid/dead/replaced participants")



def validate_committed_world(world: WorldState) -> None:
    """Validate a persisted/admitted snapshot after annual increment.

    Unlike validate_world, no unbound budget event or pre-increment annual
    measurement is permitted. A portable checksum is integrity, not proof
    of genuine historical player behavior; this checks structural chronology.
    """
    validate_world(world)
    goal = world.shared_ambition
    event_refs = {i for i,e in enumerate(world.event_log) if e.origin == ORIGIN}
    budget_refs = {i for i,e in enumerate(world.event_log) if e.origin == "rule:participant_budget"}
    if goal is None:
        if event_refs or budget_refs:
            raise ValueError("Orphan shared ambition or participant budget evidence")
        return
    if world.schema_version != 2:
        raise ValueError("Shared ambition requires corrected ruleset")
    if goal.status == "proposed":
        raise ValueError("Persisted proposal is not a committed state")
    terms = goal.current_terms
    first = goal.terms_history[0]
    first_terms = first.terms
    identity = json.dumps([world.seed, first_terms.protagonist_id, first_terms.participant_id, first_terms.start_year], separators=(",", ":"))
    if first_terms.goal_id != hashlib.sha256(identity.encode()).hexdigest() or _ref(world,first.proposal_event_index).year != first_terms.start_year:
        raise ValueError("Invalid original goal identity or chronology")
    declared = []
    accept_years = {}
    for r in goal.terms_history:
        t = r.terms
        proposal = _ref(world,r.proposal_event_index)
        declared.append(r.proposal_event_index)
        if not t.start_year <= proposal.year < t.review_year <= t.deadline_year:
            raise ValueError("Proposal date outside exact terms")
        for actor in (t.protagonist_id,t.participant_id):
            p = world.characters[actor]
            if proposal.year - p.birth_year < 18 or (p.death_year is not None and p.death_year <= proposal.year):
                # Same calendar year may contain a later terminal death. Use
                # actual recorded event order when age/death dates coincide.
                died_later = p.death_year == proposal.year and any(
                    i > r.proposal_event_index and e.year == proposal.year and "death" in e.tags and actor in e.involved
                    for i,e in enumerate(world.event_log))
                if proposal.year-p.birth_year < 18 or not died_later:
                    raise ValueError("Proposal participant was not a living adult")
        for c in r.consents:
            declared.append(c.event_index)
            ev = _ref(world,c.event_index)
            if not proposal.year <= ev.year < t.review_year:
                raise ValueError("Consent date outside exact terms")
            for actor in (t.protagonist_id,t.participant_id):
                death=world.characters[actor].death_year
                if death is not None and (death<ev.year or (death==ev.year and not any(i>c.event_index and e.year==death and "death" in e.tags and actor in e.involved for i,e in enumerate(world.event_log)))):
                    raise ValueError("Consent after participant death")
        if r.both_accepted():
            accept_years[t.digest()] = max(_ref(world,c.event_index).year for c in r.consents)
    declared_budgets = []
    for m in goal.measurements:
        r = next(r for r in goal.terms_history if r.terms.digest()==m.terms_digest)
        if not accept_years[m.terms_digest] <= m.year < r.terms.deadline_year or m.year >= world.current_year:
            raise ValueError("Measurement date outside completed mutually agreed years")
        if m.budget_event_index <= max(c.event_index for c in r.consents):
            raise ValueError("Budget precedes exact mutual acceptance")
        if any(next_r.terms.version > r.terms.version and next_r.proposal_event_index < m.event_index for next_r in goal.terms_history):
            raise ValueError("Measurement used superseded terms")
        declared.append(m.event_index)
        declared_budgets.append(m.budget_event_index)
    if goal.closed_event_index is not None:
        declared.append(goal.closed_event_index)
        if goal.measurements and goal.closed_event_index <= goal.measurements[-1].event_index:
            raise ValueError("Closure precedes a measurement")
    if len(declared) != len(set(declared)) or set(declared) != event_refs or len(declared_budgets)!=len(set(declared_budgets)) or set(declared_budgets)!=budget_refs:
        raise ValueError("Missing, reused, or orphan goal/budget evidence")
    years = [m.year for m in goal.measurements]
    first_accepted = min(accept_years.values()) if accept_years else None
    if years and (first_accepted is None or years != list(range(first_accepted,first_accepted+len(years)))):
        raise ValueError("Gap in completed shared goal years")
    if goal.status == "active":
        expected = years[-1]+1 if years else first_accepted
        latest_accepted = accept_years[terms.digest()]
        if expected != world.current_year or latest_accepted > world.current_year or world.current_year >= terms.deadline_year:
            raise ValueError("Active goal calendar does not match committed settlements")
    elif goal.status == "countered":
        expected=years[-1]+1 if years else first_accepted
        if (world.current_year != _ref(world,goal.terms_history[-1].proposal_event_index).year or
                (expected is not None and world.current_year!=expected)):
            raise ValueError("Unconfirmed counter survived or skipped annual progression")


def verify_goal_transition(before: WorldState, after: WorldState, action: str) -> None:
    """Check goal lifecycle delta across one authorized final world commit."""
    validate_committed_world(before)
    validate_committed_world(after)
    old, new = before.shared_ambition, after.shared_ambition
    if old is None:
        if new is None:
            return
        if action != "shared_ambition_propose" or len(new.terms_history) not in (1,2) or new.measurements or new.status not in {"active","countered","declined"}:
            raise ValueError("Only explicit proposal can create goal")
        return
    if new is None:
        raise ValueError("Goal history removed")
    if old.status in TERMINAL:
        if old != new:
            raise ValueError("Terminal goal is immutable")
        return
    if action == "shared_ambition_propose":
        if (new.measurements != old.measurements or new.terms_history[:len(old.terms_history)] != old.terms_history or
                len(new.terms_history)-len(old.terms_history) not in (1,2) or new.status not in {"active","countered","declined"}):
            raise ValueError("Proposal changed prior goal evidence")
    elif action == "shared_ambition_decide":
        if new.measurements != old.measurements:
            raise ValueError("Same-year decision changed annual measurements")
        if new.status == "withdrawn":
            if new.terms_history != old.terms_history:
                raise ValueError("Withdrawal changed prior terms")
        elif old.status == "countered" and new.status == "active":
            a,b=old.terms_history[-1],new.terms_history[-1]
            if (len(old.terms_history)!=len(new.terms_history) or old.terms_history[:-1]!=new.terms_history[:-1] or
                    a.model_dump(exclude={"consents"})!=b.model_dump(exclude={"consents"}) or
                    b.consents[:-1]!=a.consents or len(b.consents)!=len(a.consents)+1 or
                    b.consents[-1].actor_id!=b.terms.protagonist_id or b.consents[-1].decision!="accept"):
                raise ValueError("Counter confirmation changed prior terms or consent")
        else:
            raise ValueError("Invalid explicit goal decision transition")
    elif action in {"play_one_year","play_planned_year"}:
        count = len(new.measurements)-len(old.measurements)
        if new.terms_history!=old.terms_history or new.measurements[:len(old.measurements)]!=old.measurements or count not in (0,1):
            raise ValueError("Annual turn changed prior goal evidence")
        if old.status=="active":
            if (new.status in {"active","achieved","expired"} and count!=1) or (new.status=="impossible" and count!=0) or new.status not in {"active","achieved","expired","impossible"}:
                raise ValueError("Invalid annual active goal transition")
        elif old.status=="countered" and (new.status not in {"expired","impossible"} or count!=0):
            raise ValueError("Unconfirmed counter cannot budget or survive annual turn")
        if count and new.measurements[-1].year!=before.current_year:
            raise ValueError("New measurement does not bind completed year")
    elif old != new:
        raise ValueError("Unrelated writer changed shared goal")


def _contact(world: WorldState, t: Terms) -> int:
    if len(world.event_log) > MAX_EVENTS:
        raise ValueError("Goal evidence capacity exhausted")
    for i in range(len(world.event_log)-1, -1, -1):
        e = world.event_log[i]
        if (e.origin != ORIGIN and e.year <= world.current_year and {t.protagonist_id,t.participant_id} <= set(e.involved)):
            return i
    raise ValueError("No recorded shared contact evidence")


def _payload(t: Terms) -> dict[str, Any]:
    p = t.model_dump(); p.pop("version");return p


def participant_blocker(world: WorldState, target: str) -> str | None:
    """Read-only prerequisite, not a complete proposal or promise of acceptance."""
    if world.schema_version != 2 or getattr(world, "_historical_money_replay", False):
        return "New ambitions unavailable in frozen historical replay"
    if target == world.protagonist_id:
        return "A shared ambition requires two distinct people."
    if not _adult(world, world.protagonist_id):
        return "Your character must be a living adult."
    person = world.characters.get(target)
    if person is None or person.id != target:
        return "This participant does not resolve to a recorded person."
    if person.death_year is not None:
        return "This participant is deceased."
    age = world.current_year - person.birth_year
    if age < 18:
        return f"This participant is {age} years old in the recorded year; shared financial goals require a living adult age 18 or older."
    return None


def _check_proposal(world: WorldState, t: Terms) -> int:
    if world.schema_version != 2 or getattr(world,"_historical_money_replay",False):
        raise ValueError("New ambitions unavailable in frozen historical replay")
    validate_world(world)
    t = Terms.model_validate(t.model_dump())
    if t.protagonist_id != world.protagonist_id or participant_blocker(world, t.participant_id) is not None:
        raise ValueError("Two distinct known living adult participants required")
    if t.review_year <= world.current_year or t.deadline_year <= world.current_year:
        raise ValueError("Timeline must remain prospective")
    g = world.shared_ambition
    if g is None:
        if (t.start_year,t.version,t.goal_id) != (world.current_year,1,_goal_id(world,t.participant_id)):
            raise ValueError("Invalid initial terms identity")
    else:
        last = g.current_terms
        if g.status in TERMINAL or (t.goal_id,t.start_year,t.version,t.participant_id) != (last.goal_id,last.start_year,last.version+1,last.participant_id):
            raise ValueError("Goal closed or terms identity stale")
        if len(g.terms_history) >= MAX_TERMS:
            raise ValueError("Terms version capacity exhausted")
        if any(_payload(t)==_payload(r.terms) for r in g.terms_history):
            raise ValueError("Repeated terms cannot create a new negotiation")
    if len(world.event_log)+6 >= MAX_EVENTS:
        raise ValueError("Goal evidence capacity exhausted")
    return _contact(world,t)


def preview(world: WorldState, terms: Terms) -> dict[str, Any]:
    """Pure deterministic decision. Does NOT reveal protagonist private finances to NPC."""
    contact = _check_proposal(world, terms)
    npc = world.characters[terms.participant_id]
    rel = world.graph.get(npc.id, terms.protagonist_id)
    from aetherweave.simulation.participant_budget import quote
    q = quote(world,npc.id,reserve_cents=terms.participant_reserve_cents)
    reason, result, counter = "compatible", "accept", None
    if not q.known:
        reason, result = "unknown_budget", "refuse"
    elif rel is None or rel.trust < 30 or rel.conflict >= 60:
        reason, result = "insufficient_trust", "decline"
    elif npc.values_alignment.get("stability",0.5) < 0.25:
        reason, result = "incompatible_goal", "decline"
    elif q.projected_unmet_cents:
        reason, result = "unmet_necessities", "decline"
    elif q.owned_liquid_cents < terms.participant_reserve_cents:
        reason, result = "insufficient_reserve", "decline"
    else:
        assert q.projected_savings_cents is not None and q.debt_cents is not None and q.owned_liquid_cents is not None
        years = terms.deadline_year-world.current_year
        # Projection is a feasibility screen only, not promised savings.
        capacity = max(0, q.owned_liquid_cents-terms.participant_reserve_cents + (q.projected_savings_cents-q.projected_draw_cents)*years - q.debt_cents)
        if capacity < terms.participant_target_cents:
            if capacity < 1 or terms.version >= MAX_TERMS:
                reason, result = "unreasonable_target", "decline"
            else:
                reason, result = "unreasonable_target", "counter"
                counter = Terms.model_validate({**terms.model_dump(),"version":terms.version+1,
                    "participant_target_cents":capacity,"combined_target_cents":terms.protagonist_target_cents+capacity})
                if world.shared_ambition and any(_payload(counter)==_payload(r.terms) for r in world.shared_ambition.terms_history):
                    reason,result,counter="repeated_counter","refuse",None
    offered = {"terms":terms.model_dump(),"terms_digest":terms.digest(),"contact_event_index":contact,
               "response":result,"reason":reason,"counter":counter.model_dump() if counter else None}
    offered["offer_digest"] = hashlib.sha256(json.dumps(offered,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return offered


def _measurement_impacts(m: Measurement) -> dict[str,float]:
    # This is player-facing canonical ledger, not NPC knowledge. NPC dialogue
    # must not treat these owner-private balances as witnessed disclosures.
    return {k:float(getattr(m,k)) for k in ("protagonist_liquid_cents","participant_liquid_cents","protagonist_debt_cents","participant_debt_cents","protagonist_ready_cents","participant_ready_cents")}


def _append(events: list[Event], world: WorldState,t: Terms,kind: str,actor: str | None,description: str,cause_id: int | None) -> int:
    i=len(world.event_log)+len(events)
    if i>=MAX_EVENTS:
        raise ValueError("Goal evidence capacity exhausted")
    events.append(Event(year=world.current_year,category="decision",title="Shared home readiness: "+kind,
                        description=description,involved=[t.protagonist_id,t.participant_id],origin=ORIGIN,
                        tags=["shared_ambition",kind,t.digest()],actor_id=actor,cause_id=cause_id))
    return i


def _install(world: WorldState, goal: SharedAmbition, events: list[Event]) -> SharedAmbition:
    # Detached candidate validation before replacing either authoritative component.
    trial=world.model_copy(deep=False)
    trial.event_log=[*world.event_log,*events]
    trial.shared_ambition=goal
    validate_world(trial)
    world.event_log=trial.event_log
    world.shared_ambition=goal
    return goal


def propose(world: WorldState, terms: Terms, expected_digest: str) -> SharedAmbition:
    offered=preview(world,terms)
    if expected_digest!=offered["offer_digest"] or offered["response"]=="refuse":
        raise ValueError("Stale or unavailable negotiation offer")
    contact=offered["contact_event_index"];response=offered["response"];reason=offered["reason"]
    events=[];history=list(world.shared_ambition.terms_history) if world.shared_ambition else []
    measurements=list(world.shared_ambition.measurements) if world.shared_ambition else []
    proposal=_append(events,world,terms,"proposed",terms.protagonist_id,"Proposed exact individual readiness terms.",contact)
    player=_append(events,world,terms,"accept",terms.protagonist_id,"Player accepted proposed terms.",proposal)
    decision="accept" if response=="accept" else response
    name=world.characters[terms.participant_id].name
    reason_text={"compatible":"the terms fit the recorded circumstances", "insufficient_trust":"trust or conflict is a concern", "incompatible_goal":"the ambition does not fit their recorded priorities", "unmet_necessities":"essential expenses remain unmet", "insufficient_reserve":"the requested reserve is not currently available", "unreasonable_target":"the target exceeds their modeled ability"}.get(reason,reason.replace("_"," "))
    npc=_append(events,world,terms,decision,terms.participant_id,f"{name} {'accepted' if decision=='accept' else 'countered' if decision=='counter' else 'declined'} the terms: {reason_text}.",proposal)
    history.append(TermRecord(terms=terms,proposal_event_index=proposal,contact_event_index=contact,consents=[Consent(actor_id=terms.protagonist_id,digest=terms.digest(),decision="accept",reason="player_offer",event_index=player),Consent(actor_id=terms.participant_id,digest=terms.digest(),decision=decision,reason=reason,event_index=npc)]))
    closed=None
    if response=="counter":
        counter=Terms.model_validate(offered["counter"])
        cp=_append(events,world,counter,"counter_proposed",counter.participant_id,"Participant proposed revised exact terms.",npc)
        ca=_append(events,world,counter,"accept",counter.participant_id,f"{name} offered revised terms; your confirmation is still needed.",cp)
        history.append(TermRecord(terms=counter,proposal_event_index=cp,contact_event_index=contact,consents=[Consent(actor_id=counter.participant_id,digest=counter.digest(),decision="accept",reason=reason,event_index=ca)]))
        status="countered"
    elif response=="decline":
        status="declined"; closed=_append(events,world,terms,status,terms.participant_id,f"{name} declined the readiness proposal. No relationship penalty was applied.",npc)
    else: status="active"
    return _install(world,SharedAmbition(status=status,terms_history=history,measurements=measurements,closed_event_index=closed),events)


def _current(world: WorldState,digest: str) -> SharedAmbition:
    validate_world(world);g=world.shared_ambition
    if g is None or g.status in TERMINAL or g.current_terms.digest()!=digest or g.current_terms.protagonist_id!=world.protagonist_id:
        raise ValueError("Stale or closed goal")
    return g


def confirm_counter(world: WorldState, expected_digest: str) -> SharedAmbition:
    goal=_current(world,expected_digest)
    if goal.status!="countered" or world.current_year>=goal.current_terms.review_year:
        raise ValueError("No current counter awaiting confirmation")
    t=goal.current_terms;rec=goal.terms_history[-1];events=[]
    from aetherweave.simulation.participant_budget import quote
    q=quote(world,t.participant_id,reserve_cents=t.participant_reserve_cents)
    npc=world.characters[t.participant_id];rel=world.graph.get(npc.id,t.protagonist_id)
    if (not q.known or q.projected_unmet_cents or rel is None or rel.trust<30 or rel.conflict>=60 or npc.values_alignment.get("stability",0.5)<0.25 or q.owned_liquid_cents<t.participant_reserve_cents):
        raise ValueError("Participant circumstances no longer support counter")
    capacity=max(0,q.owned_liquid_cents-t.participant_reserve_cents+(q.projected_savings_cents-q.projected_draw_cents)*(t.deadline_year-world.current_year)-q.debt_cents)
    if capacity<t.participant_target_cents:raise ValueError("Counter terms no longer feasible")
    a=_append(events,world,t,"accept",t.protagonist_id,"Player accepted exact counter terms.",rec.proposal_event_index)
    amended=TermRecord(terms=t,proposal_event_index=rec.proposal_event_index,contact_event_index=rec.contact_event_index,consents=[*rec.consents,Consent(actor_id=t.protagonist_id,digest=t.digest(),decision="accept",reason="player_counter_confirmation",event_index=a)])
    return _install(world,SharedAmbition(status="active",terms_history=[*goal.terms_history[:-1],amended],measurements=goal.measurements),events)


def withdraw(world: WorldState, expected_digest: str) -> SharedAmbition:
    goal=_current(world,expected_digest);t=goal.current_terms;events=[]
    closed=_append(events,world,t,"withdrawn",t.protagonist_id,"Player withdrew. No blame or financial change inferred.",goal.terms_history[-1].proposal_event_index)
    return _install(world,SharedAmbition(status="withdrawn",terms_history=goal.terms_history,measurements=goal.measurements,closed_event_index=closed),events)


def close_invalid(world: WorldState, *, cause_id: int | None=None) -> SharedAmbition | None:
    goal=world.shared_ambition
    if goal is None or goal.status in TERMINAL:return goal
    t=goal.current_terms
    if world.protagonist_id==t.protagonist_id and _adult(world,t.protagonist_id) and _adult(world,t.participant_id):return goal
    if cause_id is not None:
        ev=_ref(world,cause_id)
        if not set(ev.involved)&{t.protagonist_id,t.participant_id}:raise ValueError("Unrelated closure evidence")
    events=[];closed=_append(events,world,t,"impossible",None,"Participant death or protagonist succession closed agreement; consent does not transfer.",cause_id)
    return _install(world,SharedAmbition(status="impossible",terms_history=goal.terms_history,measurements=goal.measurements,closed_event_index=closed),events)


def close_unavailable(world: WorldState, *, completed_year: int, reason: str) -> SharedAmbition | None:
    """Close rather than invent a budget when required facts are unavailable."""
    goal=close_invalid(world)
    if goal is None or goal.status in TERMINAL:return goal
    if (goal.status!="active" or type(completed_year) is not int or completed_year!=world.current_year
            or type(reason) is not str or not reason or len(reason)>64 or not reason.replace("_","").isalnum()):
        raise ValueError("Invalid unavailable-budget closure")
    t=goal.current_terms;events=[]
    closed=_append(events,world,t,"impossible",None,"Independent budget unavailable: "+reason+". No income or readiness was invented.",goal.terms_history[-1].proposal_event_index)
    return _install(world,SharedAmbition(status="impossible",terms_history=goal.terms_history,measurements=goal.measurements,closed_event_index=closed),events)


def settle_year(world: WorldState, *, completed_year: int, budget_event_index: int | None = None) -> SharedAmbition | None:
    """Record actual balances once, before increment. Budget event already in log."""
    goal=close_invalid(world)
    if goal is None or goal.status in TERMINAL:return goal
    validate_world(world)
    if goal.status!="active":
        if type(completed_year) is not int or completed_year!=world.current_year:raise ValueError("Invalid completed goal year")
        if goal.status in {"countered","proposed"}:
            t=goal.current_terms;events=[]
            closed=_append(events,world,t,"expired",None,"Counter expired without mutual confirmation.",goal.terms_history[-1].proposal_event_index)
            return _install(world,SharedAmbition(status="expired",terms_history=goal.terms_history,measurements=goal.measurements,closed_event_index=closed),events)
        return goal
    t=goal.current_terms
    if type(completed_year) is not int or completed_year!=world.current_year or (goal.last_budget_year is not None and completed_year<=goal.last_budget_year) or completed_year>=t.deadline_year:
        raise ValueError("Stale or invalid completed goal year")
    ev=_ref(world,budget_event_index)
    if ev.origin!="rule:participant_budget" or ev.involved!=[t.participant_id] or ev.year!=completed_year:
        raise ValueError("Missing exact annual participant budget evidence")
    p=world.characters[t.protagonist_id].finances;n=world.characters[t.participant_id].finances
    if p.money_cents is None or n.money_cents is None:raise ValueError("Goal requires canonical staged money")
    pl,nl=p.cents("liquid_savings"),n.cents("liquid_savings");pd,nd=p.cents("debt_principal"),n.cents("debt_principal")
    if ev.impacts.get("budget_cash_after_cents")!=nl or ev.impacts.get("budget_debt_after_cents")!=nd or ev.impacts.get("budget_borrowing_cents")!=0:
        raise ValueError("Participant budget receipt disagrees with actual money")
    pr=min(t.protagonist_target_cents,max(0,pl-t.protagonist_reserve_cents));nr=min(t.participant_target_cents,max(0,nl-t.participant_reserve_cents))
    achieved=pr+nr==t.combined_target_cents and pd==nd==0
    events=[];idx=_append(events,world,t,"annual_measurement",None,"Actual owned balances measured; no transfer or pooling.",budget_event_index)
    m=Measurement(year=completed_year,terms_digest=t.digest(),protagonist_liquid_cents=pl,participant_liquid_cents=nl,protagonist_debt_cents=pd,participant_debt_cents=nd,protagonist_ready_cents=pr,participant_ready_cents=nr,budget_event_index=budget_event_index,event_index=idx,achieved=achieved)
    events[-1].impacts=_measurement_impacts(m)
    status="achieved" if achieved else "expired" if completed_year+1>=t.deadline_year else "active"
    closed=_append(events,world,t,status,None,"Readiness reached." if achieved else "Deadline elapsed without readiness.",idx) if status!="active" else None
    return _install(world,SharedAmbition(status=status,terms_history=goal.terms_history,measurements=[*goal.measurements,m],closed_event_index=closed),events)


def verify_goal_persistence(before: WorldState,after: WorldState)->None:
    """Retain exact existing goal evidence across local snapshot commits."""
    validate_committed_world(before);validate_committed_world(after)
    old,new=before.shared_ambition,after.shared_ambition
    if old is None and new is None:return
    if after.event_log[:len(before.event_log)]!=before.event_log:raise ValueError("Persisted goal event prefix changed")
    if old is not None:
        if new is None or new.measurements[:len(old.measurements)]!=old.measurements or len(new.terms_history)<len(old.terms_history):
            raise ValueError("Persisted goal history removed or rewritten")
        if old.status in TERMINAL and old!=new:raise ValueError("Persisted terminal goal immutable")
        prefix=new.terms_history[:len(old.terms_history)]
        if prefix!=old.terms_history:
            a,b=old.terms_history[-1],prefix[-1]
            if (old.status!="countered" or prefix[:-1]!=old.terms_history[:-1]
                or a.model_dump(exclude={"consents"})!=b.model_dump(exclude={"consents"})
                or b.consents[:-1]!=a.consents or len(b.consents)!=len(a.consents)+1
                or b.consents[-1].actor_id!=b.terms.protagonist_id or b.consents[-1].decision!="accept"):
                raise ValueError("Persisted terms or consent changed")
    if old!=new and before.current_year==after.current_year:
        action="shared_ambition_propose" if old is None or len(new.terms_history)>len(old.terms_history) else "shared_ambition_decide"
        verify_goal_transition(before,after,action)
        if before.model_dump(exclude={"shared_ambition","event_log"})!=after.model_dump(exclude={"shared_ambition","event_log"}):
            raise ValueError("Same-year goal write changed unrelated state")

def life_thread(world: WorldState, revision: int, *, blocked: bool = False) -> dict[str, Any] | None:
    """Rejoin one recorded shared-home thread without saving a second history.

    A thread ID is the current-life goal ID; terms changes preserve identity.
    Only admitted receipts are used. No NPC dialogue, forecast, or commitments
    are created by a read. A successor does not inherit another life's thread.
    """
    if type(revision) is not int or not 1 <= revision <= 1000 or type(blocked) is not bool:
        raise ValueError("Invalid thread revision or stage")
    goal = world.shared_ambition
    if goal is None or goal.current_terms.protagonist_id != world.protagonist_id:
        return None
    validate_committed_world(world)
    terms = goal.current_terms
    record = goal.terms_history[-1]
    name = world.characters[terms.participant_id].name[:160]
    measurement = next((m for m in reversed(goal.measurements)
                        if m.terms_digest == terms.digest()), None)
    guardrail = terms.guardrail if record.both_accepted() else ""
    latest_consent = max(c.event_index for c in record.consents)
    latest = record.proposal_event_index
    if record.consents:
        latest = max(latest, *(c.event_index for c in record.consents))
    callback_kind = "terms"
    if measurement is not None and measurement.event_index > latest:
        latest = measurement.event_index
        callback_kind = "measurement"
    if goal.closed_event_index is not None:
        latest = goal.closed_event_index
        callback_kind = "closure"
    event = _ref(world, latest)
    if goal.status == "countered":
        summary = f"{name} made an independent counteroffer. No mutual agreement on those terms yet."
        question = "Would you like to review the exact counteroffer?"
    elif goal.status in TERMINAL:
        summary = f"The shared home-readiness thread with {name} is recorded as {goal.status}."
        question = "Would you like to revisit what was recorded?"
    elif measurement is None:
        summary = f"Your shared home-readiness agreement with {name} is active. No annual measurement of these terms is recorded yet."
        question = "Would you like to compare savings and wellbeing before the next year?"
    else:
        ready = measurement.protagonist_ready_cents + measurement.participant_ready_cents
        summary = f"In {measurement.year}, your recorded combined readiness with {name} was {ready} of {terms.combined_target_cents} fictional cents."
        question = "Would you like to compare saving and recovering before the next year?"
    # Only the latest same-actor measured annual decision after the current
    # proposal is related context. It is an observation, not proof of causation
    # or an invented recorded preference.
    from aetherweave.simulation import life_paths
    recent = life_paths.history(world)["recent"]
    observed = next((r for r in recent if r["event_index"] > latest_consent
                     and r["year"] >= _ref(world, record.proposal_event_index).year
                     and (goal.closed_event_index is None or r["year"] <= event.year)), None)
    if observed:
        observed = {"event_index": observed["event_index"], "year": observed["year"],
                    "plan_id": observed["plan_id"],
                    "observed": {k: observed["observed"][k] for k in ("cash", "stress", "career_capital")},
                    "basis": "Whole-year observation, not a promise or attribution."}
    can_choose = not blocked and revision < 1000 and goal.status == "active"
    labels = {"protect_stress": "protect your wellbeing (avoid higher stress)",
              "protect_savings": "protect your savings (avoid lower cash)"}
    flags = None
    if terms.guardrail:
        label = labels[terms.guardrail]
        flags = {"proposed": terms.guardrail, "confirmed": guardrail or None,
                 "basis": "Player-owned preference; not a guarantee or an NPC obligation.",
                 "evidence_event_indices": [c.event_index for c in record.consents],
                 "observation": None}
        if guardrail:
            metric = "stress" if guardrail == "protect_stress" else "cash"
            current = life_paths.snapshot(world)[metric]
            if observed:
                delta = observed["observed"][metric]
                flags["observation"] = {"metric": metric, "current": current,
                    "event_index": observed["event_index"], "year": observed["year"],
                    "delta": delta, "met_in_measured_year": delta <= 0 if metric == "stress" else delta >= 0}
                summary += (" Your recorded guardrail was met in the last measured year."
                            if flags["observation"]["met_in_measured_year"] else
                            " Your recorded guardrail was not met in the last measured year.")
            else:
                flags["observation"] = {"metric": metric, "current": current, "event_index": None,
                    "year": None, "delta": None, "met_in_measured_year": None}
                summary += " You chose to " + label + "; no measured year under these terms yet."
            if can_choose:
                question = ("Would you like to compare home savings against stress?" if metric == "stress"
                            else "Would you like to compare career progress against protecting savings?")
        else:
            summary += " The proposed player guardrail is to " + label + "; it is not yet mutually confirmed."
    if blocked or revision >= 1000:
        question = "Review the committed record; no new choice is available."
    reads = []
    if can_choose:
        if guardrail == "protect_stress":
            reads = [{"tool": "voice_plan", "arguments": {"objective": "home_savings", "constraint": guardrail}}]
        elif guardrail == "protect_savings":
            reads = [{"tool": "voice_plan", "arguments": {"objective": "career", "constraint": guardrail}}]
        else:
            reads = [{"tool": "voice_plan", "arguments": {"objective": "home_savings", "constraint": "protect_stress"}},
                     {"tool": "voice_plan", "arguments": {"objective": "career", "constraint": "protect_savings"}}]

    return {"thread_id": terms.goal_id, "revision": revision, "year": world.current_year,
            "actor_id": terms.protagonist_id, "participant_id": terms.participant_id,
            "participant_name": name, "status": goal.status, "terms_digest": terms.digest(),
            "terms_version": terms.version, "origin_event_index": goal.terms_history[0].proposal_event_index,
            "callback": {"kind": callback_kind, "event_index": latest, "year": event.year},
            "last_measurement": measurement.model_dump() if measurement is not None else None,
            "annual_observation": observed, "spoken_summary": summary,
            "next_question": question,
            "guardrail": flags, "next_reads": reads,
            "comparison_basis": "Recorded confirmed preference." if guardrail else "Hypothetical suggestions only; no guardrail is confirmed.",
            "notice": "Fictional recorded readiness only; no purchase, new commitment, or guarantee."}
