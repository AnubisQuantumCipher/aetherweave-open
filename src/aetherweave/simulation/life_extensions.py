"""Bounded, event-sourced life intentions and family actions.

All choices use the existing ordered plan preview/confirmation and exact replay.
No physiology is inferred from a name or gender identity. Pregnancy is an
abstract fictional pathway with an explicitly selected gestational role.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json
import random

from aetherweave.models.family import FamilyTree
from aetherweave.models.state import Event
from aetherweave.models.money import MAX_CENTS

CLOSURE_TEXT = "A participant died; the fictional pregnancy plan closed without a recorded birth. The remaining outcome is not modeled."

ORIGIN = "rule:family_plan"
PREGNANCY = frozenset({"pregnancy_self", "pregnancy_partner"})
INVITATIONS = PREGNANCY | {"family_talk", "household_work"}
CARE = frozenset({"parent_time", "child_learning"})
INTENTIONS = frozenset({"set_intention", "clear_intention"})
DOMAINS = ("career", "health", "savings", "family", "relationship")
RULES = {
    "family_talk": ("Discuss whether to start a family", "family", 0, 30, {"accepted", "family_interest"}),
    "pregnancy_self": ("Explore pregnancy with yourself as gestational parent", "family", 0, 60, {"accepted", "pregnancy"}),
    "pregnancy_partner": ("Explore pregnancy with your partner as gestational parent", "family", 0, 60, {"accepted", "pregnancy"}),
    "household_work": ("Offer to share household responsibilities", "family", 0, 30, {"accepted", "recipient_stress_delta", "stress_delta"}),
    "parent_time": ("Spend supportive time with your child", "family", 0, 30, {"accepted", "child_stability_delta", "trust_delta", "stress_delta"}),
    "child_learning": ("Help your child learn", "family", 0, 30, {"accepted", "child_capital_delta", "trust_delta", "stress_delta"}),
    "set_intention": ("Confirm a personal life intention", "decision", 0, 15, {"baseline"}),
    "clear_intention": ("Release a personal life intention", "decision", 0, 15, {"baseline"}),
}
BOUNDS = {
    "family_interest": (-1., 1.),
    "pregnancy": (0., 1.),
    "child_stability_delta": (0., 1.),
    "child_capital_delta": (0., .4),
    "baseline": (0., float(MAX_CENTS)),
}
MAX_BIRTHS = 8
MAX_EVIDENCE = 20_000

def _tree(world):
    return FamilyTree.from_graph(world.graph, character_ids=world.characters)

def _steps(world):
    for i, event in enumerate(world.event_log[:MAX_EVIDENCE]):
        if event.origin == "rule:everyday_agency" and event.tags[:3] == ["everyday_agency", "step", "v1"]:
            step = json.loads(event.tags[4])
            if step["kind"] in RULES:
                yield i, event, step

def metric(world, actor, domain):
    p = world.characters[actor]
    if domain == "career":
        return float(p.career.human_capital)
    if domain == "health":
        return float(p.health.stress_load * 100)
    if domain == "savings":
        return float(p.finances.cents("liquid_savings"))
    if domain == "family":
        tree = _tree(world)
        ids = tree.parents.get(actor, set()) | tree.children.get(actor, set())
    else:
        from .personal_contracts import partner_id
        target = partner_id(world, actor)
        ids = {target} if target is not None else set()
    values = [world.graph.get(cid, actor).trust for cid in sorted(ids)
              if cid in world.characters and world.characters[cid].death_year is None
              and world.graph.get(cid, actor) is not None]
    return float(sum(values) / len(values)) if values else 0.

def intentions(world, actor):
    current = {}
    for i, ev, step in _steps(world):
        if ev.actor_id != actor or step["kind"] not in INTENTIONS:
            continue
        domain = step["subject"]
        if step["kind"] == "clear_intention":
            current.pop(domain, None)
        else:
            base = ev.impacts["baseline"]
            now = metric(world, actor, domain)
            current[domain] = {
                "domain": domain, "event_index": i, "year": ev.year,
                "baseline": base, "current": now, "delta": now-base,
                "direction": "decrease" if domain == "health" else "increase",
                "unit": {"career":"career_capital", "health":"stress_points", "savings":"cents",
                         "family":"mean_living_family_trust_toward_player", "relationship":"current_partner_trust_toward_player"}[domain],
                "note": "Observed comparison, not a promised result or proof of causation.",
            }
    return list(current.values())

def pregnancy_records(world):
    records = {}
    for i, ev, s in _steps(world):
        if s["kind"] in PREGNANCY and ev.impacts["pregnancy"] == 1.:
            records[i] = {"event_index": i, "year": ev.year, "actor_id": ev.actor_id,
                          "partner_id": s["subject"], "gestational_parent_id": (
                              ev.actor_id if s["kind"] == "pregnancy_self" else s["subject"]),
                          "status": "pregnant", "resolution_event": None, "child_id": None}
    for i, ev in enumerate(world.event_log[:MAX_EVIDENCE]):
        if ev.origin == ORIGIN and ev.cause_id in records:
            r = records[ev.cause_id]
            r["status"] = ev.tags[1]
            r["resolution_event"] = i
            r["child_id"] = ev.involved[-1] if ev.tags[1] == "birth" else None
    return list(records.values())

def pending_for(world, actor):
    return any(r["status"]=="pregnant" and actor in (r["actor_id"],r["partner_id"]) for r in pregnancy_records(world))

def status(world, actor):
    records = [r for r in pregnancy_records(world) if actor in (r["actor_id"], r["partner_id"])]
    return {"supported": True, "pathways": sorted(PREGNANCY),
            "scope": "Fictional abstract pregnancy, explicit gestational role, independent response; no biological inference. Birth only at a later confirmed annual turn. Not medical guidance.",
            "records": records[-8:], "intentions": intentions(world, actor)}

def _prior(world, actor, target, kinds):
    return [(i, e, s) for i,e,s in _steps(world)
            if e.actor_id == actor and s["subject"] == target and s["kind"] in kinds]

def _pregnancy_draw(world, actor, target, kind, year):
    raw = json.dumps([world.seed, actor, target, kind, year, "pregnancy-v1"], separators=(",",":"))
    return int(hashlib.sha256(raw.encode()).hexdigest()[:13],16) / 16**13

def apply(world, ledger, step, effects, delta):
    from .personal_contracts import partner_id, spouse_id
    from .relationship_journey import _kin
    from .shared_journeys import _free
    p = world.protagonist()
    k, name, minutes = step["kind"], step["subject"], step["minutes"]
    if k in INTENTIONS:
        if name not in DOMAINS:
            raise ValueError("Choose a documented intention domain.")
        selected = [i for i in intentions(world,p.id) if i["domain"] == name]
        if k == "clear_intention" and not selected:
            raise ValueError("No current intention in this domain.")
        effects["baseline"] = metric(world,p.id,name)
        return
    npc = world.characters.get(name)
    rel = world.graph.get(name,p.id)
    reciprocal = world.graph.get(p.id,name)
    if not npc or npc.id != name or npc.death_year is not None or name == p.id or rel is None or reciprocal is None:
        raise ValueError("Choose a distinct living reciprocal contact.")
    age = world.current_year-npc.birth_year
    if k in CARE:
        if name not in _tree(world).children_of(p.id) or not 0 <= age < 18:
            raise ValueError("Parenting actions require your recorded living minor child.")
        if k == "child_learning" and age < 5:
            raise ValueError("This learning activity requires age five or older.")
        if ledger.sessions[k,name] >= 6:
            raise ValueError("Six sessions of this type per child each year.")
        yes = rel.conflict < 55 and npc.health.vitality >= 20 and _free(world,npc)
        effects["accepted"] = float(yes)
        effects["trust_delta"] = delta(rel,"trust",.7 if yes else 0.,0.,100.)
        effects["stress_delta"] = delta(p.health,"stress_load",.002 if yes else 0.,0.,1.)
        if k == "parent_time":
            effects["child_stability_delta"] = delta(npc.health,"mental_stability",.35 if yes else 0.,0.,100.)
        else:
            effects["child_capital_delta"] = delta(npc.career,"human_capital",.04*min(minutes/60,4) if yes else 0.,0.,120.)
        return
    if (age < 18 or partner_id(world,p.id) != name or _kin(world,p.id,name)
            or not _free(world,npc)):
        raise ValueError("Requires your current available adult non-relative partner.")
    if k == "household_work":
        if spouse_id(world,p.id) != name or ledger.housemate != name:
            raise ValueError("Requires a recorded shared household.")
        if ledger.sessions[k,name] >= 6:
            raise ValueError("Six household offers per partner per year.")
        yes = rel.trust >= 35 and rel.conflict < 45
        effects["recipient_stress_delta"] = delta(npc.health,"stress_load",-.004*min(minutes/60,4) if yes else 0.,0.,1.)
        effects["stress_delta"] = delta(p.health,"stress_load",.002 if yes else 0.,0.,1.)
    else:
        prior = _prior(world,p.id,name, PREGNANCY if k in PREGNANCY else {k})
        if any(e.year == world.current_year for _, e, _ in prior) or ledger.sessions[k,name]:
            raise ValueError("One family decision of this type per partner per year; respect the answer.")
        ready = rel.trust >= 65 and rel.affection >= 45 and rel.conflict < 25 and npc.health.stress_load <= .65
        interest = npc.values_alignment.get("family", .5)
        if k == "family_talk":
            yes = rel.trust >= 35 and rel.conflict < 35 and npc.health.stress_load <= .8
            effects["family_interest"] = float((1 if ready and interest >= .45 else -1 if interest < .3 else 0) if yes else 0)
        else:
            recent = _prior(world,p.id,name,{"family_talk"})
            if not recent or recent[-1][1].year < world.current_year-1 or recent[-1][1].impacts["family_interest"] != 1.:
                raise ValueError("First record a separately accepted positive family conversation.")
            if any(r["status"] == "pregnant" and p.id in (r["actor_id"],r["partner_id"]) for r in pregnancy_records(world)):
                raise ValueError("There is an unresolved recorded pregnancy.")
            if len(_tree(world).children_of(p.id)) >= MAX_BIRTHS:
                raise ValueError("The current family capacity is reached.")
            carrier = p if k == "pregnancy_self" else npc
            if not 18 <= world.current_year-carrier.birth_year <= 45:
                raise ValueError("Outside this fictional gestational age window.")
            yes = ready and interest >= .45 and carrier.health.vitality >= 50 and p.health.stress_load < .75
            effects["pregnancy"] = float(yes and _pregnancy_draw(world,p.id,name,k,world.current_year) < .65)
    effects["accepted"] = float(yes)

def validate(world):
    """Structural admission for newly introduced receipts and resolutions."""
    if len(world.event_log) > MAX_EVIDENCE and any(e.origin == ORIGIN for e in world.event_log[MAX_EVIDENCE:]):
        raise ValueError("Family evidence exceeds capacity.")
    active_intents = set()
    counts = Counter()
    positive = {}
    pregnancies = {}
    for i, e in enumerate(world.event_log[:MAX_EVIDENCE]):
        if e.origin == "rule:everyday_agency" and e.tags[:3] == ["everyday_agency","step","v1"]:
            s = json.loads(e.tags[4]); k, name = s["kind"], s["subject"]
            if k not in RULES:
                continue
            actor=e.actor_id
            if k in INTENTIONS:
                key=(actor,name)
                if name not in DOMAINS or (k=="clear_intention" and key not in active_intents):
                    raise ValueError("Invalid intention sequence.")
                if k=="set_intention": active_intents.add(key)
                else: active_intents.remove(key)
                limit=MAX_CENTS if name=="savings" else 120 if name=="career" else 100
                if not 0<=e.impacts["baseline"]<=limit or (name=="savings" and not e.impacts["baseline"].is_integer()):
                    raise ValueError("Invalid intention baseline.")
                continue
            if e.impacts["accepted"] not in (0.,1.) or (not e.impacts["accepted"] and any(
                    e.impacts[m] for m in RULES[k][4]-{"accepted"})):
                raise ValueError("Refusal cannot create an outcome.")
            key=(actor,name,"pregnancy" if k in PREGNANCY else k,e.year)
            counts[key]+=1
            if counts[key]>(6 if k in CARE or k=="household_work" else 1):
                raise ValueError("Repeated family invitation.")
            if k in INVITATIONS:
                from .shared_journeys import _historic_consent
                from .relationship_journey import _kin
                if not _historic_consent(world,actor,name,i,e.year) or _kin(world,actor,name):
                    raise ValueError("Family invitation without historical adult relationship.")
            if k == "household_work":
                from .personal_contracts import union_record
                j = next((j for j in [*world.closed_journeys,world.relationship_journey] if j and
                          j.protagonist_id == actor and j.participant_id == name and
                          (j.status == "committed" or j.steps[-1].event_index>i) and
                          (r := union_record(world,j)) and r["household_event"] is not None and
                          r["household_event"] < i),None)
                if j is None:
                    raise ValueError("Household work requires historical shared occupancy.")
            if k in CARE:
                age=e.year-world.characters[name].birth_year
                if name not in _tree(world).children_of(actor) or not (5 if k=="child_learning" else 0)<=age<18:
                    raise ValueError("Invalid historical child-care recipient.")
            if k=="family_talk":
                if e.impacts["family_interest"] not in (-1.,0.,1.):
                    raise ValueError("Invalid family conversation stance.")
                positive[actor,name]=(e.year,e.impacts["family_interest"])
            if k in PREGNANCY:
                if (actor,name) not in positive or positive[actor,name][0]<e.year-1 or positive[actor,name][1]!=1.:
                    raise ValueError("Pregnancy has no separate positive conversation receipt.")
                carrier=actor if k=="pregnancy_self" else name
                if not 18<=e.year-world.characters[carrier].birth_year<=45:
                    raise ValueError("Invalid fictional gestational age.")
                expected=float(e.impacts["accepted"] and _pregnancy_draw(world,actor,name,k,e.year)<.65)
                if e.impacts["pregnancy"]!=expected:
                    raise ValueError("Pregnancy outcome differs from recorded attempt.")
                if expected:
                    if any(actor in q[:2] or name in q[:2] for q in pregnancies.values()):
                        raise ValueError("Overlapping pregnancy receipts.")
                    pregnancies[i]=(actor,name,e.year)
        elif e.origin==ORIGIN:
            if e.cause_id not in pregnancies:
                raise ValueError("Orphan or duplicate pregnancy resolution.")
            actor, name, year=pregnancies.pop(e.cause_id)
            is_birth=e.tags==["family_plan","birth"]
            closed=e.tags==["family_plan","closed_unresolved"]
            if (not (is_birth or closed) or e.year <= year and is_birth
                    or e.year<year or e.actor_id!=actor or e.category!="family"
                    or e.involved[:2]!=[actor,name] or e.impacts or e.ripple_horizon!=0):
                raise ValueError("Invalid pregnancy resolution.")
            if is_birth:
                if len(e.involved)!=3:
                    raise ValueError("Missing child identity.")
                child=world.characters.get(e.involved[2])
                if (not child or child.birth_year!=e.year or _tree(world).parents.get(child.id)!= {actor,name}
                        or any(world.characters[x].death_year is not None and world.characters[x].death_year<=e.year for x in (actor,name))
                        or e.title!="Child born" or e.description!=f"{world.characters[actor].name} and {world.characters[name].name} welcome {child.name}."):
                    raise ValueError("Birth must match exact new family links.")
            elif e.title!="Family plan closed" or e.description!=CLOSURE_TEXT or len(e.involved)!=2 or not any(world.characters[x].death_year is not None
                         and world.characters[x].death_year<=e.year for x in (actor,name)):
                raise ValueError("Unresolved closure without terminal participant.")
    for _, (actor,name,year) in pregnancies.items():
        if world.current_year > year+1 or any(world.characters[x].death_year is not None for x in (actor,name)):
            raise ValueError("Past-due or terminal pregnancy without resolution.")

def settle(world, year):
    """Only in a confirmed annual turn; never from a status read."""
    from aetherweave.agents.family import FamilyAgent
    events=[]
    for r in pregnancy_records(world):
        if r["status"]!="pregnant":
            continue
        actor,name=r["actor_id"],r["partner_id"]
        if actor!=world.protagonist_id:
            raise ValueError("An unresolved pregnancy cannot transfer to an heir.")
        terminal=any(world.characters[x].death_year is not None for x in (actor,name))
        if not terminal and year<=r["year"]:
            continue
        if terminal:
            e=Event(year=year,category="family",title="Family plan closed",
                description=CLOSURE_TEXT,
                involved=[actor,name],actor_id=actor,tags=["family_plan","closed_unresolved"],
                cause_id=r["event_index"],origin=ORIGIN,ripple_horizon=0)
        else:
            rng=random.Random(int(hashlib.sha256(f"{world.seed}:{actor}:{name}:{r['event_index']}:family-birth".encode()).hexdigest()[:16],16))
            birth=FamilyAgent()._create_child(world,year,rng,name,world.characters[name].traits)
            child=birth.involved[0]
            e=Event(year=year,category="family",title="Child born",
                description=f"{world.characters[actor].name} and {world.characters[name].name} welcome {world.characters[child].name}.",
                involved=[actor,name,child],actor_id=actor,tags=["family_plan","birth"],
                cause_id=r["event_index"],origin=ORIGIN,ripple_horizon=0)
        world.event_log.append(e);events.append(e)
    return events

def verify_transition(before,after,action):
    validate(before);validate(after)
    new=[e for e in after.event_log[len(before.event_log):] if e.origin==ORIGIN]
    annual=action in {"play_one_year","play_planned_year"}
    if new and not annual:
        raise ValueError("Family resolution requires a confirmed annual turn.")
    if annual:
        expected={r["event_index"] for r in pregnancy_records(before) if r["status"]=="pregnant"
                  and (before.current_year>r["year"] or any(after.characters[x].death_year is not None for x in (r["actor_id"],r["partner_id"])))}
        if {e.cause_id for e in new}!=expected or len(new)!=len(expected):
            raise ValueError("Missing or unrelated family resolution.")
        for e in new:
            if e.year!=before.current_year:
                raise ValueError("Resolution outside completed year.")
            terminal=any(after.characters[x].death_year is not None for x in e.involved[:2])
            if terminal != (e.tags[1]=="closed_unresolved"):
                raise ValueError("Resolution does not reflect terminal participant state.")
            if e.tags[1]=="birth" and e.involved[-1] in before.characters:
                raise ValueError("A birth cannot reuse an existing identity.")
