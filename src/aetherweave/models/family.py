"""FamilyTree — read model over RelationshipGraph parent_child edges.

The graph is the source of truth for kinship: every parent → child bond
is wired by ``FamilyAgent._maybe_child`` as a directed edge whose
history carries ``kind='parent_child'``. FamilyTree projects that edge
set into three queries the gameplay layer needs:

  - ``lineage_of(char_id)`` — ordered ancestor chain (parent, grand-
    parent, …) up to the root. Order is breadth-first; ties broken by
    sorted id for determinism.
  - ``descendants_of(char_id)`` — every direct + indirect descendant.
  - ``siblings_of(char_id)`` — characters that share at least one
    parent with ``char_id`` (and aren't ``char_id`` itself).

Pure read model: no I/O, no RNG, no mutation. Built from a
``RelationshipGraph`` snapshot via ``FamilyTree.from_graph``. Cycles
are defended against — a malformed graph that loops parent → child →
parent never hangs the traversal.

Engine note: the seeded initial social circle (mother / father in
``engine._seed_initial_social_circle``) does NOT carry parent_child
history markers — the engine uses an id-naming convention
(``father_of_<id>``, ``mother_of_<id>``) instead. ``from_graph``
accepts an optional ``include_id_convention=True`` to fold those seed
parents in, so ``lineage_of(protagonist)`` returns the bootstrap
parents on a freshly created world.
"""
from __future__ import annotations

import re
from collections import deque
from collections.abc import Iterable, Mapping

from pydantic import BaseModel, ConfigDict, Field

from .relationships import RelationshipGraph


def _has_parent_child_kind(history: Iterable[dict]) -> bool:
    """True iff any history entry carries kind='parent_child'."""
    return any(entry.get("kind") == "parent_child" for entry in history)


class FamilyTree(BaseModel):
    """Kinship projection of a RelationshipGraph.

    ``parents`` maps child_id -> set of parent_ids. Reversal
    (``children``) is derived and kept in sync at construction.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    parents: dict[str, set[str]] = Field(default_factory=dict)
    children: dict[str, set[str]] = Field(default_factory=dict)

    @classmethod
    def from_graph(
        cls,
        graph: RelationshipGraph,
        *,
        include_id_convention: bool = True,
        character_ids: Iterable[str] | None = None,
    ) -> FamilyTree:
        """Build a FamilyTree from a RelationshipGraph.

        ``include_id_convention`` honors the engine's seeded-parent id
        scheme (``father_of_<id>`` / ``mother_of_<id>``). When True
        (default) those bootstrap parents are folded in so the tree
        reflects the same kinship a player sees on the protagonist's
        sheet. ``character_ids`` constrains the convention sweep when
        provided so we don't synthesize parent links for ids that
        aren't in the world.
        """
        parents: dict[str, set[str]] = {}
        known = set(character_ids) if character_ids is not None else None

        def born(cid: str) -> int | None:
            # New callers supply the actual character mapping. Old read-only
            # callers often supply keys; recover generated birth IDs only.
            if isinstance(character_ids, Mapping):
                obj = character_ids.get(cid)
                if obj is not None:
                    return obj.birth_year
            match = re.match(r"^(?:npc_)?child_(\d+)_\d+_", cid)
            return int(match.group(1)) if match else None

        # New edges explicitly distinguish direction. Legacy reciprocal
        # parent_child tags are ambiguous without corroborating age evidence.
        # Project them, never edit history. Reject unresolved pairs.
        for (a, b), rel in graph.edges.items():
            if a == b or (known is not None and (a not in known or b not in known)):
                continue
            if not _has_parent_child_kind(rel.history):
                continue
            reverse = graph.get(b, a)
            if reverse is not None and _has_parent_child_kind(reverse.history):
                ay, by = born(a), born(b)
                # A recorded child must be younger; with ID-only callers a
                # birth marker matching the generated target identifies it.
                years = {h.get("year") for h in rel.history if h.get("kind") == "parent_child"}
                if ay is not None and by is not None:
                    if ay >= by:
                        continue
                elif by is None or by not in years:
                    continue
            else:
                ay, by = born(a), born(b)
                if ay is not None and by is not None and ay >= by:
                    continue
            parents.setdefault(b, set()).add(a)

        # 2. Optional: fold in id-convention seeded parents.
        if include_id_convention:
            # Walk every character that has a parent under the convention.
            # We discover those by scanning the edges' endpoints — that's
            # the same set of ids the graph carries.
            endpoints: set[str] = set()
            for a, b in graph.edges:
                endpoints.add(a)
                endpoints.add(b)
            if known is not None:
                endpoints |= known
            for child_id in endpoints:
                for prefix in ("father_of_", "mother_of_"):
                    parent_id = f"{prefix}{child_id}"
                    if known is not None and parent_id not in known:
                        continue
                    # Without a known-set we can only include the convention if
                    # the parent shows up as an endpoint somewhere — otherwise
                    # we'd invent parents that don't exist.
                    if known is None and parent_id not in endpoints:
                        continue
                    py, cy = born(parent_id), born(child_id)
                    if parent_id != child_id and (py is None or cy is None or py < cy):
                        parents.setdefault(child_id, set()).add(parent_id)

            # Engine's seeded siblings share the original family's parents.
            # Resolve only the exact ID convention with a present anchor
            # person; never assume that matching surnames imply kinship.
            for sibling_id in endpoints:
                match = re.fullmatch(r"sibling_\d+_of_(.+)", sibling_id)
                if match is None:
                    continue
                original = match.group(1)
                if original == sibling_id or original not in endpoints:
                    continue
                for parent in parents.get(original, set()):
                    py, sy = born(parent), born(sibling_id)
                    if py is None or sy is None or py < sy:
                        parents.setdefault(sibling_id, set()).add(parent)

        # 3. Derive children-of map.
        children: dict[str, set[str]] = {}
        for child_id, parent_set in parents.items():
            for pid in parent_set:
                children.setdefault(pid, set()).add(child_id)

        return cls(parents=parents, children=children)

    def excludes_romance(self, a: str, b: str) -> bool:
        """Blood relatives: ancestors, descendants, siblings and shared ancestors."""
        if a == b:
            return True
        ancestors_a = set(self.lineage_of(a))
        ancestors_b = set(self.lineage_of(b))
        return b in ancestors_a or a in ancestors_b or bool(ancestors_a & ancestors_b)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def lineage_of(self, char_id: str) -> list[str]:
        """Ordered ancestor chain (parents first, then grandparents, …).

        Breadth-first walk up the ``parents`` map; cycle-safe via a
        visited set. Ties at the same depth break by sorted id so the
        order is stable across runs.
        """
        out: list[str] = []
        seen: set[str] = {char_id}
        frontier: deque[str] = deque([char_id])
        while frontier:
            current = frontier.popleft()
            next_parents = sorted(self.parents.get(current, set()))
            for pid in next_parents:
                if pid in seen:
                    continue
                seen.add(pid)
                out.append(pid)
                frontier.append(pid)
        return out

    def descendants_of(self, char_id: str) -> list[str]:
        """Every descendant (direct + indirect) in breadth-first order.

        Mirror of ``lineage_of`` walking down ``children``. Cycle-safe.
        """
        out: list[str] = []
        seen: set[str] = {char_id}
        frontier: deque[str] = deque([char_id])
        while frontier:
            current = frontier.popleft()
            next_kids = sorted(self.children.get(current, set()))
            for kid in next_kids:
                if kid in seen:
                    continue
                seen.add(kid)
                out.append(kid)
                frontier.append(kid)
        return out

    def siblings_of(self, char_id: str) -> list[str]:
        """Characters that share at least one parent with ``char_id``.

        Excludes ``char_id`` itself. Order is stable (sorted id).
        """
        my_parents = self.parents.get(char_id, set())
        if not my_parents:
            return []
        sibs: set[str] = set()
        for pid in my_parents:
            for other in self.children.get(pid, set()):
                if other == char_id:
                    continue
                sibs.add(other)
        return sorted(sibs)

    def children_of(self, char_id: str) -> list[str]:
        """Direct children only (one hop). Sorted id for stable order."""
        return sorted(self.children.get(char_id, set()))


def excludes_romance(graph: RelationshipGraph, tree: FamilyTree, a: str, b: str) -> bool:
    # Ambiguous legacy tags still establish a family bond, not its direction.
    for edge in (graph.get(a, b), graph.get(b, a)):
        if edge is not None and any(h.get("kind") in {"parent_child", "child_parent"}
                                    for h in edge.history):
            return True
    # A missing legacy parent record must not turn a seeded sibling into
    # an eligible romance. The direct fixture IDs establish that bond.
    def seeded_anchor(cid: str) -> str | None:
        m = re.fullmatch(r"sibling_\d+_of_(.+)", cid)
        return m.group(1) if m else None

    sa, sb = seeded_anchor(a), seeded_anchor(b)
    if sa == b or sb == a or (sa is not None and sa == sb):
        return True
    return tree.excludes_romance(a, b)


__all__ = ["FamilyTree", "excludes_romance"]
