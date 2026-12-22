"""Read-only pathway evidence and bounded, recorded annual decision outcomes.

Receipt fields describe *observed* before/after state, not a prediction or a
claim that the player's intervention caused every change that year.
Receipts are attached to the already-recorded decision event, not a second
simulation, and are persisted in the canonical event log across succession.
"""
from __future__ import annotations

from aetherweave.models import WorldState
from aetherweave.models.family import FamilyTree
from aetherweave.simulation.annual_choices import family_ids

TAG = "life_path_record"
METRICS = ("career_capital", "education_years", "vitality", "mental_stability",
           "stress", "cash", "debt", "family_trust", "social_trust",
           "family_contacts", "social_contacts")
CODES = dict(zip(METRICS, ("c","e","v","m","s","ca","d","f","t","fc","sc"), strict=True))
MAX_RECENT = 6
MAX_ANCESTORS = 4


def snapshot(world: WorldState) -> dict[str, float]:
    char = world.protagonist()
    family = family_ids(world)
    trusts: dict[bool, list[float]] = {True: [], False: []}
    # Incoming trust is the other character's attitude, not our own.
    for (src, dst), rel in world.graph.edges.items():
        if dst != char.id or src == char.id or src not in world.characters:
            continue
        npc = world.characters[src]
        if npc.birth_year > world.current_year or (
            npc.death_year is not None and npc.death_year <= world.current_year
        ):
            continue
        trusts[src in family].append(rel.trust)
    def avg(values: list[float]) -> float:
        return sum(values) / len(values) if values else 0.0
    raw = {
        "career_capital": char.career.human_capital, "education_years": char.education_record.years_attended,
        "vitality": char.health.vitality, "mental_stability": char.health.mental_stability,
        "stress": char.health.stress_load, "cash": char.finances.liquid_savings,
        "debt": char.finances.debt_principal, "family_trust": avg(trusts[True]),
        "social_trust": avg(trusts[False]), "family_contacts": len(trusts[True]),
        "social_contacts": len(trusts[False]),
    }
    return {k: round(float(v), 6) for k, v in raw.items()}


def record(world: WorldState, year: int, prior_count: int, before: dict[str, float],
           *, plan_id: str | None = None) -> dict | None:
    """Enrich only the current committed decision event, never past records."""
    actor = world.protagonist_id
    matches = [(i, e) for i, e in enumerate(world.event_log[prior_count:], start=prior_count)
               if e.year == year and e.category == "decision"
               and e.origin == "rule:engine" and e.actor_id == actor and "player_action" in e.tags]
    if not matches:
        return None
    if len(matches) != 1:
        raise ValueError("Ambiguous annual decision evidence")
    index, event = matches[0]
    after = snapshot(world)
    if TAG not in event.tags:
        event.tags.append(TAG)
    if plan_id is not None:
        event.tags.append("path_plan:" + plan_id)
    for k in METRICS:
        event.impacts["lp0_" + CODES[k]] = before[k]
        event.impacts["lp1_" + CODES[k]] = after[k]
    return _receipt(index, event)


def _receipt(index, event) -> dict:
    before = {k: event.impacts["lp0_" + CODES[k]] for k in METRICS}
    after = {k: event.impacts["lp1_" + CODES[k]] for k in METRICS}
    plan = next((t.removeprefix("path_plan:") for t in event.tags if t.startswith("path_plan:")), None)
    return {"event_index": index, "year": event.year, "actor_id": event.actor_id,
            "title": event.title, "plan_id": plan,
            "before": before, "after": after,
            "observed": {k: round(after[k] - before[k], 6) for k in METRICS}}


def history(world: WorldState) -> dict:
    """Bounded pathway history with separate current and ancestor scopes.

    Legacy events have no observed metrics; they remain historical facts,
    not invented reconstructed outcomes. Averages use only existing living
    incoming contacts; the contact counts accompany them.
    """
    actor = world.protagonist_id
    ancestry = set(FamilyTree.from_graph(world.graph, character_ids=world.characters).lineage_of(actor))
    current, ancestors = [], []
    for i in range(len(world.event_log)-1, -1, -1):
        e = world.event_log[i]
        if e.origin != "rule:engine" or e.category != "decision" or TAG not in e.tags:
            continue
        if e.actor_id not in world.characters or not all(
            prefix+CODES[k] in e.impacts for prefix in ("lp0_", "lp1_") for k in METRICS
        ):
            continue
        if e.actor_id == actor and len(current) < MAX_RECENT:
            current.append(_receipt(i, e))
        elif e.actor_id in ancestry and len(ancestors) < MAX_ANCESTORS:
            receipt = _receipt(i, e)
            receipt["name"] = world.characters[e.actor_id].name
            ancestors.append(receipt)
        if len(current) >= MAX_RECENT and len(ancestors) >= MAX_ANCESTORS:
            break
    return {"recent": current, "ancestral_recent": ancestors, "current": snapshot(world),
            "note": "Observed full-year changes, not guaranteed causal effects. Older unmeasured years are not reconstructed."}
