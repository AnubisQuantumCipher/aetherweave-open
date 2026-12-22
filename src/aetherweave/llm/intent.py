"""Natural-language ActionIntent parsing.

Rules-first parser that always returns a valid ``ActionIntent``, even
for free-text the player just typed into the Custom prompt. An optional
``LLMClient`` is consulted as enhancement only — its output is accepted
only when it parses AND lands in an allow-listed category; otherwise we
keep the rules result. The contract mirrors the rest of the LLM layer:

  * NullLLM (or no client) → pure deterministic rules path.
  * Any cloud / local OpenAI-compat client → rules + best-effort LLM
    overlay with strict guard rails (no fabrication of categories).

Never returns ``None``. Worst case the player typed pure noise and we
return a ``custom``-category intent carrying the (possibly truncated)
raw text — the engine already treats that as a no-op nudge.
"""
from __future__ import annotations

import re
from typing import Final

from aetherweave.llm.client import NULL_STUB, LLMClient, NullLLM
from aetherweave.models import ActionIntent

# Canonical category set the rules path emits and the LLM overlay is
# allowed to confirm. Matches the categories ``derive_options`` /
# ``core_rules_tick`` already understand. ``custom`` is the catch-all
# bucket — any unrecognized text still produces a valid intent.
ALLOWED_CATEGORIES: Final[frozenset[str]] = frozenset({
    "career", "family", "risk", "health", "social", "move", "custom",
})

# Keyword → category map. Matching is whole-word (regex \b boundaries),
# never substring — that's deliberate, "bet" inside "better" or "run"
# inside "running" must not leak. Category iteration order encodes
# specificity-on-tie: family / career / risk / health / move beat the
# broader social bucket, which is the explicit project convention.
_CATEGORY_KEYWORDS: Final[tuple[tuple[str, tuple[str, ...]], ...]] = (
    # Family first — "spend time with my family" should NOT degrade to
    # plain social just because "spend time" appears in both maps.
    ("family",  ("family", "kid", "kids", "child", "children", "parent",
                  "parents", "mom", "dad", "mother", "father", "spouse",
                  "wife", "husband", "partner", "marry", "marriage",
                  "wedding", "baby", "pregnant", "sibling", "brother",
                  "sister", "household", "home life")),
    ("career",  ("career", "job", "work", "promotion", "promoted", "office",
                  "boss", "salary", "raise", "company", "startup", "business",
                  "professional", "client", "deadline", "project", "code",
                  "study", "school", "degree", "exam", "training", "skill")),
    ("risk",    ("risk", "bold", "wild", "gamble", "leap", "dare",
                  "reckless", "extreme", "danger", "thrill", "adventure",
                  "skydive", "cliff", "moonshot", "venture")),
    ("health",  ("health", "exercise", "gym", "diet", "doctor", "therapy",
                  "rest", "sleep", "fitness", "yoga", "meditate", "meditation",
                  "run", "running", "jog", "walk", "hike", "heal", "recover",
                  "vitamin", "sober", "quit smoking", "quit drinking",
                  "eat better", "eat healthy")),
    ("move",    ("move", "moved", "moving", "relocate", "relocation",
                  "migrate", "emigrate", "abroad", "another city",
                  "new city", "new country", "another country", "leave town")),
    ("social",  ("friend", "friends", "party", "social", "community",
                  "neighbor", "neighbour", "club", "volunteer", "church",
                  "gathering", "meetup", "network", "hang out", "reconnect")),
)

# Intensity tokens. Each maps to a float in [0.4, 1.6]. The "fully" /
# "all in" tier deliberately tops out below 2.0 so the engine still has
# headroom for trait-amplified options (derive_options can emit 1.5+ on
# its own). Ordering matters: explicit damp tokens (barely / slightly /
# lightly / cautiously) are scanned BEFORE generic intensifiers so
# "slightly more" reads as damped, not amplified. Among amplifiers,
# longer / more specific phrases come first.
_INTENSITY_MAP: Final[tuple[tuple[str, float], ...]] = (
    # --- explicit damp tier (priority) ---
    ("barely", 0.4),
    ("slightly", 0.7),
    ("lightly", 0.7),
    ("cautiously", 0.7),
    ("a little", 0.85),
    ("a bit", 0.85),
    ("carefully", 0.85),
    # --- explicit amplifier tier ---
    ("all in", 1.6),
    ("all-in", 1.6),
    ("fully", 1.6),
    ("completely", 1.5),
    ("intensely", 1.4),
    ("a lot", 1.3),
    ("strongly", 1.3),
    ("hard", 1.3),
    ("seriously", 1.2),
    ("more", 1.15),
)

_INTENSITY_LO: Final[float] = 0.4
_INTENSITY_HI: Final[float] = 1.6

# "with <name>" target extractor. Captures one or more capitalized words
# (allowing apostrophes / hyphens). The pattern is anchored on the
# lowercase "with " preposition so it doesn't fire mid-sentence on a
# verb form like "comply with regulations".
_WITH_TARGET_RE: Final[re.Pattern[str]] = re.compile(
    r"\bwith\s+([A-Z][A-Za-z'\-]+(?:\s+[A-Z][A-Za-z'\-]+){0,2})"
)

# Hard cap for the description we round-trip — keeps the modal preview
# short and protects downstream string ops that allocate based on it.
_MAX_DESCRIPTION_CHARS: Final[int] = 200


def parse_intent(text: str, *, llm: LLMClient | None = None) -> ActionIntent:
    """Parse free-text into an ``ActionIntent`` (rules-first).

    Always returns a valid intent. If ``llm`` is supplied and is NOT a
    ``NullLLM``, we additionally ask it for a structured parse and
    prefer that result — but ONLY when it parses cleanly AND its
    category lands in :data:`ALLOWED_CATEGORIES`. Any other outcome
    silently falls through to the rules result. This keeps the LLM
    purely additive: it cannot fabricate a new category or push the
    intensity outside the safe band.
    """
    rules_intent = _rules_parse(text)
    if llm is None or isinstance(llm, NullLLM):
        return rules_intent

    overlay = _llm_overlay(text, llm)
    if overlay is None:
        return rules_intent
    return overlay


def _rules_parse(text: str) -> ActionIntent:
    """Pure deterministic parser. Always returns a valid intent."""
    raw = (text or "").strip()
    if not raw:
        # Empty string is a defensive fallback; the TUI dismisses on
        # empty submit, so this branch matters only for direct callers.
        return ActionIntent(category="custom", description="", intensity=1.0)

    lowered = raw.lower()
    category = _classify_category(lowered)
    intensity = _classify_intensity(lowered, category)
    targets = _extract_targets(raw)

    return ActionIntent(
        category=category,
        description=raw[:_MAX_DESCRIPTION_CHARS],
        intensity=intensity,
        targets=targets,
    )


def _classify_category(lowered: str) -> str:
    """First matching category wins; default 'custom' when nothing hits.

    Matching is whole-word so "bet" never fires on "better" and "run"
    never fires on "running". Multi-word keywords like "eat better"
    match as a phrase.
    """
    for cat, keywords in _CATEGORY_KEYWORDS:
        for kw in keywords:
            if _word_match(kw, lowered):
                return cat
    return "custom"


def _classify_intensity(lowered: str, category: str) -> float:
    """Walk the intensity table; default 1.0 when no token is found.

    'risk' category gets a small bump even without an explicit damp /
    amplifier token — declaring a risk is itself an intensification.
    """
    for token, value in _INTENSITY_MAP:
        if _word_match(token, lowered):
            return _clamp_intensity(value)
    if category == "risk":
        return 1.2
    return 1.0


def _word_match(needle: str, haystack: str) -> bool:
    """Whole-word / phrase match using regex \\b boundaries.

    Caches nothing intentionally — the keyword tables are short and the
    re engine compiles tiny patterns fast enough on every call. If this
    becomes hot, swap in lru_cache on a precompiled-pattern helper.
    """
    pattern = r"\b" + re.escape(needle) + r"\b"
    return re.search(pattern, haystack) is not None


def _clamp_intensity(value: float) -> float:
    return max(_INTENSITY_LO, min(_INTENSITY_HI, float(value)))


def _extract_targets(raw: str) -> list[str]:
    """Pull capitalized names appearing after the preposition "with ".

    Returns each distinct match preserving first-appearance order. We
    cap at 3 to keep the modal preview readable.
    """
    if "with " not in raw.lower():
        return []
    seen: list[str] = []
    for match in _WITH_TARGET_RE.finditer(raw):
        name = match.group(1).strip()
        if name and name not in seen:
            seen.append(name)
        if len(seen) >= 3:
            break
    return seen


def _llm_overlay(text: str, llm: LLMClient) -> ActionIntent | None:
    """Best-effort structured parse. Returns None on ANY failure mode
    (exception, schema mismatch, disallowed category, stub reply)."""
    prompt = (
        "Classify the player's free-text intent for a life-simulation game. "
        "Return JSON only. Allowed category values: "
        + ", ".join(sorted(ALLOWED_CATEGORIES))
        + ". intensity is a float in [0.4, 1.6]. "
        "targets is a list of proper-noun names (strings)."
    )
    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": text or ""},
    ]
    try:
        candidate = llm.structured(messages, ActionIntent)
    except Exception:
        # Includes NotImplementedError (Null-style clients), schema
        # mismatch, budget exhaustion, network failure, etc.
        return None

    if not isinstance(candidate, ActionIntent):
        return None
    if candidate.category not in ALLOWED_CATEGORIES:
        return None

    # Clamp intensity defensively even though the schema allows wider
    # values — keeps the engine within the band the rules path uses.
    safe_intensity = _clamp_intensity(candidate.intensity)
    # Honor LLM description IF it's non-empty AND not the Null stub;
    # otherwise keep the raw text so the operator sees what they typed.
    description = candidate.description.strip() or (text or "").strip()
    if description == NULL_STUB:
        description = (text or "").strip()
    return ActionIntent(
        category=candidate.category,
        description=description[:_MAX_DESCRIPTION_CHARS],
        intensity=safe_intensity,
        targets=list(candidate.targets)[:3],
    )


__all__ = ["ALLOWED_CATEGORIES", "parse_intent"]
