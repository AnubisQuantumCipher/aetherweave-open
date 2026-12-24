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


def deepen_contacts(world, year: int, category: str, intensity: float, targets: list[str]):
    """Actual existing contacts; targeted interactions record their response."""
    actor = world.protagonist_id
    candidates = contact_candidates(world, year, category, targets)
    effects, participants, memories = [], [], []
    if intensity == 0.0:
        return effects, participants, memories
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
