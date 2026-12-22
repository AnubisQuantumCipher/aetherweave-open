"""Headless action-menu derivation — the same data the TUI's Decision
modal renders, exposed in the core so non-Textual frontends (the MCP
server, future REST/web clients) can offer the same menu without
pulling Textual at import time.

The TUI's ``ui/screens/decision.py`` re-exports ``derive_options`` and
``CUSTOM_SENTINEL`` from this module for backward compatibility — its
older callers still import from the UI module.
"""
from __future__ import annotations

from aetherweave.models import ActionIntent, WorldState

# Sentinel category for the "open a free-text prompt" option. Kept as a
# distinct constant so a frontend can branch on it without string-matching
# the user-facing label.
CUSTOM_SENTINEL: str = "__custom__"


def derive_options(world: WorldState, age: int) -> list[ActionIntent]:
    """Return 3-5 ActionIntent options shaped to the protagonist's age + state.

    Always includes the free-text "Custom..." escape hatch as the final
    option (its description is :data:`CUSTOM_SENTINEL`; the frontend turns
    it into a text-input surface rather than running it directly).
    """
    prot = world.protagonist()
    if world.schema_version >= 2:
        from aetherweave.simulation.life_context import derive_life_context
        status = derive_life_context(world).status
        if status == "deceased":
            return []
        if status in {"incarcerated", "hospitalized"}:
            return [
                ActionIntent(category="health", description="Tend to health", intensity=1.0),
                ActionIntent(category="family", description="Maintain family ties", intensity=1.0),
            ]
    options: list[ActionIntent] = []

    # Career: only meaningful once schooling-age ish. Pre-teens shouldn't get
    # "focus on career" framed at them; family/health/social fit better.
    if age >= 16:
        options.append(ActionIntent(
            category="career",
            description="Focus on career",
            intensity=1.0,
        ))

    # Family always offered — it's a values nudge regardless of age, and
    # the engine reads it via category/description keyword match.
    options.append(ActionIntent(
        category="family",
        description="Invest in family",
        intensity=1.0,
    ))

    # Risk: gated by personality. Risk-averse protagonists still get the
    # option occasionally but the wording softens once they're older or sick.
    risk_intensity = 1.0 + max(0.0, prot.traits.risk_tolerance) * 0.5
    if age >= 14:
        options.append(ActionIntent(
            category="risk",
            description="Take a bold risk",
            intensity=min(2.0, risk_intensity),
        ))

    # Health: surface explicitly when vitality is sagging or stress is high.
    # Otherwise it's still on the menu but lower priority (it appears later).
    needs_health = prot.health.vitality < 70.0 or prot.health.stress_load > 0.45
    if needs_health or age >= 35:
        options.append(ActionIntent(
            category="health",
            description="Tend to health",
            intensity=1.2 if needs_health else 1.0,
        ))

    # If we somehow ended up with too few (very young protagonist), add a
    # social option to keep the menu at >= 3.
    if len(options) < 3:
        options.append(ActionIntent(
            category="social",
            description="Spend time with friends and family",
            intensity=1.0,
        ))

    # Free-text escape hatch. Always last. Frontends branch on the sentinel.
    options.append(ActionIntent(
        category="custom",
        description=CUSTOM_SENTINEL,
        intensity=1.0,
    ))

    # Hard cap at 5 to keep frontends small.
    return options[:5]


__all__ = ["CUSTOM_SENTINEL", "derive_options"]
