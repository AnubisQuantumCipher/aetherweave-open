"""Generative-NPC cognition — each salient NPC's MODEL of who the
protagonist is (their "read"), and how it diverges from the truth.

This is Fog of Self aimed outward. Where Fog of Self is the protagonist's
self-image diverging from their truth ledgers, NPC cognition is *each NPC's
image of the protagonist* diverging from those same ledgers — theory of mind
that can be wrong.

A read lives on the directed ``NPC -> protagonist`` relationship edge
(``Relationship.read`` + ``read_confidence``). Each year :class:`NpcCognitionAgent`
floats every salient NPC's read toward a biased projection of the
protagonist's *observable* character (:func:`objective_character`), distorted
by:

* **Vantage** — an NPC only knows what they've witnessed. Low salience / few
  interactions → the read stays near a neutral prior with low confidence;
  lots of contact → it tracks the truth closely.
* **The NPC's own traits** — an agreeable NPC haloes warmth up; a neurotic
  one reads danger up.
* **The relationship** — high affection haloes you better than you are; high
  conflict reads you worse.
* **Hard evidence** — discovering a secret (a crime) snaps ``danger`` up and
  ``warmth`` down sharply.

SSOT contract (mirrors Fog of Self + the existing NPC-isolation invariant):

* **Isolation.** This agent writes edge reads (``Relationship.read`` /
  ``read_confidence`` on ``NPC -> protagonist`` edges) and *nudges* the
  protagonist's reputation (the social-perception aggregate — see below).
  It never mutates a DEEDS/identity ledger (habituation / karma /
  criminal_history) and never touches the affect scalars (affection /
  trust / ...). Perception shapes reputation; it can't rewrite who you are.
* **Boundedness.** Every read axis and ``read_confidence`` stay in [0,1];
  only the top-K salient NPCs carry reads (no graph growth).
* **Determinism.** Pure arithmetic over state — no RNG.
* **Reputation is nudged, not replaced** — the consensus read feeds a small
  reputation delta downstream; it never overwrites the ReputationVector.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.agents.npc_background_agent import _salient_npcs
from aetherweave.models import Event, WorldState

# The witnessable axes of the protagonist's character, each in [0,1].
READ_AXES: tuple[str, ...] = ("warmth", "reliability", "standing", "danger")

# How many salient NPCs carry a read (matches the family/career salient cap).
_MAX_READS = 15
# A fresh read starts at maximal ignorance (0.5) and drifts toward the
# biased-truth target as evidence accrues.
_NEUTRAL_PRIOR = 0.5
# Base EMA rate; scaled up by evidence so well-acquainted NPCs read you faster.
_BASE_RATE = 0.25
# read_confidence accrues with evidence and bleeds slowly when neglected.
_CONF_GAIN = 0.15
_CONF_DECAY = 0.02
# Gossip: each read drifts toward the room's consensus, scaled by the NPC's
# IGNORANCE (1 - confidence) — the less you know firsthand, the more hearsay
# you absorb. This is how a distorted consensus spreads to newcomers.
_GOSSIP_PULL = 0.15
# How fast the consensus read nudges the protagonist's social/professional
# reputation. Small: reads NUDGE reputation, they never replace it (events
# remain the primary driver). Bounded + contractive, so it can't run away.
_REP_NUDGE_RATE = 0.04
# Minimum aggregate confidence before the consensus is allowed to move
# reputation at all — a room of strangers doesn't set your standing.
_REP_NUDGE_MIN_CONFIDENCE = 0.15
# Fog-of-Self combo: how strongly a fresh acquaintance is swayed by the
# protagonist's self-PRESENTATION (their projected self_image) rather than
# the truth. Scaled by (1 - confidence) so strangers buy the projection and
# intimates see through it. The axes you can perform; standing is too
# objectively visible (career, wealth) to project.
_PRESENTATION_SWAY = 0.5
_PRESENTED_AXES: tuple[str, ...] = ("warmth", "reliability", "danger")

# A discovered secret is hard evidence: it shoves danger up and warmth down
# FROM wherever the NPC already was — so a calm acquaintance and a paranoid
# one both grow more wary, but stay differentiated (which is what lets their
# downstream decisions diverge).
_SECRET_DANGER_BUMP = 0.30
_SECRET_WARMTH_DROP = 0.30


def _clamp01(x: float) -> float:
    # NaN-safe + fail-closed: ``not (x > 0.0)`` is True for x <= 0 AND for
    # NaN, so a NaN can never leak through and silently break boundedness.
    if not (x > 0.0):
        return 0.0
    return 1.0 if x > 1.0 else x


def objective_character(prot) -> dict[str, float]:
    """The protagonist's OBSERVABLE character — what an omniscient witness
    would read off the deeds ledger, the record, and standing. Each axis in
    [0,1]. A blank slate reads neutral (0.5 warmth, low danger).

    ``standing`` is derived from NON-perception structured fields (fame,
    career prestige, net worth) — never from ``reputation``, which
    NpcCognitionAgent itself nudges. That keeps this 'truth' baseline free of
    the read→consensus→reputation→standing feedback loop, so read_divergence
    measures perception against an independent ground truth."""
    hab = prot.habituation
    kind = hab.get("kindness", 0)
    cruelty = hab.get("cruelty", 0)
    violence = hab.get("violence", 0)
    deceit = hab.get("deceit", 0)
    diligence = hab.get("diligence", 0)
    shadow = cruelty + violence + deceit
    crimes = len(prot.criminal_history)

    warmth = 0.5 if (kind + shadow) == 0 else kind / (kind + shadow)
    reliability = _clamp01(
        0.55 + 0.05 * min(diligence, 5) - 0.12 * min(deceit, 5) - 0.10 * min(crimes, 4)
    )
    nw = prot.finances.net_worth
    wealth = _clamp01(nw / 250000.0) if nw > 0 else 0.0
    occ = prot.career.current_occupation
    prestige = _clamp01(occ.prestige) if occ is not None else 0.0
    standing = _clamp01(0.40 + 0.30 * prot.fame_score + 0.20 * prestige + 0.10 * wealth)
    danger = _clamp01(0.13 * min(violence, 5) + 0.10 * min(cruelty, 5) + 0.18 * min(crimes, 4))
    return {"warmth": warmth, "reliability": reliability, "standing": standing, "danger": danger}


def _npc_bias(traits, edge) -> dict[str, float]:
    """Per-axis additive bias from the NPC's own personality + the
    relationship halo. Kept modest so reads stay anchored to truth while
    still diverging meaningfully."""
    aff = edge.affection / 100.0      # [-1, 1]
    con = edge.conflict / 100.0       # [0, 1]
    res = edge.respect / 100.0        # [-1, 1]
    agree = traits.agreeableness / 2.0
    neuro = traits.neuroticism / 2.0
    return {
        "warmth": 0.15 * agree + 0.20 * aff - 0.15 * con,
        "reliability": 0.12 * aff - 0.12 * con,
        "standing": 0.15 * res,
        "danger": 0.15 * neuro - 0.15 * aff + 0.15 * con,
    }


def _self_presentation(prot) -> dict[str, float]:
    """What the protagonist PROJECTS, derived from their Fog-of-Self
    self_image. A self-deluded protagonist who believes they're warm/in
    control radiates that — and acquaintances who don't know better partly
    buy it. Empty when no self_image has formed (no projection to read)."""
    si = prot.self_image
    if not si:
        return {}
    warmth = si.get("warmth", 0.5)
    control = si.get("control", 0.5)
    virtue = si.get("virtue", 0.5)
    return {
        "warmth": _clamp01(0.6 * warmth + 0.4 * virtue),       # project kindness
        "reliability": control,                                 # project competence
        "danger": _clamp01(1.0 - 0.5 * warmth - 0.5 * virtue),  # project harmlessness
    }


def _evidence_strength(edge, knows_secret: bool) -> float:
    """How much the NPC actually has to go on this year, in [0,1]."""
    sal = edge.salience / 10.0
    hist = min(1.0, len(edge.history) / 8.0)
    base = 0.45 * sal + 0.30 * hist
    if knows_secret:
        base += 0.5
    return _clamp01(base)


def read_of(world: WorldState, npc_id: str) -> dict[str, float]:
    """The NPC's current read of the protagonist (empty if none formed)."""
    edge = world.graph.get(npc_id, world.protagonist_id)
    return dict(edge.read) if edge is not None else {}


def living_read_edges(world: WorldState) -> list:
    """(npc_id, edge) for every LIVING non-protagonist who holds a read of the
    protagonist. The single liveness rule for every read surface: a dead
    witness's opinion is frozen and excluded — they can no longer perceive
    you, gossip, or sway your reputation. Deterministic (id-sorted)."""
    pid = world.protagonist_id
    out = []
    for (a, b), rel in world.graph.edges.items():
        if b != pid or a == pid or not rel.read:
            continue
        char = world.characters.get(a)
        if char is None or char.death_year is not None:
            continue
        out.append((a, rel))
    out.sort(key=lambda pair: pair[0])
    return out


def consensus_read(world: WorldState) -> dict[str, float] | None:
    """Salience×confidence-weighted aggregate of every LIVING NPC's read of
    the protagonist — the room's shared sense of who you are. None if nobody
    living has formed a read yet."""
    sums = {ax: 0.0 for ax in READ_AXES}
    weight_total = 0.0
    for _npc_id, rel in living_read_edges(world):
        w = rel.salience * max(rel.read_confidence, 0.05)
        if w <= 0.0:
            continue
        weight_total += w
        for ax in READ_AXES:
            sums[ax] += w * rel.read.get(ax, _NEUTRAL_PRIOR)
    if weight_total <= 0.0:
        return None
    return {ax: _clamp01(sums[ax] / weight_total) for ax in READ_AXES}


def read_divergence(world: WorldState) -> float:
    """How far the room's consensus read sits from the protagonist's actual
    observable character — mean absolute gap across axes, in [0,1]. 0 when
    no reads exist (nobody to misjudge you)."""
    consensus = consensus_read(world)
    if consensus is None:
        return 0.0
    truth = objective_character(world.protagonist())
    return _clamp01(sum(abs(consensus[ax] - truth[ax]) for ax in READ_AXES) / len(READ_AXES))


def _clamp_rep(x: float) -> float:
    return -1.0 if x < -1.0 else 1.0 if x > 1.0 else x


def _peak_read_confidence(world: WorldState) -> float:
    """Confidence of the best-informed LIVING witness — the gate for whether
    the room's consensus is allowed to move reputation."""
    best = 0.0
    for _npc_id, rel in living_read_edges(world):
        best = max(best, rel.read_confidence)
    return best


def _nudge_reputation(world: WorldState, consensus: dict[str, float]) -> None:
    """Drift the protagonist's social/professional reputation toward the
    room's consensus read. A small, bounded, contractive nudge layered on
    top of the event-driven reputation — never a replacement. No-op until at
    least one witness knows the protagonist well."""
    if _peak_read_confidence(world) < _REP_NUDGE_MIN_CONFIDENCE:
        return
    rep = world.protagonist().reputation
    social_target = 2.0 * (consensus["warmth"] - 0.5)       # [0,1] -> [-1,1]
    prof_target = 2.0 * (consensus["standing"] - 0.5)
    rep.social = _clamp_rep(rep.social + _REP_NUDGE_RATE * (social_target - rep.social))
    rep.professional = _clamp_rep(
        rep.professional + _REP_NUDGE_RATE * (prof_target - rep.professional)
    )


class NpcCognitionAgent(AgentBase):
    """Floats every salient NPC's read of the protagonist toward a
    vantage-and-trait-biased projection of the protagonist's observable
    truth. Registered after FogOfSelfAgent (so the protagonist's projected
    self-image is fresh for the combo) and SecretsAgent (so discoveries
    land), before the fixed Coherence->Memory->Notifier tail. Silent."""

    name = "npc_cognition"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        prot = world.protagonist()
        pid = prot.id
        truth = objective_character(prot)
        # What the protagonist projects (Fog-of-Self combo) — strangers read
        # the presentation, intimates read the truth.
        presentation = _self_presentation(prot)
        # Hard-evidence holders: NPCs who know a secret about the protagonist.
        secret_holders = {
            h.holder_id for h in world.hooks if h.target_id == pid
        }

        for npc in _salient_npcs(world, max_n=_MAX_READS):
            # _salient_npcs ranks by salience but does NOT drop the dead, so
            # guard here: a dead witness forms no new read (theirs is frozen).
            if npc.death_year is not None:
                continue
            edge = world.graph.get(npc.id, pid)
            if edge is None:
                continue
            knows_secret = npc.id in secret_holders
            bias = _npc_bias(npc.traits, edge)
            target = {ax: _clamp01(truth[ax] + bias[ax]) for ax in READ_AXES}
            if knows_secret:
                # A discovered crime is hard evidence — it raises the danger
                # TARGET and lowers the warmth target, so the EMA converges to
                # a wary-but-DIFFERENTIATED equilibrium (a calm holder lands
                # lower than a paranoid one). Folding it into the target rather
                # than re-shoving the read every tick is what stops every
                # holder from ratcheting to a saturated danger=1/warmth=0.
                target["danger"] = _clamp01(target["danger"] + _SECRET_DANGER_BUMP)
                target["warmth"] = _clamp01(target["warmth"] - _SECRET_WARMTH_DROP)
            # The protagonist's self-presentation sways the target toward the
            # projection — strongly for the under-informed (low confidence),
            # not at all for those who know them well.
            if presentation:
                sway = _PRESENTATION_SWAY * (1.0 - edge.read_confidence)
                for ax in _PRESENTED_AXES:
                    target[ax] = _clamp01(
                        target[ax] + sway * (presentation[ax] - target[ax])
                    )
            evidence = _evidence_strength(edge, knows_secret)
            rate = _BASE_RATE * (0.3 + 0.7 * evidence)

            read = dict(edge.read)
            for ax in READ_AXES:
                current = read.get(ax, _NEUTRAL_PRIOR)
                read[ax] = _clamp01(current + rate * (target[ax] - current))

            edge.read = read
            edge.read_confidence = _clamp01(
                edge.read_confidence + evidence * _CONF_GAIN - _CONF_DECAY
            )

        # Second pass — gossip. Each LIVING read drifts toward the room's
        # consensus, weighted by the NPC's ignorance, so a distorted shared
        # view spreads to the under-informed. A dead witness's read is frozen
        # (living_read_edges excludes them) — no posthumous opinion-drift.
        consensus = consensus_read(world)
        if consensus is not None:
            for _npc_id, rel in living_read_edges(world):
                pull = _GOSSIP_PULL * (1.0 - rel.read_confidence)
                rel.read = {
                    ax: _clamp01(rel.read.get(ax, _NEUTRAL_PRIOR)
                                 + pull * (consensus[ax] - rel.read.get(ax, _NEUTRAL_PRIOR)))
                    for ax in READ_AXES
                }
            # The consensus nudges reputation — the room's sense of you slowly
            # shapes your social/professional standing. NUDGE, not replace.
            _nudge_reputation(world, consensus)
        return []


__all__ = [
    "NpcCognitionAgent",
    "READ_AXES",
    "objective_character",
    "read_of",
    "living_read_edges",
    "consensus_read",
    "read_divergence",
]
