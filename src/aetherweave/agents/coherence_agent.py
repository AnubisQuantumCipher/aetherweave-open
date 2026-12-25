"""CoherenceAgent — enforces narrative coherence on top of LifeContext.

The agent is a pure projection of ``world._life_context`` (attached by
Director.run_year before the agent fan-out). It emits at most ONE event
per tick — the 'Year N of M behind bars' marker during an active
sentence — and applies the persistent state changes that incarceration
demands (zero income, cleared occupation).

Why this is gated on LifeContext rather than raw criminal_history: the
Director's suppression layer reads ``LifeContext.suppressed_agents`` to
silence CareerAgent, FinancesAgent, WeddingAgent, DatingAgent, and
TravelAgent during a sentence. CoherenceAgent and that suppression
share the same source of truth — both projections of the same
LifeContext — so narrative coherence stays state-continuous instead of
event-triggered.

Determinism: pure rules, no random draws. ``rng_factory('coherence')``
is still reserved so the agent satisfies the swarm's unique-category
contract from base.py.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState
from aetherweave.simulation.life_context import derive_life_context


class CoherenceAgent(AgentBase):
    """Project LifeContext onto the protagonist: emit a per-year prison
    marker, freeze the occupation, and zero income for the served year.
    """

    name = "coherence"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        # Reserve the rng category — pure rules, no draws.
        rng_factory("coherence")
        # Director attaches _life_context BEFORE the fan-out. Callers that
        # invoke the agent directly (unit tests, ad-hoc tools) won't have
        # one attached, so we derive on-demand from the same function the
        # Director uses — keeps a single source of truth.
        ctx = getattr(world, "_life_context", None)
        if ctx is None:
            ctx = derive_life_context(world)
        prot = world.protagonist()
        events: list[Event] = []

        # Mid-tick onset reconciliation. The Director attaches
        # ``_life_context`` at the TOP of the tick (before the fan-out), so
        # a status change that lands DURING the tick — most notably a
        # secret being exposed, which flips an old uncaught crime into a
        # fresh conviction dated to now — is invisible to the cached
        # context. canonical_summary, by contrast, always derives fresh,
        # so without reconciliation the structured occupation/income would
        # linger one tick behind the prose ("no current occupation" while
        # the field still holds a job). We derive fresh and honor
        # incarceration if EITHER view sees it — additive: never removes
        # enforcement the cached context already demanded, only catches the
        # mid-tick transition so the post-tick world is internally coherent.
        fresh = derive_life_context(world)
        if ctx.status != "incarcerated" and fresh.status == "incarcerated":
            ctx = fresh

        # Deceased: no events. The death event from a prior tick stands.
        if ctx.status == "deceased":
            return events
        # Free / retired / unemployed / hospitalized: nothing to enforce.
        if ctx.status != "incarcerated":
            return events

        # Active sentence — emit the marker citing the driving conviction.
        events.append(Event(
            year=year,
            category="chaos",
            title=f"Year {ctx.sentence_year_of_term} of {ctx.sentence_total_years} behind bars",
            description=(
                f"{prot.name} serves year {ctx.sentence_year_of_term} of a "
                f"{ctx.sentence_total_years}-year sentence for "
                f"{ctx.driving_cause}."
            ),
            tags=["authored", "prison", "in_custody", ctx.driving_cause or "unknown"],
            origin="agent:coherence",
            ripple_horizon=2,
            impacts={"stress_load": 0.15, "mental_stability": -3.0},
        ))

        # Persistent state: zero income (Director suppresses FinancesAgent
        # from recomputing it, so the zero sticks) and drop the job
        # (incarceration severs the employment relationship).
        if prot.career.current_occupation is not None:
            prot.career.current_occupation = None
        if getattr(prot, "finances", None) is not None:
            from aetherweave.simulation.annual_movements import mark
            pos = len(prot.finances._money_journal)
            prot.finances.set_cents("annual_income", 0)
            mark(world, prot.finances, pos, "income_clear")

        return events


__all__ = ["CoherenceAgent"]
