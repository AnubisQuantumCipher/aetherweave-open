"""Release-blocking family and actor-attribution regressions."""
from aetherweave.agents.dating_agent import _eligible_npc_edges, _existing_dating_edges
from aetherweave.models import Character, Relationship, WorldState
from aetherweave.models.family import FamilyTree
from aetherweave.simulation.engine import create_initial_world, default_director, continue_as_child


def _wire(w, parent, child, *, legacy=False):
    for src, dst in ((parent, child), (child, parent)):
        kind = "parent_child" if dst == child or legacy else "child_parent"
        w.graph.upsert(Relationship(from_id=src, to_id=dst,
                     history=[{"kind": kind, "year": w.characters[child].birth_year}]))


def test_real_kinship_blocks_parent_half_sibling_grandparent_and_legacy_romance():
    years = {"p":1980, "mom":1950, "grand":1920, "half":1984, "kid":2002, "unrelated":1970}
    w = WorldState(seed=1, current_year=2025, protagonist_id="p",
                   characters={cid:Character(id=cid,name=cid,birth_year=y,is_protagonist=cid=="p")
                               for cid,y in years.items()})
    for parent,kid in [("grand","mom"),("mom","p"),("mom","half"),("p","kid")]:
        _wire(w,parent,kid,legacy=True)
    for cid in ("grand","half","unrelated"):
        w.graph.upsert(Relationship(from_id="p",to_id=cid))
    # A legacy inappropriate relationship remains recorded but cannot deepen.
    w.graph.get("p","mom").history.append({"kind":"dating"})
    snapshot=w.model_dump(mode="json")
    tree=FamilyTree.from_graph(w.graph, character_ids=w.characters)
    assert tree.parents["p"]=={"mom"}
    assert tree.children["p"]=={"kid"}
    assert tree.siblings_of("p")==["half"]
    assert set(tree.lineage_of("p"))=={"mom","grand"}
    assert [cid for cid,_ in _eligible_npc_edges(w,2025)]==["unrelated"]
    assert _existing_dating_edges(w)==[]
    assert snapshot==w.model_dump(mode="json")


def test_ambiguous_legacy_pair_without_age_evidence_never_invents_ancestry():
    w=create_initial_world(42)
    w.graph.upsert(Relationship(from_id="a",to_id="b",history=[{"kind":"parent_child"}]))
    w.graph.upsert(Relationship(from_id="b",to_id="a",history=[{"kind":"parent_child"}]))
    tree=FamilyTree.from_graph(w.graph,include_id_convention=False)
    assert "a" not in tree.parents and "b" not in tree.parents


def test_32_seed_lifetimes_no_parent_dates_or_reversed_edges():
    # Fixed seed 42 and generational seed 100 are included.
    births=0
    for seed in [42,100,*range(30)]:
        w=create_initial_world(seed)
        for _ in range(110):
            outcome=default_director(w).run_year(None)
            if outcome.death_occurred:
                break
        tree=FamilyTree.from_graph(w.graph,character_ids=w.characters)
        for sibling in w.characters:
            if sibling.startswith("sibling_") and sibling.endswith("_of_"+w.protagonist_id):
                assert tree.excludes_romance(w.protagonist_id,sibling)
        for child,parents in tree.parents.items():
            for parent in parents:
                assert w.characters[parent].birth_year < w.characters[child].birth_year
                assert child not in tree.lineage_of(parent)
        for e in w.event_log:
            if "dating_start" in e.tags:
                assert not any(tree.excludes_romance(w.protagonist_id,cid) for cid in e.involved)
            if e.origin=="agent:family" and "birth" in e.tags:
                births += 1
                assert e.involved[0] in tree.children_of(w.protagonist_id)
        if seed==100:
            living=[cid for cid in tree.children_of(w.protagonist_id) if w.characters[cid].death_year is None]
            if living:
                previous=w.protagonist_id
                continue_as_child(w,living[0])
                assert previous in FamilyTree.from_graph(w.graph,character_ids=w.characters).lineage_of(w.protagonist_id)
    assert births>0
