"""Pure simulation core (rules, engine, RNG). No LLM, fully deterministic given seed + actions.

Headless-core contract
----------------------
The simulation core is UI-free. Modules under
``aetherweave.{models, simulation, agents, persistence, llm, procedural,
utils}`` MUST NOT import ``textual.*`` or ``aetherweave.ui.*`` — the
boundary is enforced by the architecture test under
``tests/architecture/`` and verified by grep during audits.

The core emits two kinds of observables every tick:

* ``YearResult`` — the per-year summary returned by ``Director.run_year``.
* ``Event`` — individual story beats appended to ``WorldState.event_log``
  AND republished on ``Director.event_stream`` (see
  :mod:`aetherweave.simulation.event_stream`).

Frontends subscribe to ``Director.event_stream`` to receive every new
event in registration order without re-walking the log. The stream is
fire-and-forget: a subscriber's exception is swallowed locally and
never mutates ``WorldState`` or any RNG draw, so determinism is
preserved regardless of how many (or zero) subscribers are attached.
"""
from __future__ import annotations

from .challenges import (
    Challenge,
    apply_challenge,
    get_challenge,
    list_challenge_ids,
    load_challenge_catalog,
)
from .engine import (
    Director,
    continue_as_child,
    create_initial_world,
    default_agents,
    default_director,
    living_children_of_protagonist,
    run_years,
)
from .event_stream import EventStream

__all__ = [
    "Challenge",
    "Director",
    "EventStream",
    "apply_challenge",
    "continue_as_child",
    "create_initial_world",
    "default_agents",
    "default_director",
    "get_challenge",
    "list_challenge_ids",
    "living_children_of_protagonist",
    "load_challenge_catalog",
    "run_years",
]
