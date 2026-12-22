"""Procedural generation (names, backstories, event seeds, portraits, etc.)."""
from __future__ import annotations

from .grammars import Grammar, StateMachine, backstory, load_grammar, load_state_machine
from .names import GenderHint, random_name, random_surname

__all__ = [
    "GenderHint",
    "Grammar",
    "StateMachine",
    "backstory",
    "load_grammar",
    "load_state_machine",
    "random_name",
    "random_surname",
]