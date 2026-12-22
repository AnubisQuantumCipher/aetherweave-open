"""Secret + Hook — the leverage layer (CK3-style kompromat).

A *Secret* is a hidden, damaging-if-revealed fact about a character. For
v1 the canonical source is the protagonist's UNCAUGHT crimes: every heist
or fraud they got away with is a skeleton in the closet, already living
in ``Character.criminal_history`` as a ``CrimeRecord(caught=False)``. The
Secret is a derived, durable handle over that fact with an exposure
lifecycle.

A *Hook* is leverage one character holds over another because they know a
Secret. Strong vs weak (severity-driven). A hook can be USED — to
blackmail (a recurring price for silence) or to EXPOSE (the secret goes
public; an uncaught crime flips to caught + sentenced, and the existing
incarceration machinery takes over). Unused hooks fade.

Both models carry full provenance: a Hook references the Secret it rests
on (``secret_id``), and a Secret references the structured fact that
created it (``source_event_kind`` + ``origin_year``). So the chain
fact → secret → hook → consequence is reconstructable from state alone —
the same SSOT discipline every other subsystem follows.

Determinism: these are plain pydantic records. The SecretsAgent owns all
discovery / usage / expiry rolls and takes them through a single
category-isolated RNG stream, so a replay at the same seed produces the
same kompromat history.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

# Secret kinds. ``uncaught_crime`` is the v1 canonical source; the others
# are reserved so the discovery/exposure machinery generalizes without a
# schema change when affair / addiction / hidden-wealth sources land.
SecretKind = Literal[
    "uncaught_crime",
    "affair",
    "addiction",
    "hidden_wealth",
    "authored",
]

HookStrength = Literal["weak", "strong"]


class Secret(BaseModel):
    """One hidden fact about ``subject_id``. Durable; exposure is a
    one-way latch (a secret, once out, stays out)."""

    model_config = ConfigDict(strict=True, extra="forbid", validate_assignment=True)

    id: str
    kind: SecretKind
    subject_id: str
    # How damaging if revealed, [0, 1]. Drives hook strength + the size of
    # the blackmail price + the sentence on exposure.
    severity: float = Field(default=0.5, ge=0.0, le=1.0)
    origin_year: int
    # Provenance back to the structured fact. For uncaught_crime this is
    # the crime ``kind`` (e.g. "robbery"); for authored secrets the
    # author tag. Free-form by design so new sources slot in.
    source_event_kind: str = "unknown"
    # One-way exposure latch.
    exposed: bool = False
    exposed_year: Optional[int] = None


class Hook(BaseModel):
    """Leverage ``holder_id`` has over ``target_id`` because they know
    ``secret_id``. ``used`` flips when the hook is cashed in (blackmail
    keeps the hook live for recurring payments; exposure burns it)."""

    model_config = ConfigDict(strict=True, extra="forbid", validate_assignment=True)

    id: str
    holder_id: str
    target_id: str
    secret_id: str
    strength: HookStrength = "weak"
    acquired_year: int
    # When the hook fades if unused (the holder loses interest / the
    # secret ages out of relevance). None = no scheduled expiry.
    expires_year: Optional[int] = None
    # True once the hook has been cashed in at least once. Blackmail
    # leaves it live (recurring); exposure removes the hook entirely.
    used: bool = False


__all__ = ["Secret", "Hook", "SecretKind", "HookStrength"]
