"""MemoryAgent — hierarchical autobiographical memory for the protagonist.

Three layers, all derived from the single authoritative ``prot.memories``
list on the protagonist Character (so we keep one source of truth and
nothing to re-sync after save/load):

  1. Short-term — a sliding window of the last ~5 years of Memory rows.
     Prompt-sized; intended as immediate context for the NarrativeWeaver
     and any LLM call that wants "what was just happening?".
  2. Episodic — the full append-only Memory log. Equivalent to
     ``prot.memories``; the agent never trims it. Salience may grow with
     the absolute valence of new entries, but is capped at
     ``_SALIENCE_CAP`` so a single dramatic year can't dominate forever.
  3. Semantic — a lazy ``dict[tag, list[Memory]]`` index built on
     demand from episodic. Cached on the agent instance; invalidated
     when ``tick`` appends new memories.

On each tick, MemoryAgent scans events emitted THIS year (via
``world.event_log`` filtered by year — the Director appends every
agent's events as they arrive, same convention ConsequenceAgent uses)
and appends one Memory per event. Memory text is a short summary
derived from the event title + description. Valence is inferred from
the same tag table the consequence agent uses, but kept local here so
the modules stay independent.

Determinism: no random draws are required (memory writing is a
deterministic function of the event log). The agent still accepts
``rng_factory`` to satisfy the LifeAgent protocol, and uses a single
``rng_factory("memory")`` draw only for future-proofing (currently
unused — the seeded RNG is read once so callers see the category
registered as expected).

Recall API:
    agent.recall(world, *, max_items=8, tags=None, recency_window=20)
returns a freshly sorted list[Memory], most-salient-first within the
recency window. Tag filter is OR-semantics across the supplied tags
(any-tag-matches), matching how an LLM prompt would say "give me any
relevant career or family memories".
"""
from __future__ import annotations

import math
import re
from collections import defaultdict
from typing import Iterable

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.llm.client import NULL_STUB, LLMClient, NullLLM
from aetherweave.llm.embeddings import EmbeddingClient, NullEmbedding
from aetherweave.models import Event, Memory, WorldState

# Salience cap so a single dramatic year can't crowd out everything else
# when recall sorts by salience. ``_BASE_SALIENCE`` is the floor every
# new memory starts at; |valence| stacks on top, then we clamp.
_BASE_SALIENCE = 1.0
_SALIENCE_CAP = 3.5

# Short-term window in years. Five matches the "last ~5 years" spec —
# wide enough to cover a typical decision arc, narrow enough to fit a
# prompt without summarisation pressure.
_SHORT_TERM_YEARS = 5

# Stanford generative-agents retrieval — decay half-life for the
# recency axis. Ten years means a memory's recency weight halves every
# decade; chosen to balance childhood-formative against last-year
# salience without dominating either.
_RECENCY_HALF_LIFE_YEARS = 10.0

# Fog of Self: how hard full distortion suppresses a maximally-negative
# memory's recall score. At distortion=1, valence=-1, a memory's score is
# multiplied by (1 - this) — it sinks but is never erased.
_RECALL_NEG_SUPPRESS = 0.8

# Token splitter for relevance jaccard. We split on any non-word run so
# punctuation never pollutes the token set.
_TOKEN_SPLIT = re.compile(r"\W+")

# First-integer matcher used to parse an LLM importance reply. The model
# is asked for a 1-10 score; we accept any leading or embedded integer
# (e.g. "Importance: 9", "9/10", "I'd say 7") and clamp downstream.
_INT_SCAN = re.compile(r"-?\d+")

# Reflection synthesis is cropped so a hallucinatory paragraph can't
# blow up a single Memory.text field — keep the contract close to the
# deterministic concatenation length.
_REFLECTION_CHAR_CAP = 200

# Tag-driven valence — mirrors the consequence agent's table so a
# 'trauma' memory reads negative and a 'promo' memory reads positive.
# Kept local on purpose: MemoryAgent must not import ConsequenceAgent
# (no agent-to-agent coupling beyond the world state).
_TAG_VALENCE: tuple[tuple[str, float], ...] = (
    ("trauma",      -0.80),
    ("loss",        -0.65),
    ("scandal",     -0.60),
    ("fire",        -0.55),
    ("diagnosis",   -0.50),
    ("divorce",     -0.50),
    ("crime",       -0.70),
    ("achievement",  0.55),
    ("promo",        0.50),
    ("marriage",     0.65),
    ("hire",         0.30),
    ("pivot",        0.15),
    ("romance",      0.45),
)

# Category-level fallback valence when no tag matches.
_CATEGORY_DEFAULT_VALENCE: dict[str, float] = {
    "health":   -0.20,
    "career":    0.10,
    "social":    0.05,
    "family":    0.15,
    "world":     0.00,
    "chaos":    -0.40,
    "decision":  0.00,
}


class MemoryAgent(AgentBase):
    """Owns the protagonist's autobiographical memory layers.

    The agent is stateful across ticks ONLY in the sense that the
    semantic index is cached on the instance for fast repeat recall.
    Episodic state itself lives on ``prot.memories`` (Pydantic-managed,
    serialised with the world), so the agent can be reconstructed at
    any time without loss.
    """

    name = "memory"

    def __init__(
        self,
        llm: LLMClient | None = None,
        embedding: EmbeddingClient | None = None,
    ) -> None:
        super().__init__()
        # Lazy semantic index: tag -> list[Memory]. Invalidated by setting
        # back to None whenever tick appends. None means "rebuild on next
        # access"; an empty dict means "rebuilt, nothing matched".
        self._semantic_index: dict[str, list[Memory]] | None = None
        # Track how many memories we've already summarised so a recall
        # called mid-tick doesn't re-summarise.
        self._last_indexed_count: int = 0
        # NullLLM is treated as "no client" — the parser pattern in
        # llm/intent.py established the contract that callers can pass
        # NullLLM safely and the agent silently stays on the rules path.
        self._llm: LLMClient | None = None if isinstance(llm, NullLLM) else llm
        # Same convention for embeddings — NullEmbedding flattens to None
        # so the relevance path stays on the jaccard fallback unchanged.
        self._embedding: EmbeddingClient | None = (
            None if isinstance(embedding, NullEmbedding) else embedding
        )

    # ------------------------------------------------------------------
    # Tick — append one Memory per current-year event
    # ------------------------------------------------------------------

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        # Reserve the category in the RNG schedule even though we don't
        # draw from it yet — keeps category accounting consistent if a
        # future revision adds (e.g.) probabilistic salience boost.
        _ = rng_factory("memory")
        prot = world.protagonist()

        for ev in world.event_log:
            if ev.year != year:
                continue
            # Skip events the protagonist isn't actually a part of.
            # Empty ``involved`` means the protagonist IS the subject
            # (same convention SocialAgent uses for gossip filtering).
            if ev.involved and prot.id not in ev.involved:
                continue
            if self._already_remembered(prot.memories, ev, year):
                continue
            prot.memories.append(self._summarise_event(ev, year))

        # New entries invalidate the semantic cache.
        if len(prot.memories) != self._last_indexed_count:
            self._semantic_index = None
            self._last_indexed_count = len(prot.memories)

        # After this year's events have been written, give the agent a
        # chance to synthesise a reflection memory from the recent window.
        # maybe_reflect handles its own idempotency and cache invalidation.
        self.maybe_reflect(world, year)
        return []

    # ------------------------------------------------------------------
    # Layer accessors
    # ------------------------------------------------------------------

    def short_term(self, world: WorldState, *, window_years: int = _SHORT_TERM_YEARS) -> list[Memory]:
        """Return memories from the last ``window_years`` years, ordered
        oldest-first so they read naturally in a prompt. Defaults to
        five years per the spec.
        """
        prot = world.protagonist()
        if not prot.memories:
            return []
        # Anchor on the most recent memory year so we still produce
        # something useful when the world clock hasn't advanced.
        latest_year = max(m.year for m in prot.memories)
        cutoff = latest_year - window_years
        return [m for m in prot.memories if m.year >= cutoff]

    def episodic(self, world: WorldState) -> list[Memory]:
        """Return the full episodic log. Reference — not a copy — so
        callers see future appends without re-fetching.
        """
        return world.protagonist().memories

    def semantic(self, world: WorldState) -> dict[str, list[Memory]]:
        """Return the tag -> memories index, rebuilding it lazily.

        Rebuilding is cheap (one pass over episodic) so we never try to
        do delta updates — invalidate-on-tick + rebuild-on-read keeps
        the contract obvious and correct.
        """
        if self._semantic_index is None:
            self._rebuild_semantic_index(world)
        # The rebuild path always populates the index.
        assert self._semantic_index is not None
        return self._semantic_index

    # ------------------------------------------------------------------
    # Recall API
    # ------------------------------------------------------------------

    def recall(
        self,
        world: WorldState,
        *,
        max_items: int = 8,
        tags: Iterable[str] | None = None,
        recency_window: int = 20,
    ) -> list[Memory]:
        """Return up to ``max_items`` memories, most-salient-first.

        Filtering rules (applied in order):
          1. Recency: drop anything older than ``recency_window`` years
             from the current world year. A window of 0 disables the
             filter (returns everything).
          2. Tags: if supplied, keep only memories that share at least
             one tag with the query (OR semantics across the query
             tags). Empty iterable behaves identically to ``None``.
          3. Sort by salience descending, then by year descending as a
             stable tie-breaker (recent memories win when salience
             matches — which it often does at the cap).
        """
        prot = world.protagonist()
        if not prot.memories:
            return []

        query_tags = set(tags) if tags else set()
        # Empty iterables short-circuit to "no tag filter" so callers can
        # safely pass a list comprehension that might be empty.
        if recency_window > 0:
            cutoff = world.current_year - recency_window
            candidates = [m for m in prot.memories if m.year >= cutoff]
        else:
            candidates = list(prot.memories)

        if query_tags:
            candidates = [m for m in candidates if query_tags & set(m.tags)]

        candidates.sort(key=lambda m: (m.salience, m.year), reverse=True)
        return candidates[:max_items]

    def recall_ranked(
        self,
        world: WorldState,
        *,
        query_tags: Iterable[str] | None = None,
        query_text: str | None = None,
        max_items: int = 8,
        w_recency: float = 1.0,
        w_importance: float = 1.0,
        w_relevance: float = 1.0,
        current_year: int | None = None,
        distortion: float = 0.0,
    ) -> list[Memory]:
        """Stanford generative-agents retrieval: recency × importance × relevance.

        Each axis is computed per-memory then min-max normalised across the
        candidate pool before being combined with the supplied weights.
        Min-max normalisation is what lets a caller tune one axis without
        the others crowding the score — the raw values live on incompatible
        scales (recency is exponential decay, relevance is jaccard 0..1,
        importance is salience / cap).
        """
        prot = world.protagonist()
        if not prot.memories:
            return []

        anchor_year = current_year if current_year is not None else world.current_year
        q_tags = set(query_tags) if query_tags else set()
        q_tokens = _tokenize(query_text) if query_text else set()

        # Embedding path activates only when a client is wired AND we
        # have a query text to embed. Falling through to jaccard on a
        # null query vector keeps determinism on the default install.
        q_vec: list[float] | None = None
        if self._embedding is not None and query_text:
            q_vec = self._embedding.embed(query_text)

        candidates = list(prot.memories)
        raw_recency: list[float] = []
        raw_importance: list[float] = []
        raw_relevance: list[float] = []
        for m in candidates:
            age = max(0, anchor_year - m.year)
            raw_recency.append(math.exp(-age / _RECENCY_HALF_LIFE_YEARS))
            raw_importance.append(m.salience / _SALIENCE_CAP)
            raw_relevance.append(
                self._memory_relevance(m, q_tags, q_tokens, q_vec)
            )

        rec_n = _min_max_normalise(raw_recency)
        imp_n = _min_max_normalise(raw_importance)
        rel_n = _min_max_normalise(raw_relevance)

        # Fog of Self: rosy retrospection. Under distortion (the caller's
        # self_fog), negative-valence memories are down-weighted so a
        # self-deluded protagonist's recall surfaces the flattering subset.
        # This biases SELECTION only — every memory stays real and immutable
        # in prot.memories, and a low-fog query still returns the dark ones.
        scored = [
            (
                (
                    w_recency * rec_n[i]
                    + w_importance * imp_n[i]
                    + w_relevance * rel_n[i]
                )
                * (1.0 - distortion * max(0.0, -candidates[i].valence) * _RECALL_NEG_SUPPRESS),
                candidates[i],
            )
            for i in range(len(candidates))
        ]
        # Stable secondary sort by year desc so equal scores prefer recent
        # memories — matches the existing recall() tie-break convention.
        scored.sort(key=lambda pair: (pair[0], pair[1].year), reverse=True)
        return [m for _, m in scored[:max_items]]

    def maybe_reflect(
        self,
        world: WorldState,
        year: int,
        *,
        importance_window_years: int = 3,
        threshold: float = 10.0,
    ) -> Memory | None:
        """Stanford-style reflection: when accumulated salience in the
        recent window crosses ``threshold``, synthesise a single
        "Reflection" memory built from the top-3 salient sources.

        Idempotent within a year: if a reflection already exists at
        ``year``, returns None without writing again.
        """
        prot = world.protagonist()
        if not prot.memories:
            return None

        lower = year - importance_window_years
        window = [m for m in prot.memories if lower <= m.year <= year]
        if sum(m.salience for m in window) <= threshold:
            return None

        # Idempotency guard — never write two reflections in the same year.
        for m in prot.memories:
            if m.year == year and "reflection" in m.tags:
                return None

        # Synthesise only from ground-truth memories — pulling prior
        # reflections back into a new reflection's text doubles its length
        # every cycle and eventually OOMs the process (~30 reflections is
        # enough to blow past 48 GB). Reflections still count toward the
        # importance threshold above; they just can't be re-summarised.
        source = [m for m in window if "reflection" not in m.tags]
        if not source:
            return None
        top3 = sorted(source, key=lambda m: m.salience, reverse=True)[:3]
        synthesis = _synthesise_reflection(self._llm, top3)
        memory = Memory(
            year=year,
            text=synthesis,
            valence=0.0,
            tags=["reflection"],
            salience=2.5,
        )
        prot.memories.append(memory)
        # New entry invalidates the semantic index cache.
        self._semantic_index = None
        self._last_indexed_count = len(prot.memories)
        return memory

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    @staticmethod
    def _already_remembered(memories: list[Memory], ev: Event, year: int) -> bool:
        """Dedup guard so a re-entrant tick (e.g. testing) can't double
        the same memory. Cheap O(n) scan over the same-year tail — the
        memory list is append-only so we only inspect a small slice.
        """
        title_prefix = _memory_text_prefix(ev)
        for m in reversed(memories):
            if m.year != year:
                # We've walked past this year's tail.
                return False
            if m.text.startswith(title_prefix):
                return True
        return False

    def _summarise_event(self, ev: Event, year: int) -> Memory:
        """Build a Memory row from an event, optionally lifting salience
        via an LLM importance rating.

        Rules-only path: salience = clamp(_BASE_SALIENCE + |valence|).
        LLM path: also ask the model for a 1-10 importance score, map it
        to [0.35, 3.5] (so a 10 hits the existing cap), and take the max
        of the rules and LLM scores — the LLM can only RAISE salience,
        never silently demote a high-valence event.
        """
        memory = _build_memory(ev, year)
        if self._llm is None:
            return memory
        score = _llm_importance_score(self._llm, ev)
        if score is None:
            return memory
        scaled = (score / 10.0) * _SALIENCE_CAP
        memory.salience = min(_SALIENCE_CAP, max(memory.salience, scaled))
        return memory

    def _memory_relevance(
        self,
        memory: Memory,
        q_tags: set[str],
        q_tokens: set[str],
        q_vec: list[float] | None,
    ) -> float:
        """Per-memory relevance with optional embedding cosine override.

        When a query vector is available AND the memory either carries
        a pre-computed embedding OR our embedding client can produce one
        on the fly, the relevance axis becomes cosine similarity in
        [0, 1] (negative cosines clamp to 0). Otherwise we fall back to
        the existing tag/text jaccard so the default install ranks
        exactly as before.
        """
        if q_vec is not None:
            m_vec = memory.embedding
            if m_vec is None and self._embedding is not None:
                m_vec = self._embedding.embed(memory.text)
            if m_vec is not None:
                return max(0.0, _cosine(q_vec, m_vec))
        return _relevance_score(memory, q_tags, q_tokens)

    def _rebuild_semantic_index(self, world: WorldState) -> None:
        index: dict[str, list[Memory]] = defaultdict(list)
        for m in world.protagonist().memories:
            for tag in m.tags:
                index[tag].append(m)
        # Freeze to a plain dict so callers don't accidentally rely on
        # defaultdict semantics.
        self._semantic_index = dict(index)
        self._last_indexed_count = len(world.protagonist().memories)


def _build_memory(ev: Event, year: int) -> Memory:
    """Deterministic rules-only Memory builder. The LLM importance
    overlay calls this first then patches salience in place.
    """
    valence = _infer_valence(ev)
    salience = min(_SALIENCE_CAP, _BASE_SALIENCE + abs(valence))
    return Memory(
        year=year,
        text=f"{_memory_text_prefix(ev)} {ev.description}".strip(),
        valence=valence,
        tags=list(ev.tags),
        salience=salience,
        involved=list(ev.involved),
    )


def _llm_importance_score(llm: LLMClient, ev: Event) -> int | None:
    """Ask the LLM to rate an event's importance on a 1-10 integer scale.

    Returns the clamped integer, or None on any failure (network,
    schema, no parseable digit). Callers fall back to the rules salience.
    """
    messages = [
        {
            "role": "system",
            "content": (
                "Rate the importance of this life event on a 1-10 integer scale "
                "(1 = trivial daily moment, 10 = once-in-a-lifetime). "
                "Respond with the integer only."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Category: {ev.category}\n"
                f"Title: {ev.title}\n"
                f"Description: {ev.description}\n"
                f"Tags: {', '.join(ev.tags) if ev.tags else '(none)'}"
            ),
        },
    ]
    try:
        reply = llm.chat(messages, max_tokens=8, temperature=0.0)
    except Exception:
        return None
    if not reply or reply == NULL_STUB:
        return None
    match = _INT_SCAN.search(reply)
    if match is None:
        return None
    try:
        value = int(match.group(0))
    except ValueError:
        return None
    return max(1, min(10, value))


def _synthesise_reflection(llm: LLMClient | None, top3: list[Memory]) -> str:
    """Build the reflection text. Rules path is the established
    "Reflection: a | b | c" concatenation; LLM path asks for a one
    sentence summary, truncates to _REFLECTION_CHAR_CAP, and falls back
    to the rules path on any failure or empty/stub reply.
    """
    rules_text = "Reflection: " + " | ".join(m.text for m in top3)
    if llm is None:
        return rules_text
    messages = [
        {
            "role": "system",
            "content": (
                "You are summarising the protagonist's recent year in one sentence."
            ),
        },
        {
            "role": "user",
            "content": "Memories: " + "; ".join(m.text for m in top3) + ". Summary:",
        },
    ]
    try:
        reply = llm.chat(messages, max_tokens=120, temperature=0.6)
    except Exception:
        return rules_text
    text = (reply or "").strip()
    # NullLLM was already filtered in __init__; defend anyway because a
    # real OpenAICompatLLM hits NULL_STUB on budget exhaustion or transport
    # failure (same convention narrative_weaver.llm_seasoning leans on).
    if not text or text == NULL_STUB:
        return rules_text
    return "Reflection: " + text[:_REFLECTION_CHAR_CAP]


def _memory_text_prefix(ev: Event) -> str:
    """Stable text head used for both dedup and summary construction.

    Keeping this in one place means a future format tweak (e.g. adding
    a year stamp) can't accidentally desync the dedup probe from the
    write path.
    """
    return f"[{ev.category}] {ev.title}."


def _infer_valence(ev: Event) -> float:
    """Pick the strongest tag valence, else fall back to category default.

    Mirrors ConsequenceAgent's intent without importing it — keeps the
    two agents independent so either can move/rewrite without breaking
    the other.
    """
    ev_tags = set(ev.tags)
    for tag, val in _TAG_VALENCE:
        if tag in ev_tags:
            return max(-1.0, min(1.0, val))
    base = _CATEGORY_DEFAULT_VALENCE.get(ev.category, 0.0)
    perf_signal = ev.impacts.get("performance_score", 0.0)
    stress_signal = ev.impacts.get("stress_load", 0.0)
    blended = base + 0.4 * perf_signal - 0.4 * stress_signal
    return max(-1.0, min(1.0, blended))


def _tokenize(text: str) -> set[str]:
    """Lowercase word-token set used for the relevance jaccard. Empty
    tokens (produced by leading/trailing punctuation) are discarded.
    """
    return {tok for tok in _TOKEN_SPLIT.split(text.lower()) if tok}


def _jaccard(a: set[str], b: set[str]) -> float:
    """Standard jaccard with empty-set guard so the formula doesn't
    divide by zero when one side has no tokens/tags.
    """
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    return inter / union if union else 0.0


def _cosine(a: list[float], b: list[float]) -> float:
    """Cosine similarity over two embedding vectors.

    Returns 0.0 on length mismatch or zero-norm — the same null-result
    semantics every embedding-aware path in this module uses so callers
    never have to special-case a degenerate vector.
    """
    if len(a) != len(b) or not a:
        return 0.0
    dot = 0.0
    na = 0.0
    nb = 0.0
    for x, y in zip(a, b):
        dot += x * y
        na += x * x
        nb += y * y
    if na <= 0.0 or nb <= 0.0:
        return 0.0
    return dot / math.sqrt(na * nb)


def _relevance_score(memory: Memory, q_tags: set[str], q_tokens: set[str]) -> float:
    """Combine tag jaccard with text-token jaccard, capped at 1.0.

    Caller has already converted the query into the two sets so this
    stays cheap inside the per-memory loop.
    """
    score = 0.0
    if q_tags:
        score += _jaccard(set(memory.tags), q_tags)
    if q_tokens:
        score += _jaccard(_tokenize(memory.text), q_tokens)
    return min(1.0, score)


def _min_max_normalise(values: list[float]) -> list[float]:
    """Map values onto [0, 1]. When all values are equal (or there's a
    single candidate) the normaliser returns zeros for every entry so
    that axis contributes nothing to the combined score — a degenerate
    axis must not artificially inflate ranking.
    """
    if not values:
        return []
    lo = min(values)
    hi = max(values)
    if hi - lo <= 0.0:
        return [0.0 for _ in values]
    span = hi - lo
    return [(v - lo) / span for v in values]


__all__ = ["MemoryAgent"]
