"""Caves-of-Qud-style replacement grammar + state machine for crowd NPCs.

Loaded lazily from ``data/npc_grammar.yaml``; no module-level I/O at
import. Deterministic given a caller-supplied ``random.Random`` — matches
the same contract as ``procedural/names.py`` so the seeded LifecycleRNG
upstream stays the single source of randomness.

Public surface:
* ``Grammar`` — replacement engine, ``expand(key, rng)`` returns one rendered string.
* ``StateMachine`` — N-step walk, emits a sequence of grammar event keys.
* ``backstory(npc_id, *, rng, depth=4)`` — composes a 1-2 sentence NPC history.

Fails closed on unknown placeholders, runaway recursion, and malformed YAML.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from aetherweave.catalogs import catalog_path

import yaml
from pydantic import BaseModel, ConfigDict, Field

_DEFAULT_GRAMMAR_PATH = (
    catalog_path("npc_grammar.yaml")
)

# Cap on nested expansion depth — a candidate may reference other keys
# which may reference more keys. Real grammars top out at ~3 levels;
# anything beyond 16 is a cycle and we fail closed.
_MAX_EXPANSION_DEPTH = 16

_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")


class _Transition(BaseModel):
    """One state-machine edge, validated on load."""

    model_config = ConfigDict(strict=True, extra="forbid")

    next_state: str
    event_key: str


class _CatalogSchema(BaseModel):
    """YAML root — used purely for load-time validation."""

    model_config = ConfigDict(strict=True, extra="forbid")

    version: int
    grammar: dict[str, list[str]]
    state_machine: dict[str, object] = Field(default_factory=dict)


@dataclass(frozen=True)
class StateMachine:
    """N-step walker over grammar-key transitions.

    ``start`` is a key into ``transitions``. Each step picks one
    (next_state, event_key) uniformly via the supplied RNG. Returns the
    event_key sequence; rendering happens through the Grammar.
    """

    start: str
    transitions: dict[str, tuple[tuple[str, str], ...]]

    def walk(self, rng: random.Random, steps: int) -> list[str]:
        if steps <= 0:
            return []
        if self.start not in self.transitions:
            raise ValueError(f"state_machine start '{self.start}' has no transitions")
        events: list[str] = []
        state = self.start
        for _ in range(steps):
            edges = self.transitions.get(state)
            # Terminal state — stop early rather than loop forever.
            if not edges:
                break
            next_state, event_key = rng.choice(edges)
            events.append(event_key)
            state = next_state
        return events


@dataclass(frozen=True)
class Grammar:
    """Replacement-grammar engine.

    ``rules[key]`` is a tuple of candidate strings. Each candidate may
    contain ``{other_key}`` placeholders which recursively expand.
    """

    rules: dict[str, tuple[str, ...]]

    def expand(self, key: str, rng: random.Random) -> str:
        if key not in self.rules:
            raise ValueError(f"grammar key '{key}' is undefined")
        candidate = rng.choice(self.rules[key])
        return self._resolve(candidate, rng, depth=0)

    def _resolve(self, text: str, rng: random.Random, *, depth: int) -> str:
        if depth >= _MAX_EXPANSION_DEPTH:
            raise ValueError(
                f"grammar expansion exceeded depth {_MAX_EXPANSION_DEPTH} "
                f"(cycle in rules?): {text!r}"
            )
        # Terminal — no braces left, return as-is.
        if "{" not in text:
            return text
        # Replace every placeholder in one left-to-right pass. Each
        # replacement is itself expanded so nested references resolve.
        def _sub(match: re.Match[str]) -> str:
            ref = match.group(1)
            if ref not in self.rules:
                raise ValueError(f"grammar key '{ref}' referenced but undefined")
            picked = rng.choice(self.rules[ref])
            return self._resolve(picked, rng, depth=depth + 1)

        return _PLACEHOLDER_RE.sub(_sub, text)


@dataclass(frozen=True)
class _Catalog:
    grammar: Grammar
    machine: StateMachine


@lru_cache(maxsize=4)
def _load_catalog(path: Path | None = None) -> _Catalog:
    """Parse + validate ``npc_grammar.yaml``. Cached by path."""
    p = path if path is not None else _DEFAULT_GRAMMAR_PATH
    raw = yaml.safe_load(p.read_text())
    schema = _CatalogSchema.model_validate(raw)

    grammar = Grammar(
        rules={k: tuple(v) for k, v in schema.grammar.items()},
    )
    # Reject any grammar key with an empty candidate list — a silent
    # IndexError at expand-time would be worse than a load-time refusal.
    for key, candidates in grammar.rules.items():
        if not candidates:
            raise ValueError(f"grammar key '{key}' has empty candidate list")

    sm_raw = schema.state_machine
    start = sm_raw.get("start") if isinstance(sm_raw, dict) else None
    transitions_raw = sm_raw.get("transitions") if isinstance(sm_raw, dict) else None
    if not isinstance(start, str) or not isinstance(transitions_raw, dict):
        raise ValueError("state_machine must define 'start' (str) and 'transitions' (dict)")

    transitions: dict[str, tuple[tuple[str, str], ...]] = {}
    for state, edges in transitions_raw.items():
        if not isinstance(edges, list) or not edges:
            raise ValueError(f"state '{state}' must have a non-empty transition list")
        parsed: list[tuple[str, str]] = []
        for edge in edges:
            if not (isinstance(edge, list) and len(edge) == 2
                    and isinstance(edge[0], str) and isinstance(edge[1], str)):
                raise ValueError(
                    f"state '{state}' transition must be [next_state, event_key]: got {edge!r}"
                )
            next_state, event_key = edge[0], edge[1]
            if event_key not in grammar.rules:
                raise ValueError(
                    f"state '{state}' references unknown grammar key '{event_key}'"
                )
            parsed.append((next_state, event_key))
        transitions[state] = tuple(parsed)

    machine = StateMachine(start=start, transitions=transitions)
    return _Catalog(grammar=grammar, machine=machine)


def load_grammar(path: Path | None = None) -> Grammar:
    """Public accessor for the replacement grammar (cached)."""
    return _load_catalog(path).grammar


def load_state_machine(path: Path | None = None) -> StateMachine:
    """Public accessor for the backstory state machine (cached)."""
    return _load_catalog(path).machine


def backstory(npc_id: str, *, rng: random.Random, depth: int = 4) -> str:
    """Compose a 1-2 sentence backstory for a background NPC.

    Walks ``depth`` steps through the state machine, renders each event
    via the grammar, dedupes consecutive duplicates (same event_key in
    a row reads as filler), and stitches the rendered fragments into
    prose. The ``npc_id`` is unused for randomness — the caller-supplied
    ``rng`` is the sole determinism source — but it threads through so
    upstream agents can log "backstory for npc=foo".
    """
    if depth <= 0:
        return ""
    catalog = _load_catalog()
    keys = catalog.machine.walk(rng, depth)
    if not keys:
        return ""

    # Drop consecutive duplicate event-keys — two redemptions in a row
    # is structurally fine but reads as filler.
    deduped: list[str] = []
    for key in keys:
        if not deduped or deduped[-1] != key:
            deduped.append(key)

    fragments = [catalog.grammar.expand(key, rng) for key in deduped]

    # Two-sentence ceiling: first sentence is the opening fragment;
    # remaining fragments join with semicolons into the second sentence.
    if len(fragments) == 1:
        return _capitalize(fragments[0]) + "."
    head = _capitalize(fragments[0]) + "."
    tail = "; ".join(fragments[1:]) + "."
    return f"{head} They {tail}"


def _capitalize(text: str) -> str:
    """Capitalize first letter without lowercasing the rest (preserves proper nouns)."""
    if not text:
        return text
    return text[0].upper() + text[1:]


__all__ = [
    "Grammar",
    "StateMachine",
    "backstory",
    "load_grammar",
    "load_state_machine",
]
