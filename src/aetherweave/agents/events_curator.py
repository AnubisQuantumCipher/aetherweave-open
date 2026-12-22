"""EventCuratorAgent — thin wrapper around EventCurator.

Moves the curator-pick block out of ``engine.core_rules_tick`` and into
the agent registry so Phase 2 has a uniform agent-driven shape across
biology, career, social, and curated events.

Contract notes:
  - Returns at most ONE event per tick (the curator's own contract).
  - Does NOT call ``apply_event_impacts`` — the Director applies impacts
    uniformly on every agent-emitted event already. Calling it here
    would double-stat.
  - When this agent is registered, ``core_rules_tick`` detects the
    'curator' slice owner and skips its inline curator block.

Bias contract:
  - When ``world.storyteller_bias`` is non-empty, candidate weights are
    multiplied by ``(1 + intensity_bias)`` so a Cassandra push tick
    amplifies the eligible distribution.
  - When ``|valence_bias| > 0.3``, candidates whose impact valence sign
    matches the bias sign get a 2x preference; opposite-sign candidates
    get a 0.5x penalty. Zero-impact (neutral) candidates are unaffected.
  - When bias is empty, behavior is exactly the legacy curator.pick
    path so callers without a storyteller see no shift.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState
from aetherweave.simulation.events import EVENT_FIRE_PROBABILITY, EventCurator


def _impact_valence_sign(impacts: dict[str, float]) -> float:
    """Sign of the net catalog impact, used for bias preference filtering.

    Positive impact keys (vitality, mental_stability, human_capital,
    performance_score) push the sign positive; stress_load and
    trauma_load flip the sign because they're punitive. Returns 0.0 for
    a perfectly neutral or empty impact dict so neutral events stay
    unaffected by the bias.
    """
    net = 0.0
    for key, delta in impacts.items():
        if key in {"stress_load", "trauma_load"}:
            net -= float(delta)
        else:
            net += float(delta)
    if net > 0.0:
        return 1.0
    if net < 0.0:
        return -1.0
    return 0.0


class EventCuratorAgent(AgentBase):
    """Picks at most one catalog event per year from the wrapped curator.

    The curator instance is shared with the Director when not supplied
    here — pass ``curator=`` explicitly only when a test needs a
    custom catalog path.
    """

    name = "curator"

    def __init__(self, curator: EventCurator | None = None) -> None:
        super().__init__()
        self._curator = curator or EventCurator()

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        prot = world.protagonist()
        age = year - prot.birth_year
        rng = rng_factory("events")
        bias = world.storyteller_bias
        if not bias:
            picked = self._curator.pick(world, age, rng)
            return [picked] if picked is not None else []

        # Bias-aware pick. Mirror the curator.pick gates but reweight
        # eligible templates before the choice. Keep the fire-probability
        # roll first so the year-skip cadence stays bit-identical when
        # bias is neutral (intensity 1.0, valence 0.0).
        if rng.random() >= EVENT_FIRE_PROBABILITY:
            return []
        eligible = self._curator._eligible(world, age)
        if not eligible:
            return []
        intensity = float(bias.get("intensity_bias", 1.0))
        valence_pref = float(bias.get("valence_bias", 0.0))
        intensity_mult = max(0.0, 1.0 + intensity)
        mood = world.world_econ_mood
        weights: list[float] = []
        for tpl in eligible:
            w = self._curator._weight(tpl, mood) * intensity_mult
            if abs(valence_pref) > 0.3:
                sign = _impact_valence_sign(tpl.impacts)
                if sign != 0.0:
                    if (sign > 0.0) == (valence_pref > 0.0):
                        w *= 2.0
                    else:
                        w *= 0.5
            weights.append(max(0.0001, w))
        tpl = rng.choices(eligible, weights=weights, k=1)[0]
        return [self._curator._render(world, age, tpl)]


__all__ = ["EventCuratorAgent"]
