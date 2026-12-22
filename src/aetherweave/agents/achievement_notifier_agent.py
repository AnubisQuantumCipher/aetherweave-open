"""AchievementNotifierAgent — surface ribbon attainment as in-life events.

Ribbons are normally a postmortem read (LegacyAgent.evaluate at modal compose
time). This agent runs every tick and emits a one-shot "Achievement: <title>"
social Event the year a ribbon first becomes attainable, so the player sees
the recognition while it's still happening rather than only on the death
screen. It is purely additive: it never mutates the ribbon catalog, never
re-evaluates the predicate beyond the catalog's own logic, and never fires
the same ribbon twice in a Director lifetime.

Determinism: ribbon evaluation is itself deterministic (pure rules), so this
agent has no random draws. The ``rng_factory("achievement")`` handle is
pulled to reserve the deterministic stream and keep the unique-category
contract from base.py honored if a future jitter (e.g. delayed reveal year)
is added.

Order: runs AFTER every world-mutating agent so the ribbon predicate sees
this tick's final state (career events, children, chronic conditions, etc.)
— same shape as StressAgent and FameAgent. The wire-up lives in the engine
default_agents list.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.agents.legacy import LegacyAgent, load_ribbon_catalog
from aetherweave.models import Event, WorldState

# Mental boost the achievement Event applies via apply_event_impacts. Aligned
# with the events_curator positive-impact band so the recognition reads as a
# real lift without dominating the health curve.
_MENTAL_STABILITY_BUMP: float = 3.0


def _criteria_require_death(criteria: dict) -> bool:
    """True iff any criterion is a "_max"-shaped bound on a lifetime
    quantity. A "_max" bound asserts the value was never exceeded; that
    claim can only be honored at death. While the protagonist is alive
    the predicate may pass trivially (the value just hasn't been
    accumulated yet) and the notifier would award the ribbon
    prematurely — the "Cut Short" at age 6 bug.
    """
    return any(key.endswith("_max") for key in criteria)


class AchievementNotifierAgent(AgentBase):
    """Per-tick ribbon attainment watcher.

    Idempotency latch lives on ``prot.earned_ribbons: list[str]`` — a
    persisted Character field. Reading the latch off the protagonist
    (instead of an in-memory ``self._notified`` set as the prior version
    did) means save/load preserves which achievements have already been
    surfaced, so a re-load doesn't re-emit the Event for a ribbon already
    earned. The postmortem path still recomputes ribbons via LegacyAgent.
    """

    name = "achievement_notifier"

    def __init__(self, name: str | None = None) -> None:
        super().__init__(name)
        # Catalog is loaded once and cached (load_ribbon_catalog uses lru_cache),
        # so the predicate machinery stays consistent with the postmortem path.
        self._catalog = load_ribbon_catalog()

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        rng_factory("achievement")  # reserve the deterministic stream
        # LifeContext defensive — Director already suppresses on deceased
        # via the agent fan-out gate, but this agent also runs in tests
        # that bypass the Director, so we honor the same verdict here.
        ctx = getattr(world, "_life_context", None)
        if ctx is not None and ctx.status == "deceased":
            return []
        prot = world.protagonist()
        events: list[Event] = []
        # Thread current vitality as the peak proxy — the engine doesn't
        # persist a true running peak per-tick, and vitality at evaluation
        # time is the best in-life signal. Sentinel attach/restore follows
        # the same pattern LegacyAgent.evaluate uses.
        had_attr = hasattr(prot, "_legacy_peak_vitality")
        prior = getattr(prot, "_legacy_peak_vitality", None)
        object.__setattr__(prot, "_legacy_peak_vitality", float(prot.health.vitality))
        protagonist_alive = prot.death_year is None
        # Snapshot the persisted latch into a set for O(1) membership; we
        # write back through the Character setter to honor validate_assignment.
        earned = set(prot.earned_ribbons)
        try:
            for ribbon in self._catalog:
                if ribbon.id in earned:
                    continue
                # Skip "_max"-gated ribbons while alive — they need death
                # confirmation to be honest. LegacyAgent.evaluate at the
                # postmortem screen still surfaces them once death lands.
                if protagonist_alive and _criteria_require_death(ribbon.criteria):
                    continue
                if LegacyAgent._ribbon_passes(world, prot, ribbon):
                    earned.add(ribbon.id)
                    events.append(Event(
                        year=year,
                        category="social",
                        title=f"Achievement: {ribbon.title}",
                        description=ribbon.description,
                        tags=["achievement", "ribbon", ribbon.id],
                        ripple_horizon=1,
                        impacts={"mental_stability": _MENTAL_STABILITY_BUMP},
                        origin="agent:achievement_notifier",
                    ))
            # Append newly-earned ids in catalog order so the persisted list
            # stays append-only (history-preserving) rather than reshuffled.
            for ribbon in self._catalog:
                if ribbon.id in earned and ribbon.id not in prot.earned_ribbons:
                    prot.earned_ribbons = [*prot.earned_ribbons, ribbon.id]
        finally:
            if had_attr:
                object.__setattr__(prot, "_legacy_peak_vitality", prior)
            else:
                try:
                    object.__delattr__(prot, "_legacy_peak_vitality")
                except AttributeError:
                    pass
        return events


__all__ = ["AchievementNotifierAgent"]
