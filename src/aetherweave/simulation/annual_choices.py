"""Bounded, deterministic yearly relationship actions.

Annual social and family focus differ by whom the character actually spends
time with. There is no assertion of forced reciprocation: only contact and
the corresponding small improvement on existing outgoing relationships.
"""
from __future__ import annotations

from aetherweave.models.family import FamilyTree


def deepen_contacts(world, year: int, category: str, intensity: float, targets: list[str]) -> list[str]:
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
                   if h.get("kind") in {"marriage", "romantic_start", "divorce", "breakup"}]
        if markers and markers[-1] in {"marriage", "romantic_start"}:
            family.add(dst)
    family.discard(actor)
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
    effects = []
    if intensity == 0.0:
        return effects
    for rel in candidates[:3]:
        old_aff, old_trust = rel.affection, rel.trust
        rel.affection = min(100.0, old_aff + intensity * 3.5)
        rel.trust = min(100.0, old_trust + intensity * 2)
        rel.last_interact_year = year
        rel.history.append({"year": year, "kind": "annual_" + category,
                            "delta_aff": rel.affection-old_aff,
                            "delta_trust": rel.trust-old_trust,
                            "summary": "Made time for an existing contact."})
        effects.append(f"Spent time with {world.characters[rel.to_id].name}: affection {rel.affection-old_aff:+.1f}, trust {rel.trust-old_trust:+.1f}.")
    if not effects:
        effects.append("No available existing contact for this focus.")
    return effects
