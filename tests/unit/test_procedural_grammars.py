"""Tests for the NPC backstory replacement-grammar + state-machine engine.

Determinism is the load-bearing contract — same RNG seed must produce
byte-identical output. Diversity test guards against accidental
near-collapse (one candidate dominating) by sampling 20 seeds.
"""
from __future__ import annotations

import random
import re

import pytest

from aetherweave.procedural import (
    Grammar,
    StateMachine,
    backstory,
    load_grammar,
    load_state_machine,
)
from aetherweave.procedural.grammars import _load_catalog

_PLACEHOLDER_RE = re.compile(r"\{[a-zA-Z_][a-zA-Z0-9_]*\}")


def test_same_seed_same_backstory():
    rng_a = random.Random(42)
    rng_b = random.Random(42)
    assert backstory("npc-1", rng=rng_a) == backstory("npc-1", rng=rng_b)


def test_same_seed_same_grammar_expansion():
    g = load_grammar()
    rng_a = random.Random(7)
    rng_b = random.Random(7)
    assert g.expand("early_life", rng_a) == g.expand("early_life", rng_b)


def test_state_machine_walk_deterministic():
    sm = load_state_machine()
    rng_a = random.Random(123)
    rng_b = random.Random(123)
    assert sm.walk(rng_a, 5) == sm.walk(rng_b, 5)


def test_expansion_resolves_all_placeholders():
    """No rendered output may contain unresolved {placeholder} tokens."""
    g = load_grammar()
    # Hit every key with several seeds — recursive expansion should
    # always bottom out on terminal candidates.
    keys = list(g.rules.keys())
    for seed in range(10):
        rng = random.Random(seed)
        for key in keys:
            out = g.expand(key, rng)
            assert not _PLACEHOLDER_RE.search(out), (
                f"unresolved placeholder in {key!r} seed={seed}: {out!r}"
            )


def test_backstory_non_empty_and_clean():
    for seed in range(20):
        rng = random.Random(seed)
        text = backstory(f"npc-{seed}", rng=rng)
        assert text, f"empty backstory at seed={seed}"
        assert not _PLACEHOLDER_RE.search(text), (
            f"unresolved placeholder at seed={seed}: {text!r}"
        )
        # Sanity — should end with a sentence terminator.
        assert text.endswith("."), f"missing terminator at seed={seed}: {text!r}"


def test_backstory_diversity_across_seeds():
    """20 distinct seeds should yield at least 10 distinct backstories.

    Guards against a regression where one candidate string dominates
    (e.g. weights collapse or RNG is reseeded inside the engine).
    """
    outputs = {
        backstory(f"npc-{seed}", rng=random.Random(seed))
        for seed in range(20)
    }
    assert len(outputs) >= 10, f"only {len(outputs)} unique outputs across 20 seeds"


def test_backstory_zero_depth_is_empty():
    assert backstory("npc-x", rng=random.Random(1), depth=0) == ""


def test_grammar_undefined_key_fails_closed():
    g = load_grammar()
    with pytest.raises(ValueError, match="undefined"):
        g.expand("definitely_not_a_real_key", random.Random(0))


def test_grammar_terminal_candidates_stop_recursion():
    """A grammar with only terminal candidates must return them verbatim."""
    g = Grammar(rules={"flat": ("hello world", "goodbye")})
    out = {g.expand("flat", random.Random(s)) for s in range(20)}
    assert out <= {"hello world", "goodbye"}


def test_grammar_cycle_fails_closed():
    """Self-referential rule must hit the depth cap and raise."""
    g = Grammar(rules={"loop": ("{loop}",)})
    with pytest.raises(ValueError, match="depth"):
        g.expand("loop", random.Random(0))


def test_grammar_recursive_expansion_works():
    g = Grammar(rules={
        "greeting": ("Hello {name}",),
        "name": ("Aiko",),
    })
    assert g.expand("greeting", random.Random(0)) == "Hello Aiko"


def test_state_machine_walk_zero_steps_empty():
    sm = load_state_machine()
    assert sm.walk(random.Random(0), 0) == []


def test_state_machine_walk_emits_grammar_keys():
    sm = load_state_machine()
    g = load_grammar()
    events = sm.walk(random.Random(99), 6)
    assert events, "walk should emit at least one event"
    for ev in events:
        assert ev in g.rules, f"state-machine emitted unknown grammar key {ev!r}"


def test_state_machine_terminal_state_stops_walk():
    # 'b' has no outgoing transitions — walk must stop early without crashing.
    sm = StateMachine(start="a", transitions={"a": (("b", "early_life"),)})
    events = sm.walk(random.Random(0), 10)
    assert events == ["early_life"]


def test_catalog_load_is_cached():
    """The lru_cache wrapper must return the same object on repeat calls."""
    a = _load_catalog()
    b = _load_catalog()
    assert a is b
