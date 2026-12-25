"""Bounded, deterministic yearly relationship actions.

Annual social and family focus differ by whom the character actually spends
time with. There is no assertion of forced reciprocation: only contact and
the corresponding small improvement on existing outgoing relationships.
"""
from __future__ import annotations

from aetherweave.models.family import FamilyTree


def family_ids(world) -> set[str]:
    actor = world.protagonist_id
    tree = FamilyTree.from_graph(world.graph, character_ids=world.characters)
    family = set(tree.parents.get(actor, set())) | set(tree.children.get(actor, set()))
    for parent in tree.parents.get(actor, set()):
        family.update(tree.children.get(parent, set()))
    # Older checkpoints have seeded family identities but no explicit links.
    family.update(cid for cid in world.characters
                  if cid in {f"mother_of_{actor}", f"father_of_{actor}"}
                  or cid.startswith("sibling_") and cid.endswith(f"_of_{actor}"))
    # Marriage/partner is not an ancestry edge. A recorded marriage
    # or romantic partnership that was not subsequently ended counts.
    for (src, dst), rel in world.graph.edges.items():
        if src != actor:
            continue
        markers = [h.get("kind") for h in rel.history
                   if h.get("kind") in {"marriage", "romantic_start", "divorce", "breakup", "romantic_end", "dating_end"}]
        if markers and markers[-1] in {"marriage", "romantic_start"}:
            family.add(dst)
    j = world.relationship_journey
    if j is not None and j.protagonist_id == actor and j.status == "committed":
        family.add(j.participant_id)
    family.discard(actor)
    return family


def contact_candidates(world, year: int, category: str, targets: list[str] | None = None):
    actor = world.protagonist_id
    family = family_ids(world)
    candidates = []
    for (src, dst), rel in world.graph.edges.items():
        if src != actor or dst == actor or dst not in world.characters:
            continue
        other = world.characters[dst]
        if other.birth_year > year or other.death_year is not None and other.death_year <= year:
            continue
        if (category == "family") != (dst in family) or targets and dst not in targets:
            continue
        candidates.append(rel)
    # Consistent selection independent of insertion order; at most three
    # existing contacts. Do not invent friendships or relationships.
    candidates.sort(key=lambda r: (-r.salience, r.to_id))
    return candidates


def participation(world, category, targets=(), *, menu=False):
    """Only the menu may search beyond the original three. Never substitute at settlement."""
    from .living_relationships import MAX_CONTACTS
    from .living_moments import outing_refusals, relationship_barriers

    year, actor = world.current_year, world.protagonist_id
    declined = outing_refusals(world)
    rows = []
    limit = MAX_CONTACTS if menu else 3
    for edge in contact_candidates(world, year, category, targets)[:limit]:
        target = edge.to_id
        incoming = world.graph.get(target, actor)
        if target in declined:
            status = "prior_refusal"
        elif incoming is None:
            status = "no_reciprocal_contact"
        elif relationship_barriers(incoming):
            status = "not_willing"
        else:
            status = "participates"
        rows.append({"target_id": target, "name": world.characters[target].name[:160],
                     "status": status, "response_index": declined.get(target)})
    return rows


def participation_receipt(before, after, plan):
    """Cross-check the committed actors against the pre-turn decision, never later scores."""
    if plan in ("social", "social_time", "family", "family_time"):
        category, targets = plan.split("_")[0], ()
    elif plan.startswith("bond:"):
        targets = (plan[5:],)
        category = "family" if targets[0] in family_ids(before) else "social"
    else:
        return None
    start = len(before.event_log)
    actor = before.protagonist_id
    indices = [i for i in range(start, len(after.event_log))
               if after.event_log[i].origin == "rule:engine"
               and after.event_log[i].tags[:1] == ["player_action"]]
    if len(indices) != 1:
        raise ValueError("Expected one recorded annual contact decision.")
    index = indices[0]
    event = after.event_log[index]
    rows = participation(before, category, targets)
    expected = [r["target_id"] for r in rows if r["status"] == "participates"]
    plans = [tag for tag in event.tags if tag.startswith("path_plan:")]
    if (event.actor_id != actor or event.year != before.current_year or event.category != "decision"
            or event.tags[:2] != ["player_action", category] or event.involved != expected
            or plans != ([] if plan == category else ["path_plan:" + plan])
            or (targets and expected != list(targets))):
        raise ValueError("Annual participation does not match the recorded decision.")
    for row in rows:
        if row["status"] == "prior_refusal":
            source = row["response_index"]
            if (after.event_log[source] != before.event_log[source]
                    or f"Respected outing response #{source}." not in event.description):
                raise ValueError("Missing annual refusal reference.")
    return {"rule": "annual_contact_v1", "event_index": index, "year": event.year, "contacts": rows,
            "note": "Simulated annual participation only. Skipped contacts received no new invitation. "
                    "This grants no outing, trip, care or romantic consent."}


def deepen_contacts(world, year: int, category: str, intensity: float, targets: list[str]):
    """Actual existing contacts; targeted interactions record their response."""
    actor = world.protagonist_id
    effects, participants, memories = [], [], []
    if intensity == 0.0:
        return effects, participants, memories
    if world.schema_version == 2:
        if year != world.current_year:
            raise ValueError("Annual contact year mismatch.")
        rows = participation(world, category, targets)
        candidates = [world.graph.get(actor, row["target_id"]) for row in rows if row["status"] == "participates"]
        for row in rows:
            if row["status"] == "prior_refusal":
                effects.append(f"Respected outing response #{row['response_index']}. No further request.")
        skipped = sum(row["status"] in {"not_willing", "no_reciprocal_contact"} for row in rows)
        if skipped:
            effects.append(f"Other contacts who did not participate: {skipped}.")
    else:
        candidates = contact_candidates(world, year, category, targets)
    for rel in candidates[:3]:
        old_aff, old_trust = rel.affection, rel.trust
        rel.affection = min(100.0, old_aff + intensity * 3.5)
        rel.trust = min(100.0, old_trust + intensity * 2)
        rel.last_interact_year = year
        rel.history.append({"year": year, "kind": "annual_" + category,
                            "delta_aff": rel.affection-old_aff,
                            "delta_trust": rel.trust-old_trust,
                            "summary": "Made time for an existing contact."})
        name = world.characters[rel.to_id].name
        participants.append(rel.to_id)
        effects.append(f"Spent time with {name}: affection {rel.affection-old_aff:+.1f}, trust {rel.trust-old_trust:+.1f}.")
        # A deliberately selected contact can respond through their own
        # already-existing relationship. No guaranteed affection and no
        # invented reciprocal edge; their conflict/traits govern response.
        if targets:
            reverse = world.graph.get(rel.to_id, actor)
            if reverse is not None:
                npc = world.characters[rel.to_id]
                willingness = max(0., min(1., (1.-reverse.conflict/100.)*(.75+.125*(npc.traits.agreeableness+1.))))
                old = reverse.trust
                reverse.trust = min(100., old + 1.5 * intensity * willingness)
                reverse.last_interact_year = year
                change = reverse.trust-old
                reverse.history.append({"year":year,"kind":"annual_contact","delta_aff":0.,"delta_trust":change,"summary":"Spent time together; response depends on the existing relationship."})
                summary = f"{world.protagonist().name} spent time with {name}. {name}'s trust changed by {change:+.1f}."
                effects.append(f"{name}'s trust in you: {change:+.1f}.")
                memories.append((rel.to_id, summary, change))
    if not effects:
        effects.append("No available existing contact for this focus.")
    return effects, participants, memories
