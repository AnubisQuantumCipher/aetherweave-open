"""
Minimal simulation engine + Director stub (Phase 1 vertical slice).

This is deliberately small and rules-only (NullLLM). It can advance a WorldState
year-by-year, apply simple player actions, call the pure rules we have, and produce
YearResult with basic narrative.

Later phases will expand this dramatically (full agent swarm, ripples, memory,
event curator, weaver, LLM wiring, family, etc.) while keeping the same call
signature and determinism guarantees for the core.
"""
from __future__ import annotations

import os
from aetherweave import authority
import random
import re
from threading import Lock
from typing import TYPE_CHECKING, Any, Callable

# Only import the protocol at module-top — concrete agents (BiologyAgent,
# CareerAgent) are imported lazily inside default_agents() to break a
# circular import: aetherweave.agents → biology.py → aetherweave.simulation
# (parent package load) → engine.py. The lazy import keeps the protocol
# usable for typing while deferring the concrete classes until the agent
# list is actually built.
from aetherweave.agents.base import LifeAgent

if TYPE_CHECKING:
    from aetherweave.agents.narrative_weaver import NarrativeWeaver
    from aetherweave.agents.storyteller import Storyteller
    from aetherweave.llm.client import LLMClient
from aetherweave.models import (
    ActionIntent,
    Character,
    Event,
    Relationship,
    TraitVector,
    WorldState,
    YearResult,
)
from aetherweave.procedural import random_name, random_surname
from aetherweave.simulation.event_stream import EventStream
from aetherweave.simulation.events import EventCurator, apply_event_impacts
from aetherweave.simulation.life_context import derive_life_context, specialist_event_allowed
from aetherweave.simulation.rules import (
    apply_aging_and_lifestyle,
    compute_performance_and_outcome,
    mortality_probability,
    resolve_cause,
)
from aetherweave.simulation.rules.inheritance import (
    DEFAULT_DYNASTIC_INHERITANCE_RATE,
    blend_traits,
    inherit_dynastic_wealth as inherit_dynastic_wealth,
    inherit_reputation,
)
from aetherweave.utils.rng import make_rng

RngFactory = Callable[[str], random.Random]

# Match the rules-parser cap so menu / scripted intents can't plant
# an unbounded description that bypasses the TUI's free-text path.
_MAX_DESCRIPTION_CHARS = 200
# Strip C0 / DEL / BiDi explicit overrides / BOM. Tab + LF survive so
# legit multi-line content (and the existing log format) keeps working.
_CONTROL_CHAR_RE = re.compile(
    r"[\x00-\x08\x0B-\x1F\x7F\u202A-\u202E\u2066-\u2069\uFEFF]"
)


def _is_agent_suppressed(world: WorldState, agent_name: str) -> bool:
    """True if LifeContext.suppressed_agents covers ``agent_name`` this tick.

    Returns False when no context has been attached yet (defensive — Director
    sets ``_life_context`` before fan-out, but bare Director() callers that
    skip the standard run_year may still invoke agents directly).
    """
    ctx = getattr(world, "_life_context", None)
    if ctx is None:
        return False
    return agent_name in ctx.suppressed_agents


def _education_focus_allowed(world: WorldState, year: int) -> bool:
    from aetherweave.agents.education_agent import education_focus_allowed
    return education_focus_allowed(world, year)


def core_rules_tick(
    ws: WorldState,
    year: int,
    action: ActionIntent | None,
    curator: EventCurator,
    rng_factory: RngFactory,
    skip_slices: set[str] | None = None,
    *, defer_mortality: bool = False,
) -> tuple[list[Event], bool, str | None]:
    """Default per-year tick: pure rules for health, career, world econ,
    social decay, and a single curator-picked event. Returns
    (events, death_occurred, cause_of_death).

    ``skip_slices`` names which inline chunks to skip because a Director-
    registered agent now owns that slice. Supported names:
      - ``'biology'``: skips the inline health tick (BiologyAgent owns it).
      - ``'career'``: skips the inline career chunk (CareerAgent owns it).
      - ``'social'``: skips the inline ``ws.graph.tick`` (SocialAgent owns it).
      - ``'curator'``: skips the inline curator-pick block (EventCuratorAgent
        owns it).
    When a slice is skipped here the corresponding agent MUST own the
    full responsibility for that domain — otherwise its effects vanish.
    """
    skip = skip_slices or set()
    prot = ws.protagonist()
    age = year - prot.birth_year

    rng_health = rng_factory("health")
    rng_career = rng_factory("career")
    rng_event = rng_factory("events")
    rng_social = rng_factory("social")

    # 1. Basic health tick (pure rules) — skipped if BiologyAgent is registered.
    if "biology" not in skip:
        lifestyle = 0.55 + (prot.traits.conscientiousness * 0.08)  # crude proxy
        # Support derived from the salient slice of the protagonist's edges.
        # Salience > 1.0 filters out fully-decayed/forgotten ties so a single
        # warm friend isn't drowned out by stale acquaintances.
        support = _protagonist_support(ws)
        new_health = apply_aging_and_lifestyle(prot.health, age, lifestyle, support, rng_health)
        prot.health = new_health
    else:
        # Still draw the health rng so downstream rng streams (events,
        # social) stay bit-identical to the un-skipped path; the agent
        # consumes the same draws on its own factory call.
        _ = rng_health

    # 2. Basic career tick — skipped if CareerAgent is registered.
    if "career" not in skip and not (ws.schema_version >= 2 and derive_life_context(ws).status in {"incarcerated", "hospitalized", "retired"}):
        if prot.career.current_occupation:
            skill_match = 0.6 + (prot.traits.conscientiousness * 0.1)
            disc = 0.5 + (prot.traits.conscientiousness * 0.12)
            net = 0.4
            perf, outcome = compute_performance_and_outcome(
                prot.career, ws.world_econ_mood, skill_match, disc, net, rng_career
            )
            prot.career.performance_score = perf
            if outcome == "promo_streak":
                prot.career.history.append({"year": year, "kind": "promo", "note": "solid performance"})
        else:
            # simple unemployed drift
            prot.career.human_capital = max(10.0, prot.career.human_capital - 0.8)
    else:
        _ = rng_career

    # 3. Very simple world econ walk — skipped if WorldAgent is registered.
    if "world" not in skip:
        ws.world_econ_mood = max(-0.9, min(0.9, ws.world_econ_mood + (rng_event.random() - 0.5) * 0.18))
    # Note: world's rng stream is 'world' (separate), not the events stream,
    # so we don't need to consume rng_event when skipping.

    # 3b. Relationship graph tick — decay neglected ties + occasional
    # spontaneous interactions. Runs after the rules and before events so
    # gossip-style impacts see a fresh edge state. Skipped when SocialAgent
    # is registered (it owns the graph tick + gossip propagation).
    if "social" not in skip:
        ws.graph.tick(year, rng_social)
    else:
        _ = rng_social

    # 4. Data-driven event — curator picks at most one (or None) per year,
    #    filtered by age/trait gates and weighted by base_weight + mood
    #    affinity. Impacts apply to health/career via apply_event_impacts.
    #    Skipped when EventCuratorAgent is registered — the agent emits the
    #    picked event into the Director's event-application loop instead.
    events: list[Event] = []
    if "curator" not in skip:
        picked = curator.pick(ws, age, rng_event)
        if picked is not None:
            apply_event_impacts(ws, picked)
            events.append(picked)
            ws.event_log.append(picked)
    else:
        _ = rng_event

    # 4b. Karma decay — piecewise drift toward 0 so deep karma sticks
    # (a serial criminal stays a serial criminal) while shallow karma
    # forgives quickly enough for ordinary slip-ups to fade. The
    # author_event tool contributes karma_delta on demand; this is the
    # slow forgetting layer below it.
    current_karma = getattr(prot, "karma", 0.0)
    if abs(current_karma) > 0.01:
        if abs(current_karma) > 30:
            # Deep karma sticks — decay only 0.5%/year so serial crimes accumulate
            prot.karma = current_karma * 0.995
        elif abs(current_karma) > 10:
            # Moderate karma erodes at 1.5%/year
            prot.karma = current_karma * 0.985
        else:
            # Shallow karma decays at the original 2%/year
            prot.karma = current_karma * 0.98
    # Defensive clamp — the Pydantic validator already enforces this on
    # assignment, but pinning it here makes the engine's mutation site
    # the single source of truth for the karma envelope.
    prot.karma = max(-100.0, min(100.0, prot.karma))

    # 5. Resolve the choice before narrating it. Report applied deltas only,
    # including clamps, so the story never claims a benefit the rules denied.
    if action:
        effects: list[str] = []
        contact_participants: list[str] = []
        contact_memories: list[tuple[str, str, float]] = []
        category = action.category.strip().lower()
        description = action.description.lower()
        if category == "career":
            capital = prot.career.human_capital
            stress = prot.health.stress_load
            prot.career.human_capital = min(120.0, capital + 1.0 * action.intensity)
            prot.health.stress_load = min(1.0, stress + 0.02 * action.intensity)
            effects.append(
                f"Career focus: career capital {prot.career.human_capital - capital:+.1f}, "
                f"stress {(prot.health.stress_load - stress) * 100:+.0f} points."
            )
            # Sustained job effort influences earned pay only when a real
            # adult occupation exists and prior performance is sufficient.
            # Work focus is not an automatic promotion or a cash transfer.
            occupation = prot.career.current_occupation
            if (age >= 18 and occupation is not None and occupation.income > 0
                    and prot.career.performance_score >= 0.60):
                old_income = occupation.income
                from aetherweave.agents.career import _SECTOR_BASELINE
                base_pay = _SECTOR_BASELINE.get(occupation.sector, (30.0, 0.0))[0]
                ceiling = base_pay * (3000.0 if prot.career.effective_income_unit() == "usd" else 3.0)
                prot.career.reprice_wage(round(min(old_income * (1.0 + 0.012 * action.intensity),
                                              max(old_income, ceiling)), 2))
                if old_income != occupation.income:
                    effects.append(f"Strong performance and extra work raised occupational pay by {(occupation.income / old_income - 1)*100:.1f}%.")

        elif category == "health":
            before = prot.health.stress_load
            vitality = prot.health.vitality
            mental = prot.health.mental_stability
            prot.health.stress_load = max(0.0, before - 0.07 * action.intensity)
            prot.health.vitality = min(100.0, vitality + 1.8 * action.intensity)
            prot.health.mental_stability = min(100.0, mental + 1.5 * action.intensity)
            effects.append(
                f"Health focus: vitality {prot.health.vitality-vitality:+.1f}, "
                f"mental stability {prot.health.mental_stability-mental:+.1f}, "
                f"stress {(prot.health.stress_load-before)*100:+.0f} points."
            )
        elif category in {"family", "social"}:
            from aetherweave.simulation.annual_choices import deepen_contacts
            if category == "family":
                before = prot.values_alignment.get("family", 0.5)
                prot.values_alignment["family"] = min(1.0, before + 0.06 * action.intensity)
                effects.append(f"Family priorities strengthened by {(prot.values_alignment['family']-before)*100:.0f} points.")
            contact_effects, contact_participants, contact_memories = deepen_contacts(ws, year, category, action.intensity, action.targets)
            effects.extend(contact_effects)
        elif category == "education_study" and _education_focus_allowed(ws, year):
            before = prot.health.stress_load
            prot.health.stress_load = min(1.0, before + 0.03 * action.intensity)
            effects.append(f"Study focus: stress {(prot.health.stress_load-before)*100:+.1f} points; actual attendance and pay are resolved by the education and finance systems.")
        elif category == "education_work" and _education_focus_allowed(ws, year):
            effects.append("Choose not to attend higher education this year; no job or earnings are guaranteed.")
        elif category == "financial_focus" and age >= 18 and derive_life_context(ws).status in {"free", "unemployed", "retired"}:
            before = prot.health.stress_load
            prot.health.stress_load = min(1.0, before + 0.015 * action.intensity)
            effects.append(f"Budget focus: reduce discretionary spending; additional stress {(prot.health.stress_load-before)*100:+.1f} points.")
        if ("risk" in category or "bold" in description) and (
                ws.schema_version < 2 or derive_life_context(ws).status not in {"incarcerated", "hospitalized"}):
            if rng_event.random() > 0.6:
                before = prot.career.human_capital
                prot.career.human_capital = min(120.0, before + 4.0)
                effects.append(f"The risk paid off: career capital {prot.career.human_capital - before:+.1f}.")
            else:
                before = prot.health.stress_load
                prot.health.stress_load = min(1.0, before + 0.18)
                effects.append(f"The risk added pressure: stress {(prot.health.stress_load - before) * 100:+.0f} points.")
        decision_event = _decision_event_from_action(year, action, effects)
        if decision_event is not None:
            decision_event = decision_event.model_copy(update={
                "actor_id": prot.id,
                "involved": contact_participants if category in {"family","social"} else list(action.targets),
            })
            idx = len(ws.event_log)
            events.append(decision_event)
            ws.event_log.append(decision_event)
            if contact_memories:
                from aetherweave.models import Memory
                for target, summary, change in contact_memories:
                    ws.characters[target].memories.append(Memory(
                        year=year, text=summary, valence=max(-1., min(1., change/8.)),
                        tags=["annual_contact", f"event_index:{idx}"], salience=1.5, involved=[prot.id,target],
                    ))

    # Historical v1 replays retain mortality before specialist execution.
    # V2 resolves mortality after the lived year's specialists, from the
    # final observed health and independent mortality stream.
    if ws.schema_version >= 2 and defer_mortality:
        return events, False, None
    death, cause, death_event = _mortality_event(ws, year, rng_factory("mortality") if ws.schema_version >= 2 else rng_health)
    if death_event is not None:
        events.append(death_event)
        ws.event_log.append(death_event)
    return events, death, cause


def _mortality_event(ws: WorldState, year: int, rng: random.Random) -> tuple[bool, str | None, Event | None]:
    prot = ws.protagonist()
    age = year - prot.birth_year
    p_death = mortality_probability(
        age, prot.health,
        wealth_proxy=0.5 if age < 18 else max(0.0, min(1.0, 0.5 + prot.finances.net_worth / 200_000.0)),
        karma=getattr(prot, "karma", 0.0),
    )
    if rng.random() >= p_death and age <= 105:
        return False, None, None
    cause = resolve_cause(prot.health, age)
    event = Event(year=year, category="health", title=f"Death by {cause}",
                  description=f"Cause: {cause}.", involved=[prot.id],
                  impacts={"vitality": -prot.health.vitality if ws.schema_version >= 2 else -100}, origin="rule:engine",
                  **({"tags": ["death", "terminal_year"]} if ws.schema_version >= 2 else {}))
    return True, cause, event



class TurnAbortedError(ValueError):
    """A failed simulation turn did not commit; rebuild from the last world."""


def commit_staged_world(world: WorldState, staged: WorldState, *, action: str, heir: str | None = None) -> None:
    """Replace the model's state only after all simulation work succeeds.

    The WorldState object remains the authoritative root held by clients.
    References to nested objects are snapshots and must be reacquired.
    This is an in-process commit; persistence adapters own their own CAS.
    """
    from aetherweave.models import money
    if money.historical_replay():
        if not (authority.PROFILE == "python-v1" and world.schema_version == 1
                and world._historical_money_replay and world._local_save_token is None
                and staged._historical_replay_advanced):
            raise ValueError("Historical replay not authorized for this commit")
    else:
        for char in staged.characters.values():
            char.finances.canonicalize()
            char.career.canonicalize_wage()
        money.verify_transition(world, staged)
    authority.world(world, staged, action, heir=heir)
    from aetherweave.simulation.shared_ambitions import verify_goal_transition
    verify_goal_transition(world, staged, action)
    from aetherweave.simulation.relationship_journey import verify_journey_transition
    verify_journey_transition(world, staged, action)
    # The local Director and succession sink must uphold the same contract
    # prefix and household checks as the conversational and hosted sinks.
    from aetherweave.simulation.life_actions import verify_transition as verify_actions
    if any(e.origin in {"rule:everyday_agency","rule:shared_journeys"} for e in staged.event_log):
        verify_actions(world,staged,action,{})
    from aetherweave.simulation.lifecycle_contract import verify_lifecycle_transition
    verify_lifecycle_transition(world, staged, action)
    from aetherweave.simulation.npc_agency import verify_agency_transition
    verify_agency_transition(world, staged, action)
    if action in authority.YEAR_ACTIONS and world._local_save_token is not None:
        previous = world._local_year_span
        start = previous[0] if previous and previous[1] == world.current_year else world.current_year
        staged._local_year_span = (start, staged.current_year)
    authority.seal(staged)
    object.__setattr__(world, "__dict__", staged.__dict__)
    object.__setattr__(world, "__pydantic_fields_set__", staged.__pydantic_fields_set__)
    object.__setattr__(world, "__pydantic_extra__", staged.__pydantic_extra__)
    object.__setattr__(world, "__pydantic_private__", staged.__pydantic_private__)


class Director:
    """Orchestrator. Holds the world, the event curator, and a registry of
    agents that contribute to each year's tick. Backward-compatible: a
    Director with no registered agents still produces a full year via
    `core_rules_tick`.

    Optionally holds a ``NarrativeWeaver`` for narration. When a weaver
    is present, the Director now calls ``narrate_with_llm`` by default —
    it internally routes to ``templated_narrate`` whenever ``self.llm``
    is ``None`` or a ``NullLLM`` (and on any exception), so determinism
    + offline mode are unchanged. Wiring a real client via
    ``default_director(world)`` automatically activates LLM prose.
    When no weaver is supplied the Director falls back to the original
    f-string narrative so legacy callers (and the integration tests
    that exercise the bare path) keep their existing output shape.
    """

    def __init__(
        self,
        world: WorldState,
        curator: EventCurator | None = None,
        agents: list[LifeAgent] | None = None,
        weaver: "NarrativeWeaver | None" = None,
        event_stream: EventStream | None = None,
        storyteller: "Storyteller | None" = None,
        llm: "LLMClient | None" = None,
    ) -> None:
        self.world = world
        # Curator is shared across years; the catalog itself is lru_cached.
        self.curator = curator or EventCurator()
        self.agents: list[LifeAgent] = list(agents) if agents else []
        self.weaver = weaver
        # Optional narrator backend. NullLLM / None both keep the
        # rules-fallback path inside narrate_with_llm active.
        self.llm: "LLMClient | None" = llm
        # Headless pub/sub for frontends. Every Event appended to
        # ws.event_log during a tick is also published here so a TUI /
        # CLI / web subscriber doesn't need to re-walk the log.
        self.event_stream = event_stream or EventStream()
        # Optional pacing director. When set, run_year asks it for a
        # bias dict before agent fan-out and stashes the result on
        # ``world.storyteller_bias`` for EventCuratorAgent (and any
        # future bias-aware agent) to consume within the same tick.
        self.storyteller = storyteller
        self._turn_lock = Lock()
        self._turn_aborted = False

    def register(self, agent: LifeAgent) -> None:
        """Append an agent to the registration order. Duplicates allowed —
        the caller owns dedup if it matters."""
        self.agents.append(agent)

    def unregister(self, agent: LifeAgent) -> None:
        """Remove the first matching agent. No-op if not registered."""
        try:
            self.agents.remove(agent)
        except ValueError:
            return

    def run_year(self, action: ActionIntent | None = None) -> YearResult:
        """Stage a complete year, validate the boundary, then commit once.

        Any failed agent, rule, or narrative/settlement step leaves the
        original world untouched and publishes no events. A failed Director
        is unusable: its agent-local caches might have changed; reconstruct
        it from the last committed world before an explicitly chosen retry.
        """
        if not self._turn_lock.acquire(blocking=False):
            raise TurnAbortedError("Another simulation turn is in progress.")
        from aetherweave.models import money
        historical = (self.world.schema_version == 1 and self.world._historical_money_replay
                      and self.world._local_save_token is None and authority.PROFILE == "python-v1")
        replay_token = money._historical_replay.set(historical)
        try:
            if self._turn_aborted:
                raise TurnAbortedError("Prior turn failed; rebuild the Director from the committed world.")
            original = self.world
            if original.protagonist().death_year is not None:
                raise RuntimeError(
                    f"cannot advance: protagonist {original.protagonist_id} already died"
                )
            staged = original.model_copy(deep=True)
            try:
                if not historical:
                    for char in staged.characters.values():
                        char.finances.canonicalize()
                        char.career.canonicalize_wage()
                from aetherweave.simulation.life_paths import snapshot, record
                before = snapshot(original) if action is not None else None
                result = self._simulate_year(staged, action)
                if historical:
                    staged._historical_replay_advanced = True
                if before is not None:
                    record(staged, result.year, len(original.event_log), before)
                if (
                    result.year != original.current_year
                    or staged.current_year != original.current_year + 1
                    or staged.seed != original.seed
                    or staged.protagonist_id != original.protagonist_id
                    or staged.event_log[:len(original.event_log)] != original.event_log
                ):
                    raise TurnAbortedError("Simulation produced an invalid year or altered history.")
                # Validate the complete serializable candidate, including
                # in-place changes to nested containers that bypass setters.
                WorldState.model_validate_json(staged.model_dump_json())
                result = result.model_copy(deep=True)
            except Exception as exc:
                self._turn_aborted = True
                if isinstance(exc, TurnAbortedError):
                    raise
                raise TurnAbortedError(
                    f"Year {original.current_year} aborted; no simulation changes committed."
                ) from exc
            # Preserve the authoritative root for TUI / MCP callers. No
            # callbacks or publication occur until the complete state exists.
            new_events = staged.event_log[len(original.event_log):]
            try:
                commit_staged_world(original, staged, action="play_one_year")
            except Exception as exc:
                self._turn_aborted = True
                raise TurnAbortedError("Annual commit refused") from exc
            for event in new_events:
                self.event_stream.publish(event.model_copy(deep=True))
            return result
        finally:
            money._historical_replay.reset(replay_token)
            self._turn_lock.release()

    def _simulate_year(self, ws: WorldState, action: ActionIntent | None) -> YearResult:
        year = ws.current_year
        prot = ws.protagonist()
        if prot.death_year is not None:
            raise RuntimeError(
                f"cannot advance: protagonist {prot.id} already died in {prot.death_year}"
            )
        age = year - prot.birth_year

        # Derive LifeContext FIRST — every downstream agent gates on this.
        # Transient (rebuilt each tick); not persisted in the model schema.
        ws._life_context = derive_life_context(ws)
        corrected = ws.schema_version >= 2
        if corrected and action is not None and ws._life_context.status in {"incarcerated", "hospitalized"}:
            if action.category.strip().lower() not in {"health", "family", "recovery"}:
                raise TurnAbortedError("This life is currently restricted to health, recovery, or family time.")
        # Transient intent is valid for this one tick only. Durable enrollment
        # and measured decisions live in the canonical model/event history.
        ws._annual_focus = action.category.strip().lower() if action is not None else ""
        ws._adult_study_attended = False
        ws._annual_wage_basis = None
        from .annual_movements import Trace, mark
        ws._annual_trace = Trace(ws.protagonist_id, year, len(prot.finances._money_journal)) if corrected else None

        # rng_factory closes over (seed, year) so agents only pass category.
        def rng_factory(category: str) -> random.Random:
            return make_rng(ws.seed, year, category)  # type: ignore[arg-type]

        # Storyteller pacing pass — assesses tension and stashes a bias
        # dict on the world so EventCuratorAgent (and any future
        # bias-aware agent) can read it within the same tick. Pure: the
        # storyteller never mutates the world directly.
        if self.storyteller is not None:
            # RandyRandom binds the rng_factory before assess_tension so
            # its uniform draws derive from rng_factory("storyteller").
            set_factory = getattr(self.storyteller, "set_rng_factory", None)
            if callable(set_factory):
                set_factory(rng_factory)
            ws.storyteller_bias = self.storyteller.assess_tension(ws, year)
        else:
            ws.storyteller_bias = {}

        # Which inline slices to skip — driven by registered agent names.
        # Each known slice maps 1:1 to an agent.name so the lookup stays
        # readable and adding a new owned slice is a one-line change.
        # MemoryAgent does NOT own an inline slice (it's purely additive),
        # so it never appears in this set.
        owned_slices = {"biology", "career", "social", "curator", "world"}
        skip_slices = {a.name for a in self.agents if a.name in owned_slices}

        # 1. Core rules tick — Phase 1 default body. Agents own each slice
        #    listed in skip_slices; the rest of the chunks (events,
        #    social, world econ, mortality) still run inline.
        events, death, cause = core_rules_tick(
            ws, year, action, self.curator, rng_factory, skip_slices=skip_slices, defer_mortality=corrected
        )
        # 2. Registered agents contribute additional events in registration
        #    order. Impacts are applied uniformly via apply_event_impacts so
        #    agent-emitted events feed the same health/career delta path as
        #    curator events. Events are also appended to the world log.
        deferred_memory = []
        for agent in self.agents:
            if corrected:
                # Re-evaluate actual status after prior specialists mutate the
                # world. Memory is a terminal-year archival phase, not a
                # living-world action, so it runs after mortality.
                ws._life_context = derive_life_context(ws)
                if agent.name == "memory":
                    deferred_memory.append(agent)
                    continue
            # LifeContext suppression gate — incarcerated/deceased lives
            # silence the agents that would otherwise narrate as if the
            # protagonist were free (career promos, weddings, travel, ...).
            if _is_agent_suppressed(ws, agent.name):
                continue
            try:
                extra = agent.tick(ws, year, rng_factory)
            except Exception as exc:
                raise TurnAbortedError(
                    f"Year {year} aborted during agent {agent.name}; no simulation changes committed."
                ) from exc
            if not isinstance(extra, list) or any(not isinstance(ev, Event) for ev in extra):
                raise TurnAbortedError(f"Agent {agent.name} returned invalid events; no changes committed.")
            # SSOT category gate — even if an agent runs (not in
            # suppressed_agents), drop any event whose category isn't in
            # the LifeContext's allowed set. This only filters events;
            # agents that also mutate state need a pre-tick gate when their
            # category is forbidden (e.g., FamilyAgent). The CoherenceAgent
            # itself is exempt because it's the source of the prison
            # narration.
            ctx = getattr(ws, "_life_context", None)
            # V2 specialist capabilities gate before mutation and preserve
            # context-specific earned/reflective evidence. Unexpected
            # forbidden events abort the whole candidate, never discard the
            # event while retaining the specialist's private mutation.
            if ctx is not None and agent.name != "coherence":
                if corrected:
                    if any(not specialist_event_allowed(ctx, agent.name, ev) for ev in extra):
                        raise TurnAbortedError(
                            f"Agent {agent.name} emitted an unavailable event in {ctx.status}; no changes committed."
                        )
                else:
                    allowed = ctx.allowed_event_categories
                    extra = [ev for ev in extra if ev.category in allowed] if allowed else []
            for ev in extra:
                apply_event_impacts(ws, ev)
                events.append(ev)
                ws.event_log.append(ev)

        if corrected:
            death, cause, terminal = _mortality_event(ws, year, rng_factory("mortality"))
            if terminal is not None:
                prot.death_year = year
                prot.health.vitality = 0.0
                prot.career.current_occupation = None
                pos = len(prot.finances._money_journal)
                prot.finances.set_cents("annual_income", 0)
                mark(ws, prot.finances, pos, "income_clear")
                events.append(terminal)
                ws.event_log.append(terminal)
            final_ctx = derive_life_context(ws)
            if final_ctx.income_must_be_zero:
                pos = len(prot.finances._money_journal)
                prot.finances.set_cents("annual_income", 0)
                mark(ws, prot.finances, pos, "income_clear")
            if final_ctx.status == "incarcerated":
                prot.career.current_occupation = None
            ws._life_context = final_ctx
            # A bounded shared ambition is settled inside the same annual
            # staged commit, using this year's actual post-specialist balances.
            # Terminal life/participant status wins over prospective budgets.
            if ws.shared_ambition is not None:
                from aetherweave.simulation import shared_ambitions as ambition
                from aetherweave.simulation.participant_budget import quote, advance_participant_budget
                start = len(ws.event_log)
                terms = ws.shared_ambition.current_terms
                affected = {terms.protagonist_id, terms.participant_id}
                cause_index = next((i for i in range(len(ws.event_log)-1, -1, -1)
                    if ws.event_log[i].year == year and "death" in ws.event_log[i].tags
                    and affected.intersection(ws.event_log[i].involved)), None)
                goal = ambition.close_invalid(ws, cause_id=cause_index)
                if goal is not None and goal.status == "active":
                    budget = quote(ws, terms.participant_id, reserve_cents=terms.participant_reserve_cents)
                    if not budget.known:
                        ambition.close_unavailable(ws, completed_year=year, reason=budget.reason)
                    else:
                        # The first budget follows the actual later of both
                        # exact-term consent events; no retrospective backfill.
                        first = max(ws.event_log[c.event_index].year for c in goal.terms_history[-1].consents)
                        begun = first if goal.last_budget_year is None else goal.measurements[0].year
                        receipt = advance_participant_budget(ws, terms.participant_id,
                            completed_year=year, started_year=begun,
                            last_budget_year=goal.last_budget_year,
                            reserve_cents=terms.participant_reserve_cents)
                        budget_index = len(ws.event_log)
                        ws.event_log.append(receipt.event)
                        ambition.settle_year(ws, completed_year=year, budget_event_index=budget_index)
                elif goal is not None and goal.status in {"countered", "proposed"}:
                    ambition.settle_year(ws, completed_year=year)
                events.extend(ws.event_log[start:])
                ambition.validate_world(ws)
            from aetherweave.simulation.living_relationships import settle_promises
            events.extend(settle_promises(ws, completed_year=year))
            # Explicit relationship journeys retain their own causal close.
            # Death or actual recorded severe conflict can end a journey;
            # no annual agent may silently create commitment.
            if ws.relationship_journey is not None:
                from aetherweave.simulation import relationship_journey as journey
                j = ws.relationship_journey
                affected = {j.protagonist_id, j.participant_id}
                cause_index = next((i for i in range(len(ws.event_log)-1, -1, -1)
                    if ws.event_log[i].year == year and "death" in ws.event_log[i].tags
                    and affected.intersection(ws.event_log[i].involved)), None)
                closure = journey.close_invalid(ws, cause_id=cause_index)
                if closure is not None:
                    events.append(closure)
                journey.validate_world(ws)
            from aetherweave.simulation.life_extensions import settle as settle_family
            events.extend(settle_family(ws, year))
            from aetherweave.simulation.npc_agency import advance_year as advance_npc_agency
            events.extend(advance_npc_agency(ws, completed_year=year))
            # Memory stores recorded facts even for terminal years. No
            # ordinary specialist is invoked after the death record.
            for agent in deferred_memory:
                archival = agent.tick(ws, year, rng_factory)
                if archival != []:
                    raise TurnAbortedError("A memory archival agent emitted unexpected living events.")

        # 3. Narrative — weaver if available, else Phase 1 f-string fallback
        #    for callers that build a bare Director without a weaver.
        #    Default: call ``narrate_with_llm``, which routes back to
        #    ``templated_narrate`` when ``self.llm`` is None / NullLLM /
        #    raises — so determinism + offline mode keep working while a
        #    real client lights up LLM prose with zero extra wiring.
        if corrected:
            # Select the canonical template beat on every corrected annual
            # commit, even with an optional LLM or no narrative weaver. The
            # receipt belongs to the staged life, not to a presentation call.
            from aetherweave.agents.inner_voice import record_annual_voice
            record_annual_voice(ws,year)
        if self.weaver is not None:
            narrative = self.weaver.narrate_with_llm(
                world=ws,
                year=year,
                events=events,
                action=action,
                llm=getattr(self, "llm", None),
                memory_agent=next(
                    (a for a in self.agents if a.name == "memory"),
                    None,
                ),
            )
        else:
            narrative = f"Year {year}. You are {age}. Vitality {prot.health.vitality:.0f}. "
            if events:
                narrative += events[0].description + " "
            if action:
                narrative += f"You chose: {action.description[:60]}."

        if corrected and death:
            narrative = narrative.strip() + f" At the end of {year}, {prot.name}'s life ended at age {age} ({cause})."

        # 4. Advance year
        ws.current_year = authority.local(year, annual=True)

        deltas: dict[str, Any] = {"vitality": round(prot.health.vitality, 1)}
        if cause is not None:
            deltas["cause_of_death"] = cause

        result = YearResult(
            year=year,
            narrative=narrative.strip(),
            events=events,
            deltas=deltas,
            death_occurred=death,
        )
        if death:
            prot.death_year = year
            # SSOT contract — canonical_summary reads career.current_occupation
            # and the deceased branch claims "no current occupation". The state
            # must back that claim; clearing here keeps invariant 4 honest.
            prot.career.current_occupation = None
            # Deceased LifeContext declares income_must_be_zero=True; the
            # CoherenceAgent enforces it for incarceration but never runs
            # again after death, so the death path must zero it here or
            # the persisted state shows a dead protagonist still drawing
            # a salary (invariant 11).
            if prot.finances is not None:
                prot.finances.set_cents("annual_income", 0)
        from aetherweave.simulation.living_relationships import settle_promises
        settled = settle_promises(ws) if not corrected else []
        if settled:
            result.events.extend(settled)
            result.narrative += " " + " ".join(e.description for e in settled)
        if corrected:
            # Close the collector before another action can use this world.
            ws._annual_trace.stop = len(ws.protagonist().finances._money_journal)
        return result


def _protagonist_support(ws: WorldState) -> float:
    """Mean of (affection/100 * 0.6 + trust/100 * 0.4) over salient edges
    touching the protagonist. Clamped to [0.0, 1.0]. Salience > 1.0 filters
    decayed/forgotten ties so they don't dilute the signal.
    """
    pid = ws.protagonist_id
    scores: list[float] = []
    for (a, b), rel in ws.graph.edges.items():
        if rel.salience <= 1.0:
            continue
        if a != pid and b != pid:
            continue
        aff = max(0.0, rel.affection) / 100.0
        tr = max(0.0, rel.trust) / 100.0
        scores.append(aff * 0.6 + tr * 0.4)
    if not scores:
        return 0.0
    return max(0.0, min(1.0, sum(scores) / len(scores)))


def _decision_event_from_action(
    year: int, action: ActionIntent, effects: list[str] | None = None,
) -> Event | None:
    """Record the player's chosen intent as durable, neutral story state."""
    sanitized = _CONTROL_CHAR_RE.sub("", action.description).strip()
    description = sanitized[:_MAX_DESCRIPTION_CHARS]
    if not description:
        return None
    category = action.category.strip().lower() or "custom"
    # Collapse the "decision" shadow — the event's own category is
    # already "decision", so a player-supplied category of the same
    # name otherwise produces a redundant tag and a "Decision decision"
    # title.
    if category == "decision":
        category = "custom"
    if effects:
        description += "\n" + " ".join(effects)
    tags = ["player_action", category]
    if action.intensity >= 1.4:
        tags.append("high_intensity")
    elif action.intensity <= 0.8:
        tags.append("low_intensity")
    title = (
        "Custom action"
        if category == "custom"
        else f"{category.replace('_', ' ').title()} decision"
    )
    return Event(
        year=year,
        category="decision",
        title=title,
        description=description,
        involved=list(action.targets),
        tags=tags,
        ripple_horizon=0, origin="rule:engine",
    )


def _seed_initial_social_circle(ws: WorldState, rng: random.Random) -> None:
    """Generate parents, 0-2 siblings, and 2-3 childhood friends, and wire
    bidirectional edges to the protagonist with warm starting stats.
    """
    prot = ws.protagonist()
    family_surname = prot.name.rsplit(" ", 1)[-1] if " " in prot.name else random_surname(rng)

    def add(char: Character) -> None:
        ws.characters[char.id] = char
        # Bidirectional warm edge. Affection/trust ranges per spec.
        for src, dst in ((prot.id, char.id), (char.id, prot.id)):
            ws.graph.upsert(Relationship(
                from_id=src,
                to_id=dst,
                affection=rng.uniform(35.0, 75.0),
                trust=rng.uniform(50.0, 85.0),
                last_interact_year=ws.current_year,
                salience=rng.uniform(1.5, 3.0),
            ))

    # Father: 22-38 years older
    father = Character(
        id=f"father_of_{prot.id}",
        name=f"{random_name(rng, 'm')} {family_surname}",
        birth_year=prot.birth_year - rng.randint(22, 38),
        traits=TraitVector(
            openness=rng.uniform(-0.6, 0.9),
            conscientiousness=rng.uniform(-0.2, 1.2),
            risk_tolerance=rng.uniform(-0.8, 0.8),
        ),
    )
    add(father)

    # Mother: 20-36 years older
    mother = Character(
        id=f"mother_of_{prot.id}",
        name=f"{random_name(rng, 'f')} {family_surname}",
        birth_year=prot.birth_year - rng.randint(20, 36),
        traits=TraitVector(
            openness=rng.uniform(-0.4, 1.0),
            conscientiousness=rng.uniform(-0.2, 1.3),
            risk_tolerance=rng.uniform(-0.9, 0.7),
        ),
    )
    add(mother)

    # 0-2 siblings, mixed older/younger
    n_siblings = rng.randint(0, 2)
    for i in range(n_siblings):
        offset = rng.choice([-4, -2, 2, 3, 5])
        sib_gender: str = rng.choice(["m", "f"])
        sib = Character(
            id=f"sibling_{i}_of_{prot.id}",
            name=f"{random_name(rng, sib_gender)} {family_surname}",
            birth_year=prot.birth_year + offset,
            traits=TraitVector(
                openness=rng.uniform(-0.7, 1.0),
                conscientiousness=rng.uniform(-0.4, 1.2),
                risk_tolerance=rng.uniform(-1.0, 1.0),
            ),
        )
        add(sib)

    # 2-3 childhood friends, same cohort +/- 2 years, distinct surnames
    n_friends = rng.randint(2, 3)
    for i in range(n_friends):
        f_gender: str = rng.choice(["m", "f"])
        friend = Character(
            id=f"friend_{i}_of_{prot.id}",
            name=f"{random_name(rng, f_gender)} {random_surname(rng)}",
            birth_year=prot.birth_year + rng.randint(-2, 2),
            traits=TraitVector(
                openness=rng.uniform(-0.5, 1.1),
                conscientiousness=rng.uniform(-0.5, 1.1),
                risk_tolerance=rng.uniform(-1.0, 1.0),
            ),
        )
        add(friend)


def create_initial_world(seed: int, name: str | None = None, *, ruleset_version: int = 2, canonical_money: bool = False) -> WorldState:
    """Bootstrap a brand new life with protagonist + seeded social circle,
    on top of a pre-simulated world history (named figures, civilizational
    events, three-generation ancestry). The grandparents' traits blend
    lightly into the protagonist (heritability) and notable lineage seeds a
    small starting social-reputation edge — so the past mechanically shapes
    who you are, not just the flavor text.
    """
    from aetherweave.simulation.prehistory import (
        apply_ancestral_heritability,
        generate_prehistory,
    )

    if type(ruleset_version) is not int or ruleset_version not in (1, 2):
        raise ValueError("Unsupported simulation ruleset version.")
    rng = random.Random(seed)
    prot_id = f"prot_{seed}"
    name = name or "Alex Rivera"
    birth_year = 1995

    prot = Character(
        id=prot_id,
        name=name,
        birth_year=birth_year,  # start ~age 0-5 for demo; real starts at birth
        is_protagonist=True,
        traits=TraitVector(
            openness=rng.uniform(-0.8, 1.1),
            conscientiousness=rng.uniform(-0.4, 1.3),
            risk_tolerance=rng.uniform(-1.0, 1.0),
        ),
    )

    # Pre-simulate the world's past, then let the ancestry shape the
    # protagonist. Generated BEFORE the social circle so the heritability
    # nudge lands on the protagonist's final trait vector.
    history = generate_prehistory(seed, birth_year)
    apply_ancestral_heritability(prot.traits, history)
    # Notable lineage opens a small head start in social standing (the
    # family name still means something). Bounded + tiny.
    if history.lineage_notability > 0.0:
        prot.reputation.social = max(
            -1.0, min(1.0, prot.reputation.social + 0.1 * history.lineage_notability)
        )

    ws = WorldState(
        seed=seed,
        current_year=2000,
        protagonist_id=prot_id,
        characters={prot_id: prot},
        world_history=history,
        schema_version=ruleset_version,
    )
    # Dedicated social-seed RNG: keeps the protagonist trait roll bit-stable
    # if we later change family generation logic.
    _seed_initial_social_circle(ws, random.Random(seed ^ 0x50C1A1))
    ws._historical_money_replay = (ruleset_version == 1 and not canonical_money
                                   and authority.PROFILE == "python-v1")
    if canonical_money:
        from aetherweave.models.money import migrate_world, verify_transition
        migrate_world(ws)
        verify_transition(None, ws)
    authority.seal(ws)
    return ws


def default_agents() -> list[LifeAgent]:
    """Default agent set wired into the user-facing entry points.

    Order is meaningful and load-bearing:
      1. WorldAgent — owns world_econ_mood walk + macro events. First so
         every downstream agent that reads ``world_econ_mood`` (career
         performance, event affinity) sees the freshly-updated value
         this tick.
      2. BiologyAgent — health tick + chronic draws + salient-NPC
         health drift.
      3. CareerAgent — performance + promo/fire/pivot, plus silent
         performance drift for salient adult NPCs.
      4. SocialAgent — graph tick + new-tie + gossip + romantic seed.
         Runs after biology/career so career events emitted this tick
         are visible in ``ws.event_log`` for gossip propagation.
      5. FamilyAgent — partner formation, marriage, children, parent
         aging, inheritance. Runs after SocialAgent so a fresh
         romantic edge from the same tick is visible.
      6. StressAgent — trait-congruence stress economy + mental break.
         Runs after biology/career/social/family so it sees the events
         those agents emitted this tick, and BEFORE EventCuratorAgent
         so a mental-break event lands in time for curator consideration
         and downstream ripple/memory layers.
      7. EventCuratorAgent — catalog-driven curated event. Runs after
         the structural agents so a curated event reflects the freshly
         updated world state.
      8. ConsequenceAgent — ripple lifecycle + reputation drift. Runs
         after structural + curator so it sees every event the prior
         agents emitted this tick (Director appends them to event_log
         as they arrive).
      9. CoherenceAgent — enforces in-prison status. Runs IMMEDIATELY
         after ConsequenceAgent so it sees this tick's freshly-emitted
         arrest event, and BEFORE MemoryAgent so the 'Year N of M
         behind bars' event lands in the autobiographical memory layer.
         Zeroes income + drops current_occupation while the sentence
         is active.
     10. MemoryAgent — hierarchical autobiographical memory. MUST run
         LAST so the year's complete event picture (including ripples
         + consequence-driven adjustments + coherence-enforced prison
         years) is what gets summarised into the protagonist's memory
         layers.

    Keep this list small and intentional — Director still accepts an
    explicit ``agents=`` override.

    Imports happen here (not at module top) to avoid the package-load
    cycle between aetherweave.agents and aetherweave.simulation.

    Phase-5 additions are slotted by responsibility:
      - structural-school + finances run with the career block
      - state-shaped (hobbies/skills/pets/religion/travel) run mid
      - reactive (fame/substance/therapy/screening/mentor/news/aspirations/
        crime/pandemic) run before curator
      - cascading event followups (grief) MUST run after curator + family
        so they see fresh deaths/marriages emitted this tick
      - ConsequenceAgent + MemoryAgent stay at their existing late slots

    Phase-B additions are slotted by causal dependency:
      - HobbiesAgent after SkillLadderAgent (state-shaped, mid-tick).
      - DatingAgent + CareerCatalogExpansionAgent after FamilyAgent so the
        light romance layer sees fresh partner edges and the catalog docks
        alongside the career block.
      - CulturalEventAgent + VolunteerAgent after MentorAgent so they sit
        with the other reactive social bumps before the curator.
      - WeddingAgent + FuneralAgent + ChildrenGrowthAgent after GriefAgent
        and BEFORE ConsequenceAgent so ritual + milestone events see this
        tick's marriages/deaths AND still feed ripples through consequence.
      - AchievementNotifierAgent runs LAST (after MemoryAgent) so the
        ribbon predicate sees the year's complete picture before firing.
    """
    from aetherweave.agents import (
        AchievementNotifierAgent,
        AspirationsAgent,
        BiologyAgent,
        CareerAgent,
        CareerCatalogExpansionAgent,
        ChildrenGrowthAgent,
        ClockAgent,
        CoherenceAgent,
        ConsequenceAgent,
        CopingCascadeAgent,
        CrimeAgent,
        CulturalEventAgent,
        DatingAgent,
        EducationAgent,
        EmotionAgent,
        EventCuratorAgent,
        FameAgent,
        FamilyAgent,
        FinancesAgent,
        FogOfSelfAgent,
        FuneralAgent,
        GriefAgent,
        HabituationAgent,
        HealthScreeningAgent,
        InnerVoiceAgent,
        HobbiesAgent,
        MemoryAgent,
        MentorAgent,
        NewsAgent,
        NpcBackgroundAgent,
        NpcCognitionAgent,
        PandemicAgent,
        PetsAgent,
        ReligionAgent,
        SecretsAgent,
        SkillLadderAgent,
        SocialAgent,
        StressAgent,
        SubstanceAgent,
        TherapyAgent,
        TravelAgent,
        VolunteerAgent,
        WeddingAgent,
        WorldAgent,
    )
    return [
        WorldAgent(),
        BiologyAgent(),
        # ClockAgent runs right after BiologyAgent so the chronic conditions
        # it derives "borrowed time" countdowns from are fresh. Clocks
        # surface to the PLAYER (not the curator), so there's no curator
        # ordering dependency — this slot is clean.
        ClockAgent(),
        CareerAgent(),
        EducationAgent(),
        FinancesAgent(),
        SkillLadderAgent(),
        HobbiesAgent(),
        SocialAgent(),
        FamilyAgent(),
        # NpcBackgroundAgent must run AFTER FamilyAgent (so NPCs that died
        # this year are skipped) AND AFTER CareerAgent (so NPC performance
        # is fresh) — both already register above. Runs BEFORE CoherenceAgent
        # so SSOT projection sees any new NPC births / marriages this tick.
        NpcBackgroundAgent(),
        DatingAgent(),
        CareerCatalogExpansionAgent(),
        ReligionAgent(),
        TravelAgent(),
        PetsAgent(),
        StressAgent(),
        EventCuratorAgent(),
        FameAgent(),
        SubstanceAgent(),
        TherapyAgent(),
        # CopingCascadeAgent runs AFTER StressAgent (break + coping trait
        # exist) and TherapyAgent (this year's therapy event is visible
        # for the recovery gate), and BEFORE EmotionAgent (stress bump
        # feeds the stress→emotion coupling) + CoherenceAgent (SSOT).
        CopingCascadeAgent(),
        HealthScreeningAgent(),
        MentorAgent(),
        CulturalEventAgent(),
        VolunteerAgent(),
        NewsAgent(),
        AspirationsAgent(),
        CrimeAgent(),
        # SecretsAgent runs AFTER CrimeAgent so this year's new uncaught
        # crimes are visible to DERIVE, and BEFORE ConsequenceAgent /
        # EmotionAgent / CoherenceAgent so blackmail/exposure events
        # ripple, tint mood, and project into SSOT the same tick.
        SecretsAgent(),
        PandemicAgent(),
        GriefAgent(),
        WeddingAgent(),
        FuneralAgent(),
        ChildrenGrowthAgent(),
        ConsequenceAgent(),
        # HabituationAgent runs late (after every event producer) so it
        # tallies the full year of deeds into the behavioral ledger.
        HabituationAgent(),
        # EmotionAgent runs AFTER every event-producing agent so it sees
        # the full event_log for this year, and BEFORE Coherence/Memory
        # so the SSOT projection + memory writes see fresh dominant mood.
        EmotionAgent(),
        # InnerVoiceAgent runs right after EmotionAgent so the council reads
        # fresh mood, and before Memory so an inner reckoning lands in the
        # autobiographical record.
        InnerVoiceAgent(),
        # FogOfSelfAgent runs after every truth ledger is fresh (habituation,
        # emotion, psyche) and before the fixed Coherence→Memory→Notifier
        # tail, so the self-image gap the death-screen ribbons read is
        # current. It only writes self_image — never a truth ledger.
        FogOfSelfAgent(),
        # NpcCognitionAgent runs after FogOfSelfAgent (so the protagonist's
        # projected self-image is fresh for the read combo) and after
        # SocialAgent/SecretsAgent (interactions + discoveries landed), before
        # the fixed Coherence->Memory->Notifier tail. It writes only the NPC
        # ->protagonist edge reads — never a truth ledger.
        NpcCognitionAgent(),
        CoherenceAgent(),
        MemoryAgent(),
        AchievementNotifierAgent(),
    ]


def default_director(world: WorldState) -> "Director":
    """Build a Director with the default agents AND a NarrativeWeaver
    wired to the registered MemoryAgent (when present).

    Centralised here so every entry point (run_years, the CLI, the UI)
    constructs the Director the same way and the weaver's recall
    pathway always sees the same MemoryAgent instance the Director
    is ticking.

    Storyteller selection: ``AETHERWEAVE_STORYTELLER`` env var picks
    between {"cassandra", "phoebe", "randy"}; anything else (including
    unset) defaults to ``CassandraClassic``.
    """
    from aetherweave.agents import (
        CassandraClassic,
        MemoryAgent,
        NarrativeWeaver,
        PhoebeChillax,
        RandyRandom,
    )
    from aetherweave.llm import get_client

    agents = default_agents()
    memory: MemoryAgent | None = next(
        (a for a in agents if isinstance(a, MemoryAgent)),
        None,
    )
    weaver = NarrativeWeaver(memory_agent=memory)
    storyteller_name = os.environ.get("AETHERWEAVE_STORYTELLER", "").strip().lower()
    storyteller: Storyteller
    if storyteller_name == "phoebe":
        storyteller = PhoebeChillax()
    elif storyteller_name == "randy":
        storyteller = RandyRandom()
    else:
        storyteller = CassandraClassic()
    # get_client never raises — returns NullLLM when no backend is
    # configured, so the narrate_with_llm default stays deterministic.
    return Director(
        world,
        agents=agents,
        weaver=weaver,
        storyteller=storyteller,
        llm=get_client(world),
    )


def living_children_of_protagonist(world: WorldState) -> list[Character]:
    """Return Characters that are direct children of the protagonist and
    have ``death_year is None``. Stable order: birth_year asc, then id.

    Uses ``FamilyTree.from_graph`` so the same kinship projection
    powers TUI/CLI alike — keeps the "who can I continue as?" answer
    consistent with the lineage queries the rest of the gameplay
    layer will rely on.
    """
    from aetherweave.models import FamilyTree

    tree = FamilyTree.from_graph(
        world.graph,
        include_id_convention=True,
        character_ids=world.characters,
    )
    out: list[Character] = []
    for cid in tree.children_of(world.protagonist_id):
        child = world.characters.get(cid)
        if (child is None or child.death_year is not None
                or (world.schema_version >= 2 and child.birth_year > world.current_year)):
            continue
        out.append(child)
    out.sort(key=lambda c: (c.birth_year, c.id))
    return out


def continue_as_child(world: WorldState, child_id: str, *,
                      inheritance_rate: float | None = None) -> WorldState:
    """Stage the entire handoff before changing the caller's root."""
    staged = world.model_copy(deep=True)
    _stage_child(staged, child_id, inheritance_rate=inheritance_rate)
    WorldState.model_validate_json(staged.model_dump_json())
    commit_staged_world(world, staged, action="continue_as_heir", heir=child_id)
    return world


def _stage_child(
    world: WorldState,
    child_id: str,
    *,
    inheritance_rate: float | None = None,
) -> WorldState:
    """Reseat ``world`` onto ``child_id`` as the new protagonist.

    Preconditions (raise ValueError if violated):
      - The current protagonist must be deceased (``death_year is not None``).
      - ``child_id`` must exist in ``world.characters``.
      - ``child_id`` must be a living direct child of the current
        protagonist per ``living_children_of_protagonist``.

    The returned WorldState preserves the prior world entirely:
      - ``event_log`` carried (the new protagonist inherits their
        parent's recorded history — it's the same world).
      - ``macro_events`` carried (world-level events outlive any one
        life and the new life lives through their aftermath).
      - The dead protagonist remains in ``characters`` with their
        ``death_year`` intact, so kinship queries continue to resolve
        and the postmortem context isn't erased.
      - The relationship graph is preserved (the child inherits the
        social fabric — siblings, surviving grandparents, etc.).

    CK3-style heritable inheritance is applied AFTER the swap:
      - ``traits`` are nudged 30% toward the deceased parent via
        :func:`blend_traits` (seeded by ``world.seed`` XOR child birth
        year so the same world reproduces the same heir).
      - The ``social`` and ``professional`` reputation axes carry 30%
        of the parent's value via :func:`inherit_reputation`. Other
        reputation axes (legal, fulfillment, criminal_record) are
        personal histories and reset to the child's existing values.
      - Dynastic wealth pours through :func:`inherit_dynastic_wealth`:
        a fraction of the deceased parent's net worth seeds the heir's
        ``liquid_savings``. The fraction defaults to
        :data:`DEFAULT_DYNASTIC_INHERITANCE_RATE` (0.5) and can be
        overridden per call via ``inheritance_rate``.

    Mutates the passed world in place AND returns it (the same
    pattern create_initial_world uses).
    """
    prot = world.protagonist()
    if prot.death_year is None:
        raise ValueError(
            f"cannot continue: protagonist {prot.id} is still alive "
            f"(death_year is None)"
        )
    if child_id not in world.characters:
        raise ValueError(f"child_id {child_id!r} not in world.characters")
    living_kids = living_children_of_protagonist(world)
    living_ids = {c.id for c in living_kids}
    if child_id not in living_ids:
        raise ValueError(
            f"child_id {child_id!r} is not a living child of "
            f"protagonist {prot.id}; eligible: {sorted(living_ids)}"
        )

    # Demote the old protagonist (keep them in the world as a
    # remembered ancestor); promote the new one.
    prot.is_protagonist = False
    new_prot = world.characters[child_id]
    new_prot.is_protagonist = True
    world.protagonist_id = child_id

    # Heritable inheritance — seed XOR child birth year keeps the
    # blend deterministic across reruns of the same world without
    # colliding with any of the year-categorical streams.
    inh_rng = random.Random((world.seed & 0xFFFFFFFF) ^ (new_prot.birth_year & 0xFFFF))
    new_prot.traits = blend_traits(prot.traits, new_prot.traits, rng=inh_rng)
    new_prot.reputation = inherit_reputation(prot.reputation, new_prot.reputation)

    # Dynastic wealth — pour a fraction of the deceased parent's net
    # worth into the heir's liquid_savings. Both finances components
    # are present on the default Character schema, so the guard is
    # defensive against future variants that drop the field.
    parent_finances = getattr(prot, "finances", None)
    child_finances = getattr(new_prot, "finances", None)
    if parent_finances is not None and child_finances is not None:
        rate = inheritance_rate if inheritance_rate is not None else DEFAULT_DYNASTIC_INHERITANCE_RATE
        from aetherweave.models import money
        from decimal import Decimal, ROUND_HALF_EVEN
        rate_value = money.decimal(rate)
        if not 0 <= rate_value <= 1:
            raise ValueError("Inheritance rate outside 0..1")
        # Estate settles at handoff. Convert existing asset value rather
        # than crediting a second copy of deceased holdings.
        bequest = int((Decimal(max(0, parent_finances.net_worth_cents)) * rate_value).to_integral_value(rounding=ROUND_HALF_EVEN))
        money.checked(bequest)
        if child_finances.cents("liquid_savings") + bequest > money.MAX_CENTS:
            raise ValueError("Heir cash capacity exceeded")
        for field in ("liquid_savings", "real_estate_value", "depreciating_assets"):
            amount = min(bequest, parent_finances.cents(field))
            if amount:
                parent_finances.transfer_to(child_finances, amount, field=field, donor_id=prot.id, recipient_id=new_prot.id)
                bequest -= amount
        if bequest:
            raise ValueError("Estate does not fund inheritance")

    # Clock advances to whichever is later: the year the parent died
    # or the child's current age tick. The child has already been
    # living through years between birth and the protagonist's death —
    # we don't roll the clock back. current_year already reflects the
    # parent's death tick (engine advances year++ after the death is
    # recorded), so leave it as-is.
    return world


def run_years(n: int, seed: int, actions: list[ActionIntent | None] | None = None) -> list[YearResult]:
    """Convenience for harness / tests. Returns list of YearResult."""
    ws = create_initial_world(seed)
    director = default_director(ws)
    results: list[YearResult] = []
    acts = actions or [None] * n
    for i in range(n):
        act = acts[i] if i < len(acts) else None
        res = director.run_year(act)
        results.append(res)
        if res.death_occurred:
            break
    return results
