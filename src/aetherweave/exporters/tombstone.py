"""A deterministic deceased-life dossier with a content checksum.

SHA-256 detects accidental corruption against the supplied fingerprint.
It cannot authenticate a fictional life or prove provenance: anyone who
modifies a dossier can recompute a checksum. V1 HMAC used a public key
constant and is interpreted only as a legacy checksum format.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any

from aetherweave.models import WorldState

# Tombstone format version — bumped if the payload shape changes so an old
# blob never silently mis-verifies against new canonicalization.
TOMBSTONE_VERSION = 2

# Tags that mark a positive vs hard year when scoring best/hardest.
_POSITIVE_TAGS = frozenset({
    "achievement", "ribbon", "promo", "marriage", "wedding", "birth",
    "aspiration", "milestone", "recovery", "award", "bonding",
})
_NEGATIVE_TAGS = frozenset({
    "trauma", "loss", "death", "grief", "fire", "bankruptcy", "crime",
    "scandal", "exposure", "estrangement", "diagnosis", "in_custody",
})

# Event tags worth surfacing as "key moments" of the life.
_KEY_MOMENT_TAGS = frozenset({
    "achievement", "marriage", "wedding", "birth", "exposure", "in_custody",
    "aspiration", "mental_break", "phoenix", "founder", "scandal",
})


class TombstoneError(ValueError):
    """Raised when a tombstone cannot be built (e.g. protagonist alive)."""


def _canonical_json(payload: dict[str, Any]) -> str:
    """Deterministic JSON: sorted keys, compact separators, no NaN. The
    exact string both the minter and the verifier hash."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def _fingerprint(payload: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


def _best_and_hardest_year(world: WorldState) -> tuple[int | None, int | None]:
    """Score each year by (positive - negative) tagged events; return the
    (best, hardest) years. Pure function of the event log → deterministic."""
    scores: dict[int, int] = {}
    for ev in world.event_log:
        from aetherweave.simulation.personal_contracts import accepted_contract
        tags = set(ev.tags)
        if ev.actor_id==world.protagonist_id and accepted_contract(ev)=="wedding":
            tags.add("marriage")
        delta = 0
        if tags & _POSITIVE_TAGS:
            delta += 1
        if tags & _NEGATIVE_TAGS:
            delta -= 1
        if delta:
            scores[ev.year] = scores.get(ev.year, 0) + delta
    if not scores:
        return None, None
    # Ties broken by earliest year for stability.
    best = min((y for y in scores if scores[y] == max(scores.values())))
    hardest = min((y for y in scores if scores[y] == min(scores.values())))
    return best, hardest


def _cause_of_death(world: WorldState) -> str:
    """Best-effort cause from the final-year health/chaos events."""
    prot = world.protagonist()
    dy = prot.death_year
    if dy is None:
        return "unknown"
    for ev in reversed(world.event_log):
        if ev.year == dy and ("death" in ev.tags or ev.category == "health"):
            # The biology death event title encodes the cause.
            if "Death by" in ev.title:
                return ev.title.replace("Death by", "").strip()
    if prot.health.chronic_conditions:
        return prot.health.chronic_conditions[-1].name
    return "old age"


def _key_moments(world: WorldState) -> list[dict[str, Any]]:
    """The handful of load-bearing beats: authored choices + high-signal
    tagged events. Capped + deterministic (event-log order)."""
    out: list[dict[str, Any]] = []
    for ev in world.event_log:
        from aetherweave.simulation.personal_contracts import accepted_contract
        tags = set(ev.tags)
        if ev.actor_id==world.protagonist_id and accepted_contract(ev)=="wedding":
            tags.add("marriage")
        if ev.origin == "authored" or (tags & _KEY_MOMENT_TAGS):
            out.append({"year": ev.year, "title": "Marriage" if accepted_contract(ev)=="wedding" else ev.title})
    # Cap to keep the dossier compact; keep the earliest + most recent
    # spread by simple truncation of the middle if very long.
    if len(out) > 24:
        out = out[:12] + out[-12:]
    return out


def _lineage(world: WorldState) -> dict[str, Any]:
    h = world.world_history
    if h is None:
        return {"founding_year": None, "lineage_notability": 0.0, "ancestors": []}
    return {
        "founding_year": h.founding_year,
        "lineage_notability": round(h.lineage_notability, 3),
        "ancestors": [
            {"name": a.name, "generation": a.generation, "notable": a.notable}
            for a in h.ancestry
        ],
    }


def _epitaph(prot, ribbons: list[str]) -> str:
    """One line for the stone. The DEEDS ledger speaks first — a life of
    cruel or violent acts is remembered that way no matter where the karma
    needle settled (LLtQ honesty) — then the strongest ribbon, then age."""
    from aetherweave.agents.habituation_agent import dominant_habituation, is_shadow_axis

    axis, count = dominant_habituation(getattr(prot, "habituation", {}) or {})
    # Shadow deeds, sufficiently habitual, override the softer ribbon lines.
    if count >= 5 and is_shadow_axis(axis):
        return {
            "cruelty": "Remembered, honestly, for the harm they chose.",
            "violence": "They reached for force, and force remembered them.",
            "deceit": "Little they said could be taken at its word.",
            "indulgence": "Chased the next pleasure to the very end.",
        }.get(axis, "A life best measured by its deeds.")

    if "the_completionist" in ribbons or "renaissance_soul" in ribbons:
        return "Set a course and saw it through."
    if "the_past_caught_up" in ribbons:
        return "The past, in the end, was not done with them."
    if "phoenix" in ribbons:
        return "Fell apart, and put the pieces back."
    if "the_kind" in ribbons:
        return "Showed up for people, again and again."
    if "old_blood" in ribbons:
        return "Carried a name that was already heavy."
    if "loaded" in ribbons:
        return "Left more behind than they took."

    # The inner life — the register of the voice that ruled the most years.
    from aetherweave.agents.inner_voice import dominant_psyche_register
    reg = dominant_psyche_register(getattr(prot, "psyche", {}) or {})
    inner = {
        "haunted": "Heard voices it never chose, to the very end.",
        "anxious": "Carried a quiet dread no one else could see.",
        "withdrawn": "Drew further inward with each passing year.",
        "wild": "Never could be told what to do — not even by itself.",
        "driven": "Could not, would not, sit still.",
    }.get(reg)
    if inner is not None:
        return inner
    age = (prot.death_year or 0) - prot.birth_year
    if age >= 80:
        return "A long life, fully spent."
    if age <= 40:
        return "Gone early; not forgotten."
    return "Here lies a life, whole and particular."


def build_tombstone(world: WorldState, life_id: str = "") -> dict[str, Any]:
    """Produce the checksummed tombstone dossier for a DECEASED protagonist.

    Raises ``TombstoneError`` if the protagonist is still alive.
    """
    prot = world.protagonist()
    if prot.death_year is None:
        raise TombstoneError("cannot build a tombstone for a living protagonist")

    # Ribbons via the same evaluator the postmortem uses.
    from aetherweave.agents.legacy import LegacyAgent
    ribbon_ids = sorted(r.id for r in LegacyAgent().evaluate(world, peak_vitality=prot.health.vitality))

    best, hardest = _best_and_hardest_year(world)
    age = prot.death_year - prot.birth_year

    # The PAYLOAD is everything the fingerprint covers. Keep it canonical,
    # ordered, and free of floats that could drift across platforms (round
    # everything). Verification reconstructs the fingerprint from exactly
    # these fields.
    payload: dict[str, Any] = {
        "version": TOMBSTONE_VERSION,
        "life_id": life_id,
        "seed": world.seed,
        "name": prot.name,
        "birth_year": prot.birth_year,
        "death_year": prot.death_year,
        "lifespan_years": age,
        "cause": _cause_of_death(world),
        "final_stats": {
            "vitality": round(prot.health.vitality, 2),
            "mental_stability": round(prot.health.mental_stability, 2),
            "karma": round(prot.karma, 2),
            "fame": round(prot.fame_score, 3),
            "notoriety": round(prot.notoriety, 3),
            "net_worth": round(prot.finances.net_worth, 2),
            "convictions": sum(1 for c in prot.criminal_history if c.caught),
        },
        "ribbons": ribbon_ids,
        "habituation": {k: prot.habituation[k] for k in sorted(prot.habituation)},
        "psyche": {k: prot.psyche[k] for k in sorted(prot.psyche)},
        "aspirations_achieved": sorted(a.id for a in prot.aspirations if a.achieved),
        "best_year": best,
        "hardest_year": hardest,
        "key_moments": _key_moments(world),
        "lineage": _lineage(world),
        "epitaph": _epitaph(prot, ribbon_ids),
        "event_count": len(world.event_log),
    }

    fingerprint = _fingerprint(payload)
    return {
        "payload": payload,
        "fingerprint": fingerprint,
        "algorithm": "sha256",
    }


def verify_tombstone(blob: dict[str, Any]) -> dict[str, Any]:
    """Validate dossier format and content checksum, not authorship."""
    result: dict[str, Any] = {"valid": False, "authenticity_verified": False}
    if not isinstance(blob, dict):
        return {**result, "reasons": ["blob is not an object"]}
    payload = blob.get("payload")
    fingerprint = blob.get("fingerprint")
    if not isinstance(payload, dict) or not isinstance(fingerprint, str):
        return {**result, "reasons": ["missing or malformed payload/fingerprint"]}
    try:
        recomputed = _fingerprint(payload)
    except (ValueError, TypeError, OverflowError):
        return {**result, "reasons": ["malformed payload"]}
    if len(fingerprint) != 64 or any(c not in "0123456789abcdef" for c in fingerprint):
        return {**result, "reasons": ["malformed fingerprint"]}
    if not hmac.compare_digest(recomputed, fingerprint):
        return {**result, "reasons": ["fingerprint mismatch — payload differs"]}
    version = payload.get("version")
    algorithm = blob.get("algorithm")
    if type(version) is not int or not isinstance(algorithm, str) or (version, algorithm) not in {
        (1, "sha256+hmac-sha256"), (2, "sha256"),
    }:
        return {**result, "reasons": ["unsupported checksum format"]}
    required = {
        "version", "life_id", "seed", "name", "birth_year", "death_year",
        "lifespan_years", "cause", "final_stats", "ribbons", "habituation",
        "psyche", "aspirations_achieved", "best_year", "hardest_year",
        "key_moments", "lineage", "epitaph", "event_count",
    }
    if not required.issubset(payload):
        return {**result, "reasons": ["incomplete dossier"]}
    birth, death, years = (payload[k] for k in ("birth_year", "death_year", "lifespan_years"))
    if any(type(v) is not int for v in (birth, death, years)) or death < birth or years != death - birth:
        return {**result, "reasons": ["inconsistent lifespan"]}
    return {
        **result, "valid": True, "reasons": ["content checksum matches; authenticity not verified"],
        "name": payload["name"], "lifespan_years": years,
        "legacy_public_hmac_ignored": version == 1,
    }


__all__ = ["build_tombstone", "verify_tombstone", "TombstoneError", "TOMBSTONE_VERSION"]
