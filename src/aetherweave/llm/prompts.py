"""LLM prompt templates.

Houses the system / user prompt scaffolding used by the LLM-narrator
path (and any future structured LLM call). Kept in its own module so
the prompts can be unit-tested in isolation from the weaver and so the
weaver file doesn't grow a multi-hundred-line string blob.

The prompts ENFORCE the rules-first contract at the wording level:
the simulation is the ground truth, the LLM is allowed to add literary
texture but never to invent facts about the protagonist or the year.
"""
from __future__ import annotations


# Hard cap echoed into the prompt so the LLM aims for a short paragraph.
# The narrator's runtime also enforces a post-hoc truncate; this is
# belt-and-suspenders.
_NARRATOR_CHAR_CAP = 600


def get_narrator_system_prompt() -> str:
    """Return the fixed system prompt for the LLM narrator.

    The prompt:
      * declares the simulation as source of truth,
      * passes the OCEAN slot as a placeholder the caller fills in,
      * forbids invention of personality / events,
      * caps output at ~600 chars (one fluent paragraph).

    The OCEAN line is a literal "{ocean}" placeholder so the caller can
    cheaply format it in; we do NOT keep ocean state in the prompt
    module itself.
    """
    return (
        "You are the narrator of a life simulation. The simulation is the "
        "source of truth — do not invent personality facts, do not invent "
        "events, do not change any number you are given. You may add "
        "literary texture, tone, and connective tissue, but every concrete "
        "claim must trace back to the structured data provided in the user "
        "message.\n"
        "\n"
        "Personality (O, C, E, A, N): {ocean}. Let this shape the voice "
        "and pacing of the paragraph, not its facts.\n"
        "\n"
        f"Write ONE fluent paragraph, at most {_NARRATOR_CHAR_CAP} characters. "
        "No bullet points, no headings, no markdown. Reference the year's "
        "events and, when natural, the retrieved memories as continuity. "
        "If there is nothing to say, write a short reflective sentence."
    )


__all__ = ["get_narrator_system_prompt"]
