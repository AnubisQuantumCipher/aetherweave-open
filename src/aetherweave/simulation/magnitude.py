"""Magnitude / quantity / duration parsers for authored prose.

Free-text authored actions ("she made $500K", "ten years in prison",
"she had six kids") need a deterministic way to lift concrete numbers
into the simulation so finance, sentence, and family deltas can be
driven by what the player actually wrote rather than fixed defaults.

All three functions are pure — no I/O, no rng, no global state — and
case-insensitive. First match wins. Inputs that contain no recognizable
magnitude return ``None`` so callers can fall back to defaults.
"""
from __future__ import annotations

import re
from typing import Optional


# Number-word lookup. Lowercase keys; callers always lowercase the text
# first. Stops at twelve because beyond that authored prose tends to use
# digits ("15 years") rather than words ("fifteen years").
NUMBER_WORDS: dict[str, int] = {
    "zero": 0,
    "one": 1,
    "a": 1,
    "an": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
}

# Spelled-out money multipliers, ordered longest-first so "hundred grand"
# matches before "grand". "Grand" is colloquial 1k; "thousand" stands as
# a true 10^3 marker.
MULTIPLIER_WORDS: dict[str, float] = {
    "trillion": 1_000_000_000_000.0,
    "billion": 1_000_000_000.0,
    "million": 1_000_000.0,
    "thousand": 1_000.0,
    "hundred grand": 100_000.0,
    "grand": 1_000.0,
}

# Suffix multipliers attached to a numeric ("$2.5M", "$1k"). Case-
# insensitive — the parser lowercases first.
SUFFIX_MULTIPLIERS: dict[str, float] = {
    "k": 1_000.0,
    "m": 1_000_000.0,
    "b": 1_000_000_000.0,
    "t": 1_000_000_000_000.0,
}

# Fractional qualifiers — "half a million", "quarter million". Applied
# multiplicatively when paired with a spelled-out multiplier word.
FRACTION_WORDS: dict[str, float] = {
    "half": 0.5,
    "quarter": 0.25,
    "third": 1.0 / 3.0,
}


# ----------------------------------------------------------------------
# Money
# ----------------------------------------------------------------------


# "$1,000,000", "$1.5k", "$2.5M", "$500" — leading $ then a digit run with
# optional commas / decimal and an optional suffix letter.
_RE_DOLLAR_NUMERIC = re.compile(
    r"\$\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*([kmbt])?\b",
    re.IGNORECASE,
)

# Bare numeric + spelled-out multiplier: "1.5 million", "2.5 billion",
# "500 grand". Comma-separated thousands are stripped before float().
_RE_NUMERIC_WORD = re.compile(
    r"\b([0-9][0-9,]*(?:\.[0-9]+)?)\s+(trillion|billion|million|thousand|grand)\b",
    re.IGNORECASE,
)

# Fractional spelled-out: "half a million", "quarter of a million",
# "half million". The optional "a"/"of a" filler is consumed.
_RE_FRACTION_WORD = re.compile(
    r"\b(half|quarter|third)\s+(?:a\s+|of\s+a\s+)?"
    r"(trillion|billion|million|thousand)\b",
    re.IGNORECASE,
)

# Spelled-out number word + multiplier: "one million", "ten million",
# "a hundred grand", "two billion". "Hundred grand" is captured as its
# own multiplier so "a hundred grand" -> 1 * 100_000.
_RE_WORD_WORD = re.compile(
    r"\b(zero|one|a|an|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s+"
    r"(hundred grand|trillion|billion|million|thousand|grand)\b",
    re.IGNORECASE,
)

# Bare comma-grouped money without $ ("1,000,000"). Requires at least one
# comma so we don't grab every stray integer in the prose.
_RE_COMMA_NUMERIC = re.compile(
    r"\b([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?)\b",
)


def _strip_commas(num_text: str) -> float:
    """Parse a numeric literal that may contain comma thousands-separators."""
    return float(num_text.replace(",", ""))


def parse_money(text: str) -> Optional[float]:
    """Extract a USD amount from free-text. Returns ``None`` if nothing matched.

    First match wins across the shape catalog: ``$``-prefixed numerics,
    fractional spelled-out ("half a million"), word + multiplier
    ("one million", "ten million"), bare numeric + multiplier word
    ("1.5 million", "500 grand"), then comma-grouped bare numerics
    ("1,000,000"). Case-insensitive.
    """
    if not text:
        return None
    lower = text.lower()

    # Track the earliest match position across patterns so "first match
    # wins" reflects textual order, not pattern order. Each candidate
    # is (start_pos, value).
    candidates: list[tuple[int, float]] = []

    for m in _RE_DOLLAR_NUMERIC.finditer(lower):
        base = _strip_commas(m.group(1))
        suffix = m.group(2)
        if suffix:
            base *= SUFFIX_MULTIPLIERS[suffix.lower()]
        candidates.append((m.start(), base))

    for m in _RE_FRACTION_WORD.finditer(lower):
        frac = FRACTION_WORDS[m.group(1)]
        mult = MULTIPLIER_WORDS[m.group(2)]
        candidates.append((m.start(), frac * mult))

    for m in _RE_WORD_WORD.finditer(lower):
        n = NUMBER_WORDS[m.group(1)]
        mult = MULTIPLIER_WORDS[m.group(2)]
        candidates.append((m.start(), float(n) * mult))

    for m in _RE_NUMERIC_WORD.finditer(lower):
        base = _strip_commas(m.group(1))
        mult = MULTIPLIER_WORDS[m.group(2)]
        candidates.append((m.start(), base * mult))

    for m in _RE_COMMA_NUMERIC.finditer(lower):
        candidates.append((m.start(), _strip_commas(m.group(1))))

    if not candidates:
        return None
    # First textual occurrence wins.
    candidates.sort(key=lambda pair: pair[0])
    return candidates[0][1]


# ----------------------------------------------------------------------
# Duration (years)
# ----------------------------------------------------------------------


# "life sentence" / "life in prison" / "for life" — treated as 99 so it
# always exceeds plausible remaining lifespan without overflowing int math.
_RE_LIFE = re.compile(r"\blife\b\s*(?:sentence|in\s+prison|behind\s+bars)?", re.IGNORECASE)

# "a decade" / "two decades" / "decade". One decade == 10 years.
_RE_DECADE = re.compile(
    r"\b(zero|one|a|an|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|[0-9]+)?\s*"
    r"decades?\b",
    re.IGNORECASE,
)

# "10 years", "10-year", "10 year sentence". Hyphen optional.
_RE_NUMERIC_YEAR = re.compile(r"\b([0-9]+)[-\s]+years?\b", re.IGNORECASE)

# Spelled-out year count: "ten years", "five-year".
_RE_WORD_YEAR = re.compile(
    r"\b(zero|one|a|an|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
    r"[-\s]+years?\b",
    re.IGNORECASE,
)


def parse_duration_years(text: str) -> Optional[int]:
    """Extract a sentence / duration in whole years.

    Returns ``None`` when no duration phrase matches. ``"life sentence"``
    and its variants resolve to ``99`` — a sentinel chosen because it
    exceeds plausible remaining lifespan in the simulation without
    overflowing int arithmetic.
    """
    if not text:
        return None
    lower = text.lower()

    candidates: list[tuple[int, int]] = []

    # "life" first — short-circuits before we look for numeric durations
    # so "life sentence" never gets accidentally parsed as 0 years.
    for m in _RE_LIFE.finditer(lower):
        candidates.append((m.start(), 99))

    for m in _RE_NUMERIC_YEAR.finditer(lower):
        candidates.append((m.start(), int(m.group(1))))

    for m in _RE_WORD_YEAR.finditer(lower):
        candidates.append((m.start(), NUMBER_WORDS[m.group(1)]))

    for m in _RE_DECADE.finditer(lower):
        qty_token = m.group(1)
        if qty_token is None or qty_token == "":
            qty = 1
        elif qty_token.isdigit():
            qty = int(qty_token)
        else:
            qty = NUMBER_WORDS[qty_token]
        candidates.append((m.start(), qty * 10))

    if not candidates:
        return None
    candidates.sort(key=lambda pair: pair[0])
    return candidates[0][1]


# ----------------------------------------------------------------------
# Generic counted-noun parser
# ----------------------------------------------------------------------


def parse_count(text: str, *, units: list[str]) -> Optional[int]:
    """Extract an integer count immediately preceding any of ``units``.

    Example: ``parse_count("she had six kids", units=["kids", "children"])``
    returns ``6``. Matches both number-words and digit forms. Returns
    ``None`` if nothing matched. ``units`` is required keyword-only so
    callers must declare the noun(s) they care about.
    """
    if not text or not units:
        return None
    lower = text.lower()
    # Escape each unit independently — they may contain regex metachars
    # in pathological cases ("kid(s)") even though callers usually pass
    # plain words.
    unit_alt = "|".join(re.escape(u.lower()) for u in units)

    # Word-form: "six kids", "a kid".
    word_alt = "|".join(re.escape(w) for w in NUMBER_WORDS.keys())
    word_pat = re.compile(
        rf"\b({word_alt})\s+(?:{unit_alt})\b",
        re.IGNORECASE,
    )
    # Digit-form: "6 kids", "2 cars".
    digit_pat = re.compile(
        rf"\b([0-9]+)\s+(?:{unit_alt})\b",
        re.IGNORECASE,
    )

    candidates: list[tuple[int, int]] = []
    for m in word_pat.finditer(lower):
        candidates.append((m.start(), NUMBER_WORDS[m.group(1)]))
    for m in digit_pat.finditer(lower):
        candidates.append((m.start(), int(m.group(1))))

    if not candidates:
        return None
    candidates.sort(key=lambda pair: pair[0])
    return candidates[0][1]
