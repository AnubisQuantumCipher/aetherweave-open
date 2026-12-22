"""Fog of Self — the structured gap between who the protagonist IS and who
they BELIEVE they are (Pillar A: the continuous distortion engine).

Where the truth ledgers (habituation deeds, psyche pulls, karma) record the
protagonist's real self, ``Character.self_image`` records their *belief*
about themselves on three normalized [0,1] axes:

  warmth  — "am I a good, kind person?"      truth ← habituation (kindness
            vs cruelty/violence/deceit)
  control — "am I holding it together?"       truth ← stress + mental
            stability
  virtue  — "is my conscience clean?"         truth ← karma

Each year :class:`FogOfSelfAgent` floats self_image toward a *self-flattering*
projection of the truth. The upward bias is driven by psychological
defendedness — a fragile mind (low ``mental_stability``), active coping
machinery (``coping_traits``), and a guilty conscience (negative ``karma``)
all make the protagonist see themselves more favorably than they are. The
gap between belief and truth IS the fog.

SSOT contract (the load-bearing invariants):

* **Isolation.** This agent is the ONLY writer of ``self_image`` and it
  NEVER mutates a truth ledger (habituation / psyche / karma / health). It
  reads truth and writes belief — nothing else. Mirrors the NPC-isolation
  invariant: perception can never corrupt the ground truth.
* **Boundedness.** Every axis and the aggregate ``self_fog`` stay in [0,1]
  by construction (a self-flattering target lies in [truth, 1], and an EMA
  of values in [0,1] stays in [0,1]).
* **Determinism.** Pure arithmetic over state — no RNG, no clock.
* **Favorable-only (MVP).** The bias only ever inflates self-image ("I'm
  better than I am" — denial / self-justification). The depressive /
  self-diminishing direction is a deliberate post-MVP extension.

The fog is itself structured state, so the prose never lies: the god-view
surfaces report truth, the perception channel reports self_image, and both
are honest reads of their own ledger.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import Event, WorldState

# The three self-image axes. Order is fixed for deterministic iteration.
SELF_AXES: tuple[str, ...] = ("warmth", "control", "virtue")

# How fast a belief moves toward its self-flattering target each year. Low
# enough that self-knowledge lags reality by several years (a belief takes
# ~3-4 years to travel most of the way), high enough that a long life can
# drift far from the truth.
_EMA_RATE: float = 0.30

# Defensiveness weights (sum to 1.0 so D stays in [0,1]).
_W_FRAILTY: float = 0.45  # a fragile ego defends harder
_W_COPING: float = 0.35   # active coping == active self-protection
_W_GUILT: float = 0.20    # a guilty conscience needs defending against

# habituation axes that pull warmth down (the shadow of kindness).
_WARMTH_DARK = ("cruelty", "violence", "deceit")


def _clamp01(x: float) -> float:
    return 0.0 if x < 0.0 else 1.0 if x > 1.0 else x


def compute_truth(prot) -> dict[str, float]:
    """The protagonist's REAL standing on each self-image axis, in [0,1].

    Pure read of the truth ledgers. A neutral / blank ledger reads 0.5 (no
    evidence either way), so a fresh protagonist starts un-fogged.
    """
    hab = prot.habituation
    light = float(hab.get("kindness", 0))
    dark = float(sum(hab.get(a, 0) for a in _WARMTH_DARK))
    warmth = 0.5 if (light + dark) == 0 else light / (light + dark)

    h = prot.health
    control = 0.5 * (1.0 - _clamp01(h.stress_load)) + 0.5 * _clamp01(
        h.mental_stability / 100.0
    )

    virtue = _clamp01((prot.karma + 100.0) / 200.0)

    return {"warmth": _clamp01(warmth), "control": _clamp01(control), "virtue": virtue}


def compute_defensiveness(prot) -> float:
    """Psychological defendedness D in [0,1] — how hard the protagonist is
    motivated to see themselves favorably. Drives the upward bias."""
    h = prot.health
    frailty = 1.0 - _clamp01(h.mental_stability / 100.0)
    coping = min(len(prot.coping_traits) / 3.0, 1.0)
    guilt = _clamp01(max(0.0, -prot.karma) / 100.0)
    return _clamp01(_W_FRAILTY * frailty + _W_COPING * coping + _W_GUILT * guilt)


def _favorable_target(truth: dict[str, float], defensiveness: float) -> dict[str, float]:
    """The self-flattering belief the protagonist drifts toward. At D=0 the
    target IS the truth (perfect insight); at D=1 it is 1.0 on every axis
    (total self-flattery). Always in [truth, 1] ⊆ [0,1]."""
    return {
        axis: _clamp01(t + defensiveness * (1.0 - t)) for axis, t in truth.items()
    }


def axis_divergences(prot) -> dict[str, float]:
    """Per-axis SIGNED gap (belief − truth) against CURRENT truth. Positive
    means the protagonist believes better of themselves than is warranted.
    Empty self_image (agent never ran) reads as zero divergence."""
    if not prot.self_image:
        return {axis: 0.0 for axis in SELF_AXES}
    truth = compute_truth(prot)
    out: dict[str, float] = {}
    for axis in SELF_AXES:
        t = truth[axis]
        believed = prot.self_image.get(axis, t)
        out[axis] = believed - t
    return out


def compute_self_fog(prot) -> float:
    """Aggregate fog scalar in [0,1]: mean absolute divergence across axes,
    measured against the protagonist's CURRENT truth. 0.0 when the agent
    has never run (a blank self-image is, trivially, un-deluded)."""
    if not prot.self_image:
        return 0.0
    divs = axis_divergences(prot)
    return _clamp01(sum(abs(d) for d in divs.values()) / len(SELF_AXES))


class FogOfSelfAgent(AgentBase):
    """Floats self_image toward a defendedness-biased projection of truth.

    Registered after InnerVoiceAgent (so every truth ledger — habituation,
    emotion, psyche — is fresh) and before the fixed CoherenceAgent →
    MemoryAgent → AchievementNotifierAgent tail (so the fog the death-screen
    ribbons read is current). Silent state: emits no events in Pillar A.
    """

    name = "fog_of_self"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        prot = world.protagonist()
        truth = compute_truth(prot)
        defensiveness = compute_defensiveness(prot)
        target = _favorable_target(truth, defensiveness)

        belief = dict(prot.self_image)
        for axis in SELF_AXES:
            if axis not in belief:
                # First exposure: a fresh self knows itself accurately. Fog
                # accrues from here as defendedness floats belief upward.
                belief[axis] = truth[axis]
            else:
                belief[axis] = _clamp01(
                    belief[axis] + _EMA_RATE * (target[axis] - belief[axis])
                )
        prot.self_image = belief
        return []


__all__ = [
    "FogOfSelfAgent",
    "SELF_AXES",
    "compute_truth",
    "compute_defensiveness",
    "compute_self_fog",
    "axis_divergences",
]
