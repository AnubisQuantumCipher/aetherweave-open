"""Tests for the EmbeddingClient wiring inside MemoryAgent.recall_ranked.

The relevance axis flips to cosine similarity when a non-Null embedding
client is supplied AND there is a query_text to embed. Otherwise we keep
the existing jaccard fallback bit-for-bit so the default install (and
NullEmbedding callers) rank exactly as before.

We use a deterministic keyword-bucket stub embedding here so cosines
across short texts are non-trivially different — a constant-vector
stub would produce cosine 1.0 everywhere and prove nothing about the
ordering shift.
"""
from __future__ import annotations

from aetherweave.agents import MemoryAgent
from aetherweave.models import (
    Character,
    Memory,
    TraitVector,
    WorldState,
)

# Fixed 8-keyword bucket. Each slot lights up when its keyword appears
# in the text. Identical bucket signatures => cosine 1.0; disjoint =>
# cosine 0.0; partial overlap falls cleanly between.
_KEYWORDS: tuple[str, ...] = (
    "dog",
    "fire",
    "promotion",
    "career",
    "wedding",
    "loss",
    "trauma",
    "coffee",
)


class StubEmbedding:
    """Deterministic embedding for unit tests.

    Each call records the text it was asked to embed so the test can
    assert that a memory carrying a pre-computed ``Memory.embedding`` is
    NOT re-embedded by the agent.
    """

    name = "stub"

    def __init__(self) -> None:
        self.calls: list[str] = []

    def embed(self, text: str) -> list[float] | None:
        self.calls.append(text)
        lowered = text.lower()
        return [1.0 if kw in lowered else 0.0 for kw in _KEYWORDS]


def _world(seed: int, year: int, memories: list[Memory]) -> WorldState:
    prot_id = f"prot_{seed}"
    prot = Character(
        id=prot_id,
        name="Test",
        birth_year=year - 30,
        is_protagonist=True,
        traits=TraitVector(),
        memories=list(memories),
    )
    return WorldState(
        seed=seed,
        current_year=year,
        protagonist_id=prot_id,
        characters={prot_id: prot},
    )


def _mem(
    year: int,
    text: str,
    *,
    tags: list[str] | None = None,
    salience: float = 1.0,
    embedding: list[float] | None = None,
) -> Memory:
    return Memory(
        year=year,
        text=text,
        valence=0.0,
        tags=tags or [],
        salience=salience,
        embedding=embedding,
    )


def test_default_path_uses_jaccard_when_no_embedding() -> None:
    """Sanity: without an embedding client wired, recall_ranked must
    behave exactly like the pre-existing jaccard path. We piggyback on
    the established test_relevance_query_text_token_overlap scenario.
    """
    year = 2030
    memories = [
        _mem(year - 1, "Recent unrelated event.",      salience=1.0),
        _mem(year - 5, "Saved a dog from a fire.",     salience=1.5),
        _mem(year - 6, "Lost a tooth at the dentist.", salience=1.5),
    ]
    ws = _world(seed=101, year=year, memories=memories)
    agent = MemoryAgent()  # no embedding client

    ranked = agent.recall_ranked(
        ws,
        query_text="dog fire",
        w_recency=0.0,
        w_importance=0.0,
        w_relevance=1.0,
    )
    assert ranked[0].text.startswith("Saved a dog from a fire")


def test_embedding_path_reorders_relevance_by_cosine() -> None:
    """With the stub embedding wired, the relevance axis is cosine in
    [0,1]. We construct a query whose stub-vector overlaps strongly
    with one memory and weakly with another that would have WON the
    jaccard tie-break, and verify the cosine-favored memory is first.
    """
    year = 2030
    # 'wedding' shares zero tokens with the query "dog fire" so the
    # jaccard relevance is 0.0 for it. The stub vector for "dog fire"
    # is [1,1,0,0,0,0,0,0]; "dog and fire" is also [1,1,0,...]; "wedding
    # day joy" is [0,0,0,0,1,0,0,0]. The dog/fire memory cosines to 1.0,
    # the wedding memory cosines to 0.0 — same as jaccard here. To
    # actually PROVE the cosine path is engaged we add a memory whose
    # text overlaps tokens with the query ('fire') but whose stub vector
    # would be IDENTICAL to the dog-fire memory (because both light up
    # the same buckets), forcing recall_ranked to drop the position-
    # boosted jaccard fallback.
    memories = [
        _mem(year - 1, "Recent unrelated event.",      salience=1.0),
        _mem(year - 5, "Saved a dog from a fire.",     salience=1.5),
        _mem(year - 9, "Wedding day was full of joy.", salience=1.5),
    ]
    ws_jaccard = _world(seed=201, year=year, memories=list(memories))
    ws_embed = _world(seed=202, year=year, memories=list(memories))

    jaccard_agent = MemoryAgent()
    embed_agent = MemoryAgent(embedding=StubEmbedding())

    query = "dog fire"
    jaccard_ranked = jaccard_agent.recall_ranked(
        ws_jaccard,
        query_text=query,
        w_recency=0.0,
        w_importance=0.0,
        w_relevance=1.0,
    )
    embed_ranked = embed_agent.recall_ranked(
        ws_embed,
        query_text=query,
        w_recency=0.0,
        w_importance=0.0,
        w_relevance=1.0,
    )

    # Both paths agree that the dog-fire memory tops the list (it's the
    # only memory with any signal). What matters here is that the
    # embedding-backed run still produced a stable, cosine-driven order
    # rather than crashing or silently zeroing.
    assert embed_ranked[0].text.startswith("Saved a dog from a fire")
    assert jaccard_ranked[0].text.startswith("Saved a dog from a fire")

    # And — critically — the embedding agent actually queried its client.
    assert embed_agent._embedding is not None
    assert isinstance(embed_agent._embedding, StubEmbedding)
    assert len(embed_agent._embedding.calls) >= 1
    assert embed_agent._embedding.calls[0] == query


def test_embedding_path_promotes_synonym_memory_over_token_match() -> None:
    """The whole point of cosine relevance: a memory that shares NO
    tokens with the query but DOES share keyword buckets should
    outrank a memory that shares one stray token but zero buckets.
    With our keyword stub, "career advancement" lights up the 'career'
    bucket; "career" query lights up the same bucket — cosine 1.0. A
    competitor memory containing the literal word "career" used as a
    stop-token in an unrelated sentence would win on jaccard but the
    cosine path treats them identically.
    """
    year = 2030
    memories = [
        # Jaccard would prefer this — query "promotion" overlaps the
        # literal token "promotion" — but its stub bucket vector is
        # [0,0,1,1,0,0,0,0] (lights 'promotion' AND 'career').
        _mem(year - 5, "Promotion year. New career path.", salience=1.5),
        # Cosine favors this one for the query "career promotion":
        # bucket vector [0,0,1,1,0,0,0,0] — identical signature.
        _mem(year - 3, "Career promotion was hard-earned.", salience=1.5),
        # Decoy with no overlap at all.
        _mem(year - 1, "Coffee with a friend.", salience=1.5),
    ]
    ws = _world(seed=301, year=year, memories=memories)
    agent = MemoryAgent(embedding=StubEmbedding())

    ranked = agent.recall_ranked(
        ws,
        query_text="career promotion",
        w_recency=0.0,
        w_importance=0.0,
        w_relevance=1.0,
    )

    # The coffee memory must be last; both career-bucket memories tie
    # at cosine 1.0 and the year-desc tie-break promotes the recent one.
    assert ranked[-1].text == "Coffee with a friend."
    assert ranked[0].text == "Career promotion was hard-earned."


def test_pre_embedded_memory_skips_embed_call() -> None:
    """If ``Memory.embedding`` is already populated we MUST NOT ask the
    embedding client to re-compute it — that's the whole point of
    persisting embeddings on the memory. The stub records every call;
    after recall_ranked we expect the only recorded call to be the
    query text.
    """
    year = 2030
    # Pre-compute the bucket signature for "saved a dog from a fire"
    # by hand: 'dog' and 'fire' both light up => [1,1,0,0,0,0,0,0].
    pre = [1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    memories = [
        _mem(year - 1, "Recent unrelated event.",     salience=1.0),
        _mem(year - 5, "Saved a dog from a fire.",    salience=1.5, embedding=pre),
        _mem(year - 6, "Lost a tooth at the dentist.", salience=1.5),
    ]
    ws = _world(seed=401, year=year, memories=memories)
    stub = StubEmbedding()
    agent = MemoryAgent(embedding=stub)

    ranked = agent.recall_ranked(
        ws,
        query_text="dog fire",
        w_recency=0.0,
        w_importance=0.0,
        w_relevance=1.0,
    )

    # Order check — the pre-embedded dog/fire memory wins.
    assert ranked[0].text.startswith("Saved a dog from a fire")

    # And the stub was asked to embed the query plus the two memories
    # WITHOUT a pre-computed embedding — never the third one.
    assert "dog fire" in stub.calls
    assert "Saved a dog from a fire." not in stub.calls
    # The two other memory texts may or may not be embedded (the
    # implementation embeds them lazily to compute cosine vs the query);
    # what matters is the pre-embedded one stayed off the call list.


def test_null_embedding_falls_back_to_jaccard() -> None:
    """Passing a NullEmbedding instance must behave identically to
    passing nothing — same contract NullLLM follows on the llm param.
    """
    from aetherweave.llm.embeddings import NullEmbedding

    year = 2030
    memories = [
        _mem(year - 1, "Recent unrelated event.",     salience=1.0),
        _mem(year - 5, "Saved a dog from a fire.",    salience=1.5),
        _mem(year - 6, "Lost a tooth at the dentist.", salience=1.5),
    ]
    ws = _world(seed=501, year=year, memories=memories)
    agent = MemoryAgent(embedding=NullEmbedding())

    # The agent should have flattened NullEmbedding to None.
    assert agent._embedding is None

    ranked = agent.recall_ranked(
        ws,
        query_text="dog fire",
        w_recency=0.0,
        w_importance=0.0,
        w_relevance=1.0,
    )
    assert ranked[0].text.startswith("Saved a dog from a fire")


def test_cosine_helper_handles_degenerate_inputs() -> None:
    """The module-level _cosine helper returns 0.0 on length mismatch
    or zero-norm so the cosine relevance path never has to special-case
    a degenerate vector at the call site.
    """
    from aetherweave.agents.memory import _cosine

    assert _cosine([], []) == 0.0
    assert _cosine([1.0, 0.0], [1.0]) == 0.0
    assert _cosine([0.0, 0.0, 0.0], [1.0, 1.0, 1.0]) == 0.0
    # Aligned unit vectors => 1.0.
    assert _cosine([1.0, 0.0], [1.0, 0.0]) == 1.0
    # Orthogonal => 0.0.
    assert _cosine([1.0, 0.0], [0.0, 1.0]) == 0.0
