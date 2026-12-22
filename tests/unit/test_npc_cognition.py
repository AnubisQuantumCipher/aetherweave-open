"""Unit tests for generative-NPC cognition — Step 1 (the read engine).

Pins the SSOT-load-bearing contract: NPCs form a biased model of the
protagonist that diverges from the truth, but the agent (a) stays bounded,
(b) is deterministic, and (c) NEVER mutates a truth ledger OR the edge's
affect scalars (isolation). The gap it opens is the misperception.
"""
from __future__ import annotations

from aetherweave.agents.npc_cognition import (
    READ_AXES,
    NpcCognitionAgent,
    consensus_read,
    objective_character,
    read_divergence,
    read_of,
)
from aetherweave.models import Character, Relationship, TraitVector, WorldState
from aetherweave.models.secrets import Hook
from aetherweave.utils.rng import make_rng


def _factory(ws):
    return lambda c: make_rng(ws.seed, ws.current_year, c)


def _world(seed=1, year=2025):
    prot = Character(id="p", name="P", birth_year=1985, is_protagonist=True)
    return WorldState(seed=seed, current_year=year, protagonist_id="p", characters={"p": prot})


def _add_npc(world, npc_id, *, salience=6.0, affection=30.0, trust=40.0,
             conflict=0.0, respect=20.0, history_len=8, **traits):
    npc = Character(
        id=npc_id, name=npc_id.title(), birth_year=1980,
        is_protagonist=False, traits=TraitVector(**traits),
    )
    world.characters[npc_id] = npc
    hist = [{"year": 2000 + i, "kind": "meet", "delta_aff": 1.0,
             "delta_trust": 1.0, "summary": "x"} for i in range(history_len)]
    # Directed NPC -> protagonist edge (where the read lives).
    world.graph.upsert(Relationship(
        from_id=npc_id, to_id="p", affection=affection, trust=trust,
        conflict=conflict, respect=respect, salience=salience, history=hist,
    ))
    return npc


# ---- objective character (the observable truth) --------------------------

def test_objective_character_bounded_and_neutral_on_blank() -> None:
    prot = _world().protagonist()
    oc = objective_character(prot)
    assert set(oc) == set(READ_AXES)
    assert all(0.0 <= v <= 1.0 for v in oc.values())
    assert oc["warmth"] == 0.5  # no deeds → neutral warmth
    assert oc["danger"] == 0.0  # clean slate → no danger


def test_objective_character_reads_a_cruel_record() -> None:
    w = _world()
    prot = w.protagonist()
    prot.habituation = {"cruelty": 6, "violence": 4}
    oc = objective_character(prot)
    assert oc["warmth"] < 0.2
    assert oc["danger"] > 0.5


# ---- read formation + boundedness ----------------------------------------

def test_read_forms_over_time() -> None:
    w = _world()
    _add_npc(w, "ally")
    assert read_of(w, "ally") == {}  # no read yet
    agent = NpcCognitionAgent()
    for yr in range(2025, 2035):
        w.current_year = yr
        agent.tick(w, yr, _factory(w))
    read = read_of(w, "ally")
    assert set(read) == set(READ_AXES)
    assert all(0.0 <= v <= 1.0 for v in read.values())
    edge = w.graph.get("ally", "p")
    assert edge.read_confidence > 0.0


def test_reads_stay_bounded_over_many_years() -> None:
    w = _world()
    _add_npc(w, "a", affection=90.0)
    _add_npc(w, "b", conflict=80.0, neuroticism=2.0)
    agent = NpcCognitionAgent()
    for yr in range(2025, 2080):
        w.current_year = yr
        agent.tick(w, yr, _factory(w))
        for nid in ("a", "b"):
            edge = w.graph.get(nid, "p")
            assert all(0.0 <= v <= 1.0 for v in edge.read.values())
            assert 0.0 <= edge.read_confidence <= 1.0


# ---- the bias (the core mechanic) ----------------------------------------

def test_agreeable_npc_reads_more_warmth_than_disagreeable() -> None:
    w = _world()
    _add_npc(w, "kindly", agreeableness=2.0)
    _add_npc(w, "sour", agreeableness=-2.0)
    agent = NpcCognitionAgent()
    for yr in range(2025, 2045):
        w.current_year = yr
        agent.tick(w, yr, _factory(w))
    assert read_of(w, "kindly")["warmth"] > read_of(w, "sour")["warmth"]


def test_conflict_edge_reads_more_danger() -> None:
    w = _world()
    _add_npc(w, "friend", affection=80.0, conflict=0.0)
    _add_npc(w, "foe", affection=-80.0, conflict=80.0, neuroticism=1.5)
    agent = NpcCognitionAgent()
    for yr in range(2025, 2045):
        w.current_year = yr
        agent.tick(w, yr, _factory(w))
    assert read_of(w, "foe")["danger"] > read_of(w, "friend")["danger"]


def test_secret_discovery_raises_danger_lowers_warmth() -> None:
    # Two identical NPCs; one holds a secret about the protagonist. The
    # holder must read MORE danger and LESS warmth than the one who doesn't —
    # the discovery shoves their read, but proportionally (not to a fixed
    # floor), so temperament still differentiates them.
    w = _world()
    _add_npc(w, "holder", affection=10.0)
    _add_npc(w, "stranger", affection=10.0)
    w.hooks = [Hook(id="h1", holder_id="holder", target_id="p",
                    secret_id="s1", acquired_year=2025)]
    agent = NpcCognitionAgent()
    for yr in range(2025, 2032):
        w.current_year = yr
        agent.tick(w, yr, _factory(w))
    held = read_of(w, "holder")
    plain = read_of(w, "stranger")
    assert held["danger"] > plain["danger"]
    assert held["warmth"] < plain["warmth"]


# ---- isolation (the SSOT guarantee) --------------------------------------

def test_agent_only_writes_reads_never_truth_or_affect() -> None:
    w = _world()
    prot = w.protagonist()
    prot.habituation = {"kindness": 3, "cruelty": 1}
    prot.karma = 12.0
    npc = _add_npc(w, "watcher", affection=40.0, trust=55.0, conflict=10.0,
                   respect=30.0)
    edge = w.graph.get("watcher", "p")
    before = {
        "habituation": dict(prot.habituation),
        "karma": prot.karma,
        "criminal_history": list(prot.criminal_history),
        "affection": edge.affection,
        "trust": edge.trust,
        "conflict": edge.conflict,
        "respect": edge.respect,
        "salience": edge.salience,
        "romance": edge.romance,
    }
    agent = NpcCognitionAgent()
    for yr in range(2025, 2040):
        w.current_year = yr
        agent.tick(w, yr, _factory(w))
    # The read moved...
    assert edge.read != {}
    # ...but no truth ledger and no affect scalar changed.
    assert dict(prot.habituation) == before["habituation"]
    assert prot.karma == before["karma"]
    assert list(prot.criminal_history) == before["criminal_history"]
    assert edge.affection == before["affection"]
    assert edge.trust == before["trust"]
    assert edge.conflict == before["conflict"]
    assert edge.respect == before["respect"]
    assert edge.salience == before["salience"]
    assert edge.romance == before["romance"]


def test_agent_emits_no_events() -> None:
    w = _world()
    _add_npc(w, "x")
    assert NpcCognitionAgent().tick(w, 2025, _factory(w)) == []


# ---- consensus + divergence ----------------------------------------------

def test_consensus_and_divergence_empty_when_no_reads() -> None:
    w = _world()
    assert consensus_read(w) is None
    assert read_divergence(w) == 0.0


def test_consensus_aggregates_reads_and_divergence_bounded() -> None:
    w = _world()
    _add_npc(w, "a")
    _add_npc(w, "b", agreeableness=-1.0)
    agent = NpcCognitionAgent()
    for yr in range(2025, 2045):
        w.current_year = yr
        agent.tick(w, yr, _factory(w))
    cons = consensus_read(w)
    assert cons is not None
    assert set(cons) == set(READ_AXES)
    assert all(0.0 <= v <= 1.0 for v in cons.values())
    assert 0.0 <= read_divergence(w) <= 1.0


# ---- determinism ----------------------------------------------------------

# ---- Step 2: the read drives the expose-vs-blackmail decision ------------

def test_read_disposition_shift_direction() -> None:
    from aetherweave.agents.secrets_agent import _read_disposition_shift
    w = _world()
    _add_npc(w, "h")
    edge = w.graph.get("h", "p")
    assert _read_disposition_shift(w, "h", "p") == 0.0  # no read → no shift
    edge.read = {"danger": 0.9, "warmth": 0.1, "reliability": 0.5, "standing": 0.5}
    assert _read_disposition_shift(w, "h", "p") < 0.0   # toward exposure
    edge.read = {"danger": 0.1, "warmth": 0.9, "reliability": 0.5, "standing": 0.5}
    assert _read_disposition_shift(w, "h", "p") > 0.0   # toward blackmail


def _hook_outcomes(read: dict, seeds: int = 30) -> dict:
    """Run the SecretsAgent hook-use across seeds for a holder with a fixed
    read + mildly-positive affection (truth-default would blackmail), and
    count exposures vs blackmails."""
    import collections

    from aetherweave.agents.secrets_agent import SecretsAgent
    from aetherweave.models.secrets import Hook, Secret

    tally: collections.Counter = collections.Counter()
    for seed in range(seeds):
        prot = Character(id="p", name="P", birth_year=1985, is_protagonist=True)
        prot.finances.liquid_savings = 50000.0
        npc = Character(id="h", name="H", birth_year=1980, is_protagonist=False)
        w = WorldState(seed=seed, current_year=2030, protagonist_id="p",
                       characters={"p": prot, "h": npc})
        rel = Relationship(from_id="h", to_id="p", affection=8.0, salience=5.0)
        rel.read = dict(read)
        w.graph.upsert(rel)
        w.secrets = [Secret(id="s1", subject_id="p", kind="uncaught_crime",
                            severity=0.6, origin_year=2025, source_event_kind="fraud")]
        w.hooks = [Hook(id="hk1", holder_id="h", target_id="p", secret_id="s1",
                        strength="strong", acquired_year=2028)]
        for e in SecretsAgent()._use_hooks(w, 2030, make_rng(seed, 2030, "secrets")):
            if "blackmail" in e.tags:
                tally["blackmail"] += 1
            if "exposure" in e.tags:
                tally["expose"] += 1
    return dict(tally)


def test_misread_as_dangerous_flips_blackmail_to_exposure() -> None:
    # Identical affection (+0.08 → blackmail under truth). The holder who
    # reads the protagonist as SAFE blackmails; the one who reads DANGER
    # exposes. Belief, not truth, drives the knife.
    safe = _hook_outcomes({"danger": 0.1, "warmth": 0.9, "reliability": 0.7, "standing": 0.5})
    dangerous = _hook_outcomes({"danger": 0.95, "warmth": 0.1, "reliability": 0.3, "standing": 0.5})
    assert safe.get("blackmail", 0) > 0 and safe.get("expose", 0) == 0
    assert dangerous.get("expose", 0) > 0 and dangerous.get("blackmail", 0) == 0


# ---- Step 3: gossip propagation + reputation nudge -----------------------

def test_gossip_homogenizes_divergent_reads() -> None:
    # Two NPCs reading the protagonist very differently converge over time as
    # the under-confident one absorbs the room's consensus (gossip).
    w = _world()
    _add_npc(w, "loud", salience=9.0, history_len=8)   # will be confident
    _add_npc(w, "fresh", salience=2.0, history_len=0)  # stays under-informed
    loud = w.graph.get("loud", "p")
    fresh = w.graph.get("fresh", "p")
    loud.read = {"warmth": 0.9, "reliability": 0.9, "standing": 0.9, "danger": 0.1}
    loud.read_confidence = 0.9
    fresh.read = {"warmth": 0.1, "reliability": 0.1, "standing": 0.1, "danger": 0.9}
    fresh.read_confidence = 0.05
    gap0 = abs(loud.read["warmth"] - fresh.read["warmth"])
    agent = NpcCognitionAgent()
    for yr in range(2025, 2035):
        w.current_year = yr
        agent.tick(w, yr, _factory(w))
    gap1 = abs(loud.read["warmth"] - fresh.read["warmth"])
    assert gap1 < gap0  # the reads converged — gossip spread the consensus


def test_warm_consensus_lifts_reputation() -> None:
    # A roomful of agreeable NPCs who halo the protagonist warm slowly lifts
    # social reputation toward the consensus (a NUDGE on top of events).
    w = _world()
    for i in range(4):
        _add_npc(w, f"fan{i}", affection=80.0, agreeableness=2.0, salience=8.0)
    start = w.protagonist().reputation.social
    agent = NpcCognitionAgent()
    for yr in range(2025, 2060):
        w.current_year = yr
        agent.tick(w, yr, _factory(w))
    rep = w.protagonist().reputation
    assert rep.social > start                 # the room lifted it
    assert -1.0 <= rep.social <= 1.0          # ...but stayed bounded
    assert -1.0 <= rep.professional <= 1.0


def test_reputation_not_nudged_without_a_confident_witness() -> None:
    # A single fleeting, low-salience contact never sets your standing.
    w = _world()
    _add_npc(w, "stranger", salience=0.6, history_len=0, affection=5.0)
    before = w.protagonist().reputation.social
    agent = NpcCognitionAgent()
    # One tick: confidence is far below the nudge gate → reputation untouched.
    agent.tick(w, 2025, _factory(w))
    assert w.protagonist().reputation.social == before


# ---- Step 4: the Fog-of-Self combo ---------------------------------------

def _stranger_warmth_read(self_image: dict, seed_confidence: float) -> float:
    """One tick of an NPC reading a truly-cold protagonist who projects a
    given self_image, with the NPC starting at a given confidence."""
    prot = Character(id="p", name="P", birth_year=1985, is_protagonist=True)
    prot.habituation = {"cruelty": 4, "kindness": 1}  # truly cold
    prot.self_image = dict(self_image)
    npc = Character(id="n", name="N", birth_year=1980, is_protagonist=False)
    w = WorldState(seed=1, current_year=2030, protagonist_id="p",
                   characters={"p": prot, "n": npc})
    rel = Relationship(from_id="n", to_id="p", affection=20.0, salience=4.0,
                       history=[{"year": 2000, "kind": "m", "delta_aff": 1.0,
                                 "delta_trust": 1.0, "summary": "x"}])
    rel.read_confidence = seed_confidence
    w.graph.upsert(rel)
    NpcCognitionAgent().tick(w, 2030, _factory(w))
    return w.graph.get("n", "p").read["warmth"]


def test_self_deception_sells_to_strangers_but_not_intimates() -> None:
    honest_stranger = _stranger_warmth_read({"warmth": 0.2, "control": 0.5, "virtue": 0.2}, 0.0)
    deluded_stranger = _stranger_warmth_read({"warmth": 0.95, "control": 0.9, "virtue": 0.9}, 0.0)
    deluded_intimate = _stranger_warmth_read({"warmth": 0.95, "control": 0.9, "virtue": 0.9}, 0.95)
    # A protagonist who believes their own warmth projects it — a stranger
    # reads them warmer than the same cold truth honestly presented.
    assert deluded_stranger > honest_stranger
    # But someone who knows them well isn't swayed by the projection.
    assert deluded_stranger > deluded_intimate


# ---- review hardening (regressions) -------------------------------------

def test_clamp01_is_nan_safe() -> None:
    from aetherweave.agents.npc_cognition import _clamp01
    assert _clamp01(float("nan")) == 0.0   # NaN fails closed to the floor
    assert _clamp01(-5.0) == 0.0
    assert _clamp01(5.0) == 1.0
    assert _clamp01(0.5) == 0.5


def test_standing_independent_of_reputation() -> None:
    # objective_character is the TRUTH baseline; it must not read reputation
    # (which the agent itself nudges) or the read→reputation→standing loop
    # would contaminate read_divergence.
    w = _world()
    p = w.protagonist()
    base = objective_character(p)["standing"]
    p.reputation.professional = 1.0
    p.reputation.social = 1.0
    assert objective_character(p)["standing"] == base


def test_secret_holders_stay_differentiated_by_temperament() -> None:
    # The HIGH review finding: the secret bump must not ratchet every holder
    # to a saturated danger=1/warmth=0. Two holders of opposite temperament,
    # both knowing a secret, must end DISTINCT after a long time.
    def hold(neuro, agree):
        w = _world()
        _add_npc(w, "h", affection=15.0, neuroticism=neuro, agreeableness=agree)
        w.hooks = [Hook(id="hk", holder_id="h", target_id="p", secret_id="s",
                        acquired_year=2025)]
        agent = NpcCognitionAgent()
        for yr in range(2025, 2055):
            w.current_year = yr
            agent.tick(w, yr, _factory(w))
        return read_of(w, "h")
    calm = hold(-2.0, 2.0)
    paranoid = hold(2.0, -2.0)
    assert abs(calm["danger"] - paranoid["danger"]) > 0.05   # differentiated
    assert calm["danger"] < 0.999 and paranoid["danger"] < 0.999  # not saturated


def test_dead_npc_read_is_frozen_and_excluded() -> None:
    w = _world()
    alive = _add_npc(w, "alive", salience=6.0)
    dead = _add_npc(w, "dead", salience=6.0)
    w.characters["dead"].death_year = 2010
    de = w.graph.get("dead", "p")
    de.read = {"warmth": 0.95, "reliability": 0.95, "standing": 0.95, "danger": 0.05}
    de.read_confidence = 0.8
    frozen = dict(de.read)
    agent = NpcCognitionAgent()
    for yr in range(2025, 2035):
        w.current_year = yr
        agent.tick(w, yr, _factory(w))
    # The dead NPC's read never moved (no posthumous opinion-drift)...
    assert w.graph.get("dead", "p").read == frozen
    # ...and they're absent from the living consensus surface.
    from aetherweave.agents.npc_cognition import living_read_edges
    living_ids = {nid for nid, _ in living_read_edges(w)}
    assert "dead" not in living_ids and "alive" in living_ids


def test_reads_are_deterministic() -> None:
    def run():
        w = _world(seed=7)
        _add_npc(w, "a", agreeableness=1.5)
        _add_npc(w, "b", conflict=40.0)
        agent = NpcCognitionAgent()
        for yr in range(2025, 2050):
            w.current_year = yr
            agent.tick(w, yr, _factory(w))
        return {nid: read_of(w, nid) for nid in ("a", "b")}
    assert run() == run()
