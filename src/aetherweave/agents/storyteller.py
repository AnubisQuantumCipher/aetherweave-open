"""Storyteller — pluggable pacing director for the event curator.

Each preset reads tension state on the world (stress_load, time since the
last high-intensity beat, career/economic momentum) and returns a bias
dict the Director stashes on ``WorldState.storyteller_bias`` before the
agent fan-out. ``EventCuratorAgent`` consumes that bias to skew the
catalog roll without bypassing eligibility filters or breaking
determinism.

Three presets:
  - ``CassandraClassic`` — escalating; ramps intensity with stress and
    quiet streaks; ~5-year push-then-rest rhythm.
  - ``PhoebeChillax`` — mostly low, periodic spikes every ~8 years.
  - ``RandyRandom`` — uniform via ``rng_factory("storyteller")``.

Storytellers are pure: ``assess_tension`` reads world state and returns
a fresh dict. They never mutate the world. The Director places the
result on ``world.storyteller_bias`` so the curator can read it within
the same tick.
"""
from __future__ import annotations

import random
from typing import Any, Callable, Protocol, runtime_checkable

from aetherweave.models import WorldState

RngFactory = Callable[[str], random.Random]

# Bias dict shape:
#   valence_bias: float in [-1, 1] — sign indicates preferred event impact
#     polarity; magnitude > 0.3 activates the curator's preference filter.
#   intensity_bias: float in [0.5, 1.5] — weight multiplier (1 + (bias - 1.0))
#     applied by the curator (i.e. bias of 1.3 means +30% on every weight).
#   want_major_beat: bool — Cassandra raises this on push years for future
#     hooks (currently advisory only).

_HIGH_INTENSITY_TAG = "high_intensity"

# Cassandra tuning. Push years drive intensity_bias up; rest years pull
# it back toward baseline. The 5-year cycle is the rhythm: 3 push, 2 rest.
_CASSANDRA_PUSH_PHASE = 5  # years per push/rest cycle
_CASSANDRA_PUSH_LEN = 3    # first N of each cycle escalate
_CASSANDRA_QUIET_FLOOR = 4  # years of quiet before intensity ramps hard
_CASSANDRA_QUIET_MAX = 12  # cap quiet streak contribution

# Phoebe tuning. Mostly low; periodic spike every ~8 years.
_PHOEBE_BASE_INTENSITY = 0.75  # quiet default
_PHOEBE_SPIKE_INTENSITY = 1.45
_PHOEBE_SPIKE_PERIOD = 8


@runtime_checkable
class Storyteller(Protocol):
    """Pacing director. Implementations read world state and return a bias dict."""

    name: str

    def assess_tension(self, world: WorldState, year: int) -> dict[str, Any]: ...


def _years_since_high_intensity(world: WorldState, year: int) -> int:
    """Walk the event log backward to find the most recent high_intensity
    event (by tag). Returns the year gap, or a large sentinel if none."""
    for ev in reversed(world.event_log):
        if _HIGH_INTENSITY_TAG in ev.tags:
            return max(0, year - ev.year)
    return _CASSANDRA_QUIET_MAX + 5


def _career_econ_momentum(world: WorldState) -> float:
    """Crude scalar in [-1, 1] reflecting recent career + econ direction.

    Positive when the protagonist is performing well in a positive-mood
    economy; negative when both droop. Used to bias valence sign so a
    rising arc gets pushed harder and a slumping arc gets twisted.
    """
    prot = world.protagonist()
    perf = prot.career.performance_score - 0.5  # -0.5..+0.5
    mood = world.world_econ_mood  # -1..+1
    raw = (perf * 1.4) + (mood * 0.5)
    return max(-1.0, min(1.0, raw))


class CassandraClassic:
    """Escalating storyteller. Push/rest rhythm of ~5 years.

    intensity_bias rises with stress, quiet streaks, and career/econ
    momentum. Falls back to 1.0 on rest years. ``want_major_beat`` is
    True on the peak push tick of each cycle.
    """

    name = "cassandra"

    def assess_tension(self, world: WorldState, year: int) -> dict[str, Any]:
        prot = world.protagonist()
        stress = prot.health.stress_load  # 0..1

        # Phase position within a 5-year cycle. 0..PUSH_LEN-1 is push;
        # PUSH_LEN..PHASE-1 is rest. We use current_year so the cycle is
        # stable across replays of the same seed.
        phase_pos = year % _CASSANDRA_PUSH_PHASE
        is_push = phase_pos < _CASSANDRA_PUSH_LEN
        is_peak = phase_pos == (_CASSANDRA_PUSH_LEN - 1)

        quiet = min(_CASSANDRA_QUIET_MAX, _years_since_high_intensity(world, year))
        # Long quiet streaks crank intensity even on rest years so the
        # rhythm never fully flatlines.
        quiet_component = (quiet - _CASSANDRA_QUIET_FLOOR) / max(
            1, _CASSANDRA_QUIET_MAX - _CASSANDRA_QUIET_FLOOR
        )
        quiet_component = max(0.0, min(1.0, quiet_component))

        momentum = _career_econ_momentum(world)

        # Build intensity. Push years base at 1.1, rest at 0.85. Stress
        # adds up to +0.35, quiet adds up to +0.20, momentum |.| adds up
        # to +0.10. Total capped at [0.5, 1.5] per the bias contract.
        base = 1.10 if is_push else 0.85
        intensity = base + (stress * 0.35) + (quiet_component * 0.20) + (abs(momentum) * 0.10)
        intensity = max(0.5, min(1.5, intensity))

        # Valence bias follows momentum sign. A rising arc pushes harder
        # in the positive direction; a slumping arc twists negative.
        valence = max(-1.0, min(1.0, momentum * 1.2))

        return {
            "valence_bias": valence,
            "intensity_bias": intensity,
            "want_major_beat": is_peak and (stress > 0.4 or quiet_component > 0.5),
        }


class PhoebeChillax:
    """Low-key storyteller. Quiet most years, big spike every ~8."""

    name = "phoebe"

    def assess_tension(self, world: WorldState, year: int) -> dict[str, Any]:
        # Deterministic spike on a fixed period of the world year so
        # replays at the same seed produce the same spike cadence.
        spike = (year % _PHOEBE_SPIKE_PERIOD) == 0
        intensity = _PHOEBE_SPIKE_INTENSITY if spike else _PHOEBE_BASE_INTENSITY
        # Valence stays mild — Phoebe doesn't push direction hard. On
        # spike years she leans slightly positive to give the player a
        # rewarding beat instead of trauma.
        valence = 0.20 if spike else 0.05
        return {
            "valence_bias": valence,
            "intensity_bias": max(0.5, min(1.5, intensity)),
            "want_major_beat": spike,
        }


class RandyRandom:
    """Uniform random storyteller. Bias drawn from ``rng_factory('storyteller')``.

    Determinism: the rng_factory must be supplied so the same seed/year
    yields the same bias. Construct with ``RandyRandom()`` and pass the
    factory through the ``rng_factory`` kwarg on ``assess_tension`` —
    or, when invoked by the Director, the factory is bound via
    ``set_rng_factory`` before fan-out.
    """

    name = "randy"

    def __init__(self) -> None:
        self._rng_factory: RngFactory | None = None

    def set_rng_factory(self, rng_factory: RngFactory) -> None:
        """Bind the per-tick rng_factory. The Director calls this before
        ``assess_tension`` so the bias draws derive from
        ``rng_factory('storyteller')``."""
        self._rng_factory = rng_factory

    def assess_tension(self, world: WorldState, year: int) -> dict[str, Any]:
        if self._rng_factory is None:
            # No factory bound — fall back to a year-seeded local RNG so
            # the contract still produces a deterministic dict.
            rng = random.Random((world.seed ^ year) & 0xFFFFFFFF)
        else:
            rng = self._rng_factory("storyteller")
        valence = rng.uniform(-1.0, 1.0)
        intensity = rng.uniform(0.5, 1.5)
        want_major = rng.random() < 0.25
        return {
            "valence_bias": valence,
            "intensity_bias": intensity,
            "want_major_beat": want_major,
        }


__all__ = [
    "CassandraClassic",
    "PhoebeChillax",
    "RandyRandom",
    "Storyteller",
]
