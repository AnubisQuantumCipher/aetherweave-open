"""Tests for the word-aware log-line truncator used by AetherWeaveApp.

The original action_step / action_fast / action_custom handlers sliced
``res.narrative[:N]`` which routinely cut through words at the cap
boundary — the "the sta", "Stea", "wit" clip the user reported during
a manual TUI playtest. ``_log_preview`` wraps textwrap.shorten so the
truncation lands on a word boundary and an ellipsis is appended.
"""
from __future__ import annotations

from aetherweave.ui.app import _log_preview


def test_short_text_returned_verbatim() -> None:
    assert _log_preview("Year 2006.", max_chars=80) == "Year 2006."


def test_truncation_lands_on_word_boundary() -> None:
    """A 120-char narrative truncated to 80 must NOT end in 'the sta'
    or any other mid-word slice — it must end with a complete word
    plus the ellipsis placeholder.
    """
    src = (
        "Year 2006. Alex Rivera is 11. Vitality 99. "
        "The months unfolded unevenly. the standout was: foo bar baz."
    )
    out = _log_preview(src, max_chars=80)
    assert len(out) <= 80
    assert out.endswith("…")
    # The visible character just before the ellipsis must not be a
    # half-word (the regression: "...the sta…" was acceptable to
    # textwrap.shorten if "sta" were a fragment, but textwrap.shorten
    # backs up to the previous word boundary instead).
    body = out.rstrip("…").rstrip()
    assert " " in body  # at least one whole word survived
    # Hard assertion: the original clip text "the sta" without
    # context must not be the tail.
    assert not body.endswith("sta")


def test_newlines_collapse_to_single_line() -> None:
    """Log preview lines must be one row of text — multi-line
    narratives in the source get flattened so the log scroll doesn't
    visually break on a paragraph mid-stream.
    """
    src = "first paragraph.\n\nsecond paragraph continues the thought."
    out = _log_preview(src, max_chars=200)
    assert "\n" not in out
    assert "first paragraph" in out
    assert "second paragraph" in out


def test_extreme_truncation_returns_ellipsis() -> None:
    """A very tight cap with no whole word fitting falls back to the
    ellipsis alone — textwrap.shorten's contract. The handler will
    pass at least ~80 chars in practice so this is the defensive tail.
    """
    out = _log_preview("supercalifragilistic", max_chars=5)
    assert out == "…"
