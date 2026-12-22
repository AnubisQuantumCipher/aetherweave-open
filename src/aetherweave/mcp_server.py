"""AetherWeave MCP server — play the life simulator from any MCP client.

Exposes the game's user-facing verbs as MCP tools so a chat client (Grok
mobile, Claude Desktop, any MCP-aware app) can drive a full lived life
without touching the TUI. Each tool call is stateless: load the world
from disk, mutate, save atomically. That keeps the same life resumable
across clients and matches the existing CLI persistence contract.

Transports:
* stdio  — for desktop/local MCP clients (the default).
* sse / streamable-http — for remote clients (Grok mobile via the
  in-app MCP connector). Bind to a port, tunnel via cloudflared/ngrok,
  paste the public URL into the client.

Auth:
* Remote transports require ``AETHERWEAVE_MCP_TOKEN`` or
  ``AETHERWEAVE_MCP_TOKEN_FILE``. The token is enforced as an HTTP
  Bearer token by FastMCP for streamable-http / SSE routes, so a
  tunnel can safely forward the local MCP server without inventing a
  separate auth layer.

Run:
    aetherweave-mcp                                  # stdio (local)
    AETHERWEAVE_MCP_TOKEN=... aetherweave-mcp --transport sse --port 8765
    aetherweave-mcp --transport streamable-http --token-file ~/mcp_token
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import secrets
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode

from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse, RedirectResponse

from aetherweave import __version__
from aetherweave.models import ActionIntent, WorldState
from aetherweave.persistence import (
    LifeLockedError,
    SaveError,
    load_world,
    save_world,
    try_lifelock,
)
from aetherweave.persistence import (
    list_lives as _list_saved,
)
from aetherweave.simulation import (
    apply_challenge,
    continue_as_child as _continue_as_child,
    create_initial_world,
    default_director,
    get_challenge,
    list_challenge_ids,
    living_children_of_protagonist,
    run_years,
)

mcp = FastMCP(
    "aetherweave",
    instructions=(
        "AetherWeave is a deeply emergent life simulator. Use start_new_life to "
        "mint a fresh protagonist, then play_turn as the main loop: pass an "
        "optional free-text choice and it advances time until the next "
        "meaningful decision point, returning the situation, stakes, and "
        "choice menu in one call. step_year / fast_forward / submit_action "
        "remain for fine-grained control. author_event takes free prose "
        "('start a cult', 'pull off a $2M heist') and manifests it as a real "
        "world mutation with consequences. Call get_canonical any time for "
        "the one true snapshot. After the protagonist dies, get_postmortem "
        "returns the lifelong chapter narration with ribbons earned."
    ),
)


class StaticBearerVerifier:
    """Minimal bearer-token verifier for remote MCP transports."""

    def __init__(self, token: str):
        self._token = token

    async def verify_token(self, token: str) -> AccessToken | None:
        if token != self._token:
            return None
        return AccessToken(
            token=token,
            client_id="aetherweave-remote",
            scopes=["aetherweave:play"],
        )


OAUTH_SCOPE = "aetherweave:play"
OAUTH_CODE_TTL_SECONDS = 600
_oauth_codes: dict[str, dict[str, Any]] = {}
_active_remote_token = ""
_active_public_url = ""


def _oauth_client_id() -> str:
    """Legacy single-client accessor — kept for any caller that still
    reads the canonical id. New code calls _oauth_client_ids()."""
    return next(iter(_oauth_client_ids()), "grok")


def _oauth_client_ids() -> frozenset[str]:
    """Allowed OAuth client identifiers. Defaults to grok + claude so both
    apps can connect with the same server + same bearer token. Override
    via AETHERWEAVE_MCP_OAUTH_CLIENT_IDS (comma-separated) or the legacy
    AETHERWEAVE_MCP_OAUTH_CLIENT_ID (single value). The client_id is just
    an identifier — the actual auth is the bearer-token-as-client_secret
    check inside the token endpoint, so widening this list does not relax
    security; it just lets more clients knock on the door before the
    secret check rejects unauthorized ones.
    """
    raw = os.environ.get(
        "AETHERWEAVE_MCP_OAUTH_CLIENT_IDS",
        os.environ.get("AETHERWEAVE_MCP_OAUTH_CLIENT_ID", "grok,claude"),
    )
    ids = frozenset(s.strip() for s in raw.split(",") if s.strip())
    return ids or frozenset({"grok", "claude"})


def _oauth_public_url() -> str:
    return _active_public_url or f"http://{mcp.settings.host}:{mcp.settings.port}"


def _basic_secret(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("basic "):
        return ""
    try:
        decoded = base64.b64decode(header.split(" ", 1)[1]).decode()
    except Exception:
        return ""
    _client_id, sep, secret = decoded.partition(":")
    return secret if sep else ""


def _pkce_matches(method: str, challenge: str, verifier: str) -> bool:
    if not challenge:
        return True
    if not verifier:
        return False
    if method.upper() == "S256":
        digest = hashlib.sha256(verifier.encode()).digest()
        actual = base64.urlsafe_b64encode(digest).decode().rstrip("=")
        return actual == challenge
    return verifier == challenge


@mcp.custom_route("/.well-known/oauth-authorization-server", methods=["GET"])
async def oauth_metadata(_request: Request) -> JSONResponse:
    public = _oauth_public_url().rstrip("/")
    return JSONResponse({
        "issuer": public,
        "authorization_endpoint": f"{public}/authorize",
        "token_endpoint": f"{public}/token",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code"],
        "scopes_supported": [OAUTH_SCOPE],
        "code_challenge_methods_supported": ["plain", "S256"],
        "token_endpoint_auth_methods_supported": [
            "client_secret_post",
            "client_secret_basic",
        ],
    })


@mcp.custom_route("/authorize", methods=["GET"])
async def oauth_authorize(request: Request) -> JSONResponse | RedirectResponse:
    params = request.query_params
    client_id = params.get("client_id", "")
    redirect_uri = params.get("redirect_uri", "")
    response_type = params.get("response_type", "")
    if client_id not in _oauth_client_ids():
        return JSONResponse({"error": "unauthorized_client"}, status_code=400)
    if response_type != "code":
        return JSONResponse({"error": "unsupported_response_type"}, status_code=400)
    if not redirect_uri:
        return JSONResponse({"error": "invalid_request", "error_description": "redirect_uri required"}, status_code=400)

    code = secrets.token_urlsafe(32)
    _oauth_codes[code] = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": params.get("scope") or OAUTH_SCOPE,
        "code_challenge": params.get("code_challenge", ""),
        "code_challenge_method": params.get("code_challenge_method", "plain"),
        "expires_at": time.time() + OAUTH_CODE_TTL_SECONDS,
    }
    query = {"code": code}
    state = params.get("state")
    if state:
        query["state"] = state
    separator = "&" if "?" in redirect_uri else "?"
    return RedirectResponse(f"{redirect_uri}{separator}{urlencode(query)}", status_code=302)


@mcp.custom_route("/token", methods=["POST"])
async def oauth_token(request: Request) -> JSONResponse:
    if not _active_remote_token:
        return JSONResponse({"error": "server_error"}, status_code=503)

    form = parse_qs((await request.body()).decode())
    values = {key: vals[-1] if vals else "" for key, vals in form.items()}
    if values.get("grant_type") != "authorization_code":
        return JSONResponse({"error": "unsupported_grant_type"}, status_code=400)
    if values.get("client_id") not in _oauth_client_ids():
        return JSONResponse({"error": "invalid_client"}, status_code=401)

    client_secret = values.get("client_secret") or _basic_secret(request)
    if client_secret != _active_remote_token:
        return JSONResponse({"error": "invalid_client"}, status_code=401)

    code = values.get("code", "")
    grant = _oauth_codes.pop(code, None)
    if not grant or grant["expires_at"] < time.time():
        return JSONResponse({"error": "invalid_grant"}, status_code=400)
    if values.get("redirect_uri") != grant["redirect_uri"]:
        return JSONResponse({"error": "invalid_grant"}, status_code=400)
    if not _pkce_matches(
        grant.get("code_challenge_method", "plain"),
        grant.get("code_challenge", ""),
        values.get("code_verifier", ""),
    ):
        return JSONResponse({"error": "invalid_grant"}, status_code=400)

    return JSONResponse({
        "access_token": _active_remote_token,
        "token_type": "Bearer",
        "expires_in": 31536000,
        "scope": grant.get("scope") or OAUTH_SCOPE,
    })


# -----------------------------------------------------------------------
# helpers
# -----------------------------------------------------------------------


def _serialize_protagonist(world: WorldState) -> dict[str, Any]:
    """Compact JSON-friendly snapshot of the protagonist."""
    prot = world.protagonist()
    age = world.current_year - prot.birth_year
    ocean = prot.traits.to_ocean_unit() if hasattr(prot.traits, "to_ocean_unit") else None
    return {
        "id": prot.id,
        "name": prot.name,
        "age": age,
        "birth_year": prot.birth_year,
        "death_year": prot.death_year,
        "alive": prot.death_year is None,
        "vitality": round(prot.health.vitality, 1),
        "mental_stability": round(prot.health.mental_stability, 1),
        "stress_load": round(prot.health.stress_load, 3),
        "career": prot.career.current_occupation.title if prot.career.current_occupation else None,
        "ocean": list(ocean) if ocean else None,
        "location_id": getattr(prot, "location_id", "hometown"),
        "religion_id": getattr(prot, "religion_id", None),
        "fame_score": round(getattr(prot, "fame_score", 0.0), 4),
        "karma": round(getattr(prot, "karma", 0.0), 2),
        "coping_traits": list(getattr(prot, "coping_traits", [])),
        "hobbies": [
            {"name": h.name, "engagement": round(h.engagement_level, 2)}
            for h in getattr(prot, "hobbies", [])
        ],
        "aspirations": [
            {"id": a.id, "title": a.title, "progress": round(a.progress, 3), "achieved": a.achieved}
            for a in getattr(prot, "aspirations", [])
        ],
        "finances": (
            {
                "liquid_savings": round(prot.finances.liquid_savings, 2),
                "annual_income": round(prot.finances.annual_income, 2),
                "debt_principal": round(prot.finances.debt_principal, 2),
                "net_worth": round(prot.finances.net_worth, 2),
            }
            if getattr(prot, "finances", None)
            else None
        ),
    }


def _serialize_event(ev: Any) -> dict[str, Any]:
    return {
        "year": ev.year,
        "category": ev.category,
        "title": ev.title,
        "description": ev.description[:240],
        "tags": list(ev.tags),
        "valence": round(_event_valence(ev), 3),
        # SSOT provenance — every public event payload surfaces where it
        # came from so clients can audit "did the player author this or
        # did autoplay sneak it in?" (invariant 7).
        "origin": getattr(ev, "origin", "legacy"),
        "cause_id": getattr(ev, "cause_id", None),
    }


def _event_valence(ev: Any) -> float:
    """Best-effort signed valence — mirrors the consequence agent's table."""
    impact_perf = ev.impacts.get("performance_score", 0.0) if ev.impacts else 0.0
    impact_stress = ev.impacts.get("stress_load", 0.0) if ev.impacts else 0.0
    return max(-1.0, min(1.0, 0.4 * impact_perf - 0.4 * impact_stress))


# Tags that mark an event as worth a headline regardless of raw impact.
# Shared by get_recap's ranking and play_turn's decision-point detection
# so "what matters" has exactly one definition.
_HIGH_SIGNAL_TAGS: frozenset[str] = frozenset({
    "achievement", "ribbon", "marriage", "loss",
    "fame", "death", "infamy", "tragedy", "milestone", "birth",
})


def _headline_score(ev: Any) -> float:
    """Rank events by impact magnitude + ripple depth + high-signal tags."""
    impact = max((abs(v) for v in (ev.impacts or {}).values()), default=0.0)
    ripple = float(getattr(ev, "ripple_horizon", 0))
    tag_bonus = sum(1.0 for t in ev.tags if t in _HIGH_SIGNAL_TAGS)
    return impact + 0.25 * ripple + 0.75 * tag_bonus


def _load_or_raise(life_id: str) -> WorldState:
    try:
        return load_world(life_id)
    except FileNotFoundError as e:
        raise ValueError(f"no saved life with id '{life_id}'") from e
    except LifeLockedError as e:
        raise RuntimeError(f"life '{life_id}' is locked by another session: {e}") from e


def _save_or_raise(world: WorldState, life_id: str | None) -> str:
    try:
        path = save_world(world, life_id=life_id)
    except SaveError as e:
        raise RuntimeError(f"failed to save '{life_id}': {e.cause}") from e
    return path.stem


def _catchup_with_lock(world: WorldState, life_id: str) -> tuple[int, list[Any], bool]:
    """Apply pending autoplay catch-up under per-life lock.

    Returns ``(catchup_years, catchup_events, skipped)``. When the lock
    is held by another process (autoplay LaunchAgent mid-tick, or a
    sibling MCP call), ``skipped`` is True and the world is left
    unmodified — the tool still completes on the loaded snapshot rather
    than blocking the player on a millisecond-late background tick.
    """
    from aetherweave.simulation.autoplay import apply_pending

    with try_lifelock(life_id) as holder:
        if holder is None:
            return (0, [], True)
        catchup_years, catchup_events = apply_pending(world)
        # When years > 0 the world was mutated; persist before releasing
        # the lock so a concurrent caller sees the advanced state, not a
        # stale snapshot it would re-advance.
        if catchup_years > 0:
            _save_or_raise(world, life_id=life_id)
        return (catchup_years, catchup_events, False)


def _save_new_or_raise(world: WorldState) -> str:
    """Mint a fresh save id even when multiple lives are created in one
    second. ``save_world(None)`` historically used seed+unix-second; MCP
    continuation can create a child immediately after saving the source
    fixture, so we guard against same-second overwrite here.
    """
    from aetherweave.persistence.store import get_data_dir

    base = f"life_{world.seed}_{int(time.time())}"
    lives_dir = get_data_dir() / "lives"
    for attempt in range(10):
        suffix = "" if attempt == 0 else f"_{secrets.token_hex(4)}"
        candidate = f"{base}{suffix}"
        if not (lives_dir / f"{candidate}.json").exists():
            return _save_or_raise(world, life_id=candidate)
    return _save_or_raise(world, life_id=f"{base}_{secrets.token_hex(8)}")


def _bounded_int(value: int, *, lo: int, hi: int) -> int:
    return max(lo, min(hi, int(value)))


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _ensure_repo_scripts_importable() -> None:
    root = _repo_root()
    if (root / "scripts").exists() and str(root) not in sys.path:
        sys.path.insert(0, str(root))


def _challenge_payload(challenge_id: str | None) -> dict[str, str] | None:
    if not challenge_id:
        return None
    try:
        ch = get_challenge(challenge_id)
    except KeyError:
        return {"id": challenge_id, "title": challenge_id, "description": "", "success_hints": ""}
    return {
        "id": ch.id,
        "title": ch.title,
        "description": ch.description,
        "success_hints": ch.success_hints,
    }


def _world_challenge(world: WorldState) -> dict[str, str] | None:
    challenge_id = world.storyteller_bias.get("challenge_id")
    return _challenge_payload(str(challenge_id)) if challenge_id else None


def _character_payload(world: WorldState, char_id: str) -> dict[str, Any]:
    char = world.characters[char_id]
    return {
        "id": char.id,
        "name": char.name,
        "age": world.current_year - char.birth_year,
        "birth_year": char.birth_year,
        "death_year": char.death_year,
        "alive": char.death_year is None,
    }


def _tool_names() -> list[str]:
    manager = getattr(mcp, "_tool_manager", None)
    tools = getattr(manager, "_tools", {})
    if isinstance(tools, dict):
        return sorted(str(name) for name in tools)
    return []


# -----------------------------------------------------------------------
# tools
# -----------------------------------------------------------------------


@mcp.tool()
def list_challenges() -> list[dict[str, str]]:
    """List every built-in challenge mode that can be passed to
    start_new_life(challenge_id=...). These are the same ids the CLI
    exposes through ``aetherweave new --challenge list``.
    """
    out: list[dict[str, str]] = []
    for challenge_id in list_challenge_ids():
        ch = get_challenge(challenge_id)
        out.append({
            "id": ch.id,
            "title": ch.title,
            "description": ch.description,
            "success_hints": ch.success_hints,
        })
    return out


@mcp.tool()
def start_new_life(
    seed: int | None = None,
    name: str | None = None,
    challenge_id: str | None = None,
) -> dict[str, Any]:
    """Mint a new life with the given seed + name, optionally applying a
    challenge mode id from list_challenges. Returns the assigned life_id
    (use it with every other tool) plus the initial protagonist snapshot.
    A random seed is chosen if you don't pass one.
    """
    import time as _time
    if seed is None:
        seed = int(_time.time()) % 999_999
    world = create_initial_world(seed=seed, name=name)
    challenge_info = None
    if challenge_id:
        try:
            challenge = get_challenge(challenge_id)
        except KeyError as e:
            raise ValueError(f"unknown challenge '{challenge_id}'") from e
        apply_challenge(world, challenge)
        world.storyteller_bias["challenge_id"] = challenge.id
        challenge_info = _challenge_payload(challenge.id)
    life_id = _save_new_or_raise(world)
    return {
        "life_id": life_id,
        "seed": seed,
        "year": world.current_year,
        "challenge": challenge_info,
        "protagonist": _serialize_protagonist(world),
    }


@mcp.tool()
def list_lives() -> list[dict[str, Any]]:
    """List every saved life on disk with id, seed, current year and
    protagonist name. Pass any life_id from the result to the per-life
    tools.
    """
    return [
        {
            "life_id": entry["id"],
            "seed": entry.get("seed"),
            "current_year": entry.get("current_year"),
            "protagonist": entry.get("protagonist", ""),
            "updated": entry.get("updated"),
        }
        for entry in _list_saved()
    ]


@mcp.tool()
def get_state(life_id: str, recent_events: int = 5) -> dict[str, Any]:
    """Read the current snapshot of a life: protagonist stats, traits,
    aspirations, finances, plus the last ``recent_events`` events from
    the world log. Applies any pending background catch-up before
    serializing so the snapshot reflects elapsed wall-clock time.
    """
    world = _load_or_raise(life_id)
    catchup_years, catchup_events, catchup_skipped = _catchup_with_lock(world, life_id)
    world.last_viewed_at = int(time.time())
    _save_or_raise(world, life_id=life_id)
    log = world.event_log[-recent_events:] if recent_events > 0 else []
    return {
        "life_id": life_id,
        "world_year": world.current_year,
        "challenge": _world_challenge(world),
        "protagonist": _serialize_protagonist(world),
        "recent_events": [_serialize_event(e) for e in log],
        "active_ripples": len(world.active_ripples),
        "memories_total": len(world.protagonist().memories),
        "catchup_years": catchup_years,
        "catchup_event_count": len(catchup_events),
        "catchup_skipped": catchup_skipped,
    }


@mcp.tool()
def get_canonical(life_id: str) -> dict[str, Any]:
    """The ONE canonical 'what is true right now' snapshot. Always derived
    from structured state — never from memories or the event log.

    Returns a dict containing:
      * ``life_id``     — the requested life id
      * ``state``       — the full ``get_state``-shaped snapshot
      * ``life_context`` — the derived LifeContext fields (status,
        driving_cause, sentence year-of-term / total / remaining)
      * ``prose``       — a deterministic paragraph from
        ``NarrativeWeaver.canonical_summary(world)`` — every fact in
        the prose is backed by a structured field
      * ``invariants_ok`` — True when the SSOT contract holds
      * ``invariant_violations`` — empty when ok, else a list of human-
        readable rule violations

    The invariants are the public SSOT contract: when a status is
    'incarcerated' the protagonist has no income and no occupation;
    ribbon ids in ``earned_ribbons`` are unique and present in the
    ribbon catalog; prose-mentioned location / partner are backed by
    structured state; etc. Both Grok and Claude calling get_canonical
    on the same world receive the SAME prose — there is no divergence
    between 'free drug lord' and 'incarcerated arsonist'.
    """
    from aetherweave.agents.legacy import load_ribbon_catalog
    from aetherweave.agents.narrative_weaver import NarrativeWeaver
    from aetherweave.simulation.life_context import derive_life_context

    world = _load_or_raise(life_id)
    if world.autoplay_enabled:
        _catchup_with_lock(world, life_id)
    world.last_viewed_at = int(time.time())
    ctx = derive_life_context(world)
    _save_or_raise(world, life_id=life_id)

    prot = world.protagonist()
    state = {
        "life_id": life_id,
        "world_year": world.current_year,
        "challenge": _world_challenge(world),
        "protagonist": _serialize_protagonist(world),
        "recent_events": [_serialize_event(e) for e in world.event_log[-5:]],
        "active_ripples": len(world.active_ripples),
        "memories_total": len(prot.memories),
    }
    prose = NarrativeWeaver.canonical_summary(world)

    # WHY: SSOT contract checks. These are the same shape the test
    # suite enforces; a non-empty violation list is the structured
    # equivalent of "you are wrong about reality".
    violations: list[str] = []
    if ctx.status == "incarcerated":
        if prot.finances is not None and prot.finances.annual_income != 0:
            violations.append(
                f"status=='incarcerated' but annual_income={prot.finances.annual_income}"
            )
        if prot.career.current_occupation is not None:
            violations.append(
                f"status=='incarcerated' but current_occupation="
                f"{prot.career.current_occupation.title!r} is set"
            )

    if len(prot.earned_ribbons) != len(set(prot.earned_ribbons)):
        violations.append("earned_ribbons contains duplicates")

    try:
        catalog_ids = {r.id for r in load_ribbon_catalog()}
        unknown_ribbons = [rid for rid in prot.earned_ribbons if rid not in catalog_ids]
        if unknown_ribbons:
            violations.append(
                f"earned_ribbons references unknown ids: {unknown_ribbons}"
            )
    except (FileNotFoundError, ValueError):
        # Catalog missing or malformed is a separate operational issue —
        # don't conflate with an invariant violation here.
        pass

    # Prose-truth: when the prose names a concrete location, the
    # protagonist's location_id MUST be non-empty. The canonical_summary
    # writes "in no fixed location" when location_id is falsy, so we
    # only flag the case where prose claims a place but state has none.
    if not prot.location_id and "in no fixed location" not in prose.lower():
        violations.append("prose mentions location but location_id is empty")

    from aetherweave.agents.narrative_weaver import _canonical_partner_name
    partner_name = _canonical_partner_name(world)
    prose_lc = prose.lower()
    if partner_name is None and "no partner" not in prose_lc:
        violations.append("prose mentions a partner but graph has no romantic edge")

    # Fog of Self — the god-view shows BOTH the protagonist's belief about
    # themselves AND the truth, plus the labelled gap. (The prose above is
    # unchanged TRUTH; this block is the decode surface that makes the
    # self-deception legible without ever making a prose clause lie.)
    from aetherweave.agents.fog_of_self import (
        SELF_AXES,
        axis_divergences,
        compute_self_fog,
        compute_truth,
    )

    fog = compute_self_fog(prot)
    truth_axes = compute_truth(prot)
    divs = axis_divergences(prot)
    most_deluded = (
        max(SELF_AXES, key=lambda a: abs(divs[a])) if prot.self_image else None
    )
    self_perception = {
        "self_fog": round(fog, 3),
        "axes": {
            a: {
                "believes": round(prot.self_image.get(a, truth_axes[a]), 3),
                "truth": round(truth_axes[a], 3),
                "divergence": round(divs[a], 3),
            }
            for a in SELF_AXES
        },
        "most_deluded_about": most_deluded,
    }

    # Generative-NPC cognition — how the ROOM reads the protagonist vs the
    # truth. Labelled belief alongside truth (god-view), so the prose stays
    # faithful while the misperception is legible.
    from aetherweave.agents.npc_cognition import (
        READ_AXES,
        consensus_read,
        objective_character,
        read_divergence,
    )

    npc_truth = objective_character(prot)
    npc_consensus = consensus_read(world)
    how_others_see_me = {
        "read_divergence": round(read_divergence(world), 3),
        "the_room_believes": (
            {a: round(npc_consensus[a], 3) for a in READ_AXES} if npc_consensus else None
        ),
        "truth": {a: round(npc_truth[a], 3) for a in READ_AXES},
    }

    return {
        "life_id": life_id,
        "state": state,
        "life_context": {
            "status": ctx.status,
            "driving_cause": ctx.driving_cause,
            "remaining_sentence_years": ctx.remaining_sentence_years,
            "sentence_year_of_term": ctx.sentence_year_of_term,
            "sentence_total_years": ctx.sentence_total_years,
        },
        "prose": prose,
        "self_perception": self_perception,
        "how_others_see_me": how_others_see_me,
        "invariants_ok": len(violations) == 0,
        "invariant_violations": violations,
    }


@mcp.tool()
def get_recap(life_id: str, since_unix: int | None = None) -> dict[str, Any]:
    """Answer 'what has she been up to?' — advance background time via
    autoplay, then summarize what happened since the player last looked.

    Pipeline:
    1. Snapshot pre-catchup karma, year, and event-log length.
    2. Call autoplay.apply_pending(world) so background ticks land before
       reporting (no-op if autoplay is off or nothing is due).
    3. Resolve since_unix from caller > world.last_viewed_at > now - 86400.
    4. Collect events that landed during catchup, plus any older events
       in the year-window when the caller asks for a longer look-back
       than the catchup alone covers.
    5. Stamp world.last_viewed_at to now so the next call slides forward.
    6. Rank the top 5 headlines by impact magnitude, ripple-horizon depth,
       and presence of high-signal tags (achievement, ribbon, marriage,
       loss, fame, death).
    7. Compose a short friendly narrative (<=600 chars) that names the
       protagonist, mentions the gap in years, and folds in the headlines.
    """
    world = _load_or_raise(life_id)
    prot = world.protagonist()

    # WHY: snapshot before catch-up so we can scope to the catch-up
    # tail and compute karma_delta around the autoplay decay step.
    pre_year = world.current_year
    pre_event_count = len(world.event_log)
    pre_karma = prot.karma

    advanced, catchup_events_from_helper, catchup_skipped = _catchup_with_lock(world, life_id)

    now = int(time.time())
    # WHY: caller param wins; falls back to the stamp set by the previous
    # get_recap/get_state; otherwise defaults to "last 24 hours" so a
    # first-ever call still has a non-trivial window.
    if since_unix is None:
        since_unix = world.last_viewed_at if world.last_viewed_at is not None else (now - 86400)
    since_unix = int(since_unix)

    # Catch-up tail — everything appended during apply_pending. We re-slice
    # the log rather than trust the helper's list so the order matches the
    # older-window fill below and stays robust if catch-up appended via a
    # path the helper's tuple doesn't see.
    catchup_events = list(world.event_log[pre_event_count:])
    if not catchup_events and catchup_events_from_helper:
        catchup_events = list(catchup_events_from_helper)

    # Older-window fill — only when the caller asks for a deeper look-back
    # than this catchup covered. We bridge unix-seconds to in-game years
    # via the autoplay tick rate. If autoplay is off, the bridge collapses
    # to "include nothing before catchup", which is honest for a quiet life.
    older_window: list[Any] = []
    if since_unix < (world.last_viewed_at or now):
        seconds_per_year = max(60, world.autoplay_tick_minutes * 60)
        gap_seconds = max(0, now - since_unix)
        gap_years = min(50, gap_seconds // seconds_per_year)
        cutoff_year = pre_year - int(gap_years)
        older_window = [
            ev for ev in world.event_log[:pre_event_count]
            if ev.year >= cutoff_year
        ]

    candidates = older_window + catchup_events
    total_events_since_last_view = len(candidates)

    karma_delta = round(prot.karma - pre_karma, 2)

    # Stamp viewing time before serializing so the response and saved
    # world agree on "now".
    world.last_viewed_at = now

    # Rank headlines: impact magnitude + ripple depth + high-signal tags.
    ranked = sorted(candidates, key=_headline_score, reverse=True)
    headlines = [_serialize_event(ev) for ev in ranked[:5]]

    # Narrative — short, friendly, names the protagonist and the gap.
    years_word = "year" if advanced == 1 else "years"
    if advanced == 0 and total_events_since_last_view == 0:
        narrative = f"{prot.name} has been quiet — no new chapters since you last looked."
    else:
        head_titles = [h["title"] for h in headlines[:3]]
        opener = (
            f"{prot.name} lived through {advanced} more {years_word}"
            if advanced > 0
            else f"{prot.name} hasn't moved on the clock"
        )
        if head_titles:
            joined = (
                ", ".join(head_titles[:-1]) + " and " + head_titles[-1]
                if len(head_titles) > 1
                else head_titles[0]
            )
            narrative = f"{opener}. Highlights: {joined}."
        else:
            narrative = f"{opener} but nothing of note stuck."
    if len(narrative) > 600:
        narrative = narrative[:597] + "..."

    _save_or_raise(world, life_id=life_id)

    age = world.current_year - prot.birth_year
    return {
        "life_id": life_id,
        "years_advanced_during_catchup": advanced,
        "total_events_since_last_view": total_events_since_last_view,
        "headline_events": headlines,
        "karma_delta": karma_delta,
        "narrative": narrative,
        "current_year": world.current_year,
        "current_age": age,
        "alive": prot.death_year is None,
        "catchup_skipped": catchup_skipped,
    }


@mcp.tool()
def set_autoplay(
    life_id: str,
    enabled: bool = True,
    tick_minutes: int = 15,
) -> dict[str, Any]:
    """Turn background life progression on or off for a saved life. When
    enabled, the world ticks one in-game year per tick_minutes of real-
    world time. tick_minutes clamps to [1, 1440]. Default 15 = ~96
    in-game years per real day.
    """
    from aetherweave.simulation.autoplay import (
        disable_autoplay,
        enable_autoplay,
    )

    world = _load_or_raise(life_id)
    if enabled:
        # enable_autoplay already clamps tick_minutes into [1, 1440].
        enable_autoplay(world, tick_minutes=int(tick_minutes))
    else:
        disable_autoplay(world)
    _save_or_raise(world, life_id=life_id)
    return {
        "life_id": life_id,
        "autoplay_enabled": world.autoplay_enabled,
        "autoplay_tick_minutes": world.autoplay_tick_minutes,
        "last_autoplay_at": world.last_autoplay_at,
    }


@mcp.tool()
def pause_life(life_id: str) -> dict[str, Any]:
    """Soft-pause an autoplay life. Time spent paused does not count
    against catch-up budget on resume.
    """
    from aetherweave.simulation.autoplay import pause_autoplay

    world = _load_or_raise(life_id)
    pause_autoplay(world)
    _save_or_raise(world, life_id=life_id)
    return {
        "life_id": life_id,
        "paused_at": world.paused_at,
    }


@mcp.tool()
def resume_life(life_id: str) -> dict[str, Any]:
    """Resume a paused autoplay life. Shifts last_autoplay_at forward by
    the pause duration so time spent paused does not burn catch-up budget.
    """
    from aetherweave.simulation.autoplay import resume_autoplay

    world = _load_or_raise(life_id)
    resume_autoplay(world)
    _save_or_raise(world, life_id=life_id)
    return {
        "life_id": life_id,
        "paused_at": world.paused_at,
        "last_autoplay_at": world.last_autoplay_at,
    }


@mcp.tool()
def step_year(life_id: str) -> dict[str, Any]:
    """Advance ONE simulated year. Returns the narrative for the year,
    the events that fired, and the updated protagonist snapshot. Persists
    the new state to disk before returning. Applies any pending background
    catch-up first so the manual tick lands on a current world.
    """
    world = _load_or_raise(life_id)
    catchup_years, catchup_events, catchup_skipped = _catchup_with_lock(world, life_id)
    if world.protagonist().death_year is not None:
        _save_or_raise(world, life_id=life_id)
        return {
            "life_id": life_id,
            "narrative": "",
            "events": [_serialize_event(e) for e in catchup_events],
            "death_occurred": catchup_years > 0,
            "protagonist": _serialize_protagonist(world),
            "catchup_years": catchup_years,
            "catchup_event_count": len(catchup_events),
            "catchup_skipped": catchup_skipped,
            "note": "Protagonist is already deceased. Use get_postmortem.",
        }
    director = default_director(world)
    res = director.run_year()
    _save_or_raise(world, life_id=life_id)
    return {
        "life_id": life_id,
        "year": res.year,
        "narrative": res.narrative,
        "events": [_serialize_event(e) for e in res.events],
        "death_occurred": res.death_occurred,
        "protagonist": _serialize_protagonist(world),
        "catchup_years": catchup_years,
        "catchup_event_count": len(catchup_events),
        "catchup_skipped": catchup_skipped,
    }


@mcp.tool()
def fast_forward(life_id: str, years: int = 5) -> dict[str, Any]:
    """Advance several years at once. Stops early on death. Returns the
    list of per-year narratives + the final protagonist snapshot.
    ``years`` is capped at 20 per call so a runaway request stays bounded.
    Applies pending background catch-up before the requested ff run.
    """
    years = max(1, min(20, int(years)))
    world = _load_or_raise(life_id)
    catchup_years, catchup_events, catchup_skipped = _catchup_with_lock(world, life_id)
    if world.protagonist().death_year is not None:
        _save_or_raise(world, life_id=life_id)
        return {
            "life_id": life_id,
            "years_advanced": 0,
            "narratives": [],
            "death_occurred": catchup_years > 0,
            "protagonist": _serialize_protagonist(world),
            "catchup_years": catchup_years,
            "catchup_event_count": len(catchup_events),
            "catchup_skipped": catchup_skipped,
            "note": "Protagonist is already deceased.",
        }
    director = default_director(world)
    narratives: list[dict[str, Any]] = []
    died = False
    for _ in range(years):
        res = director.run_year()
        narratives.append({
            "year": res.year,
            "narrative": res.narrative,
            "death_occurred": res.death_occurred,
        })
        if res.death_occurred:
            died = True
            break
    _save_or_raise(world, life_id=life_id)
    return {
        "life_id": life_id,
        "years_advanced": len(narratives),
        "narratives": narratives,
        "death_occurred": died,
        "protagonist": _serialize_protagonist(world),
        "catchup_years": catchup_years,
        "catchup_event_count": len(catchup_events),
        "catchup_skipped": catchup_skipped,
    }


def _resolve_turn_choice(
    world: WorldState, description: str, category: str | None = None,
) -> ActionIntent:
    """Execute an exact current menu label as offered; parse other prose."""
    from aetherweave.llm.intent import ALLOWED_CATEGORIES, parse_intent
    from aetherweave.simulation.actions import CUSTOM_SENTINEL, derive_options

    explicit_category = category if category in ALLOWED_CATEGORIES else None
    age = world.current_year - world.protagonist().birth_year
    label = description.strip()
    for option in derive_options(world, age):
        if (
            option.description != CUSTOM_SENTINEL
            and option.description == label
            and (explicit_category is None or explicit_category == option.category)
        ):
            return option
    if explicit_category is not None:
        return ActionIntent(category=explicit_category, description=description, intensity=1.0)
    return parse_intent(description)


@mcp.tool()
def submit_action(life_id: str, description: str, category: str | None = None) -> dict[str, Any]:
    """Run one year using a current menu label or a free-text action.

    Exact menu labels retain their category and intensity. Otherwise,
    parse free text as in the TUI, unless a valid explicit category is
    supplied. Resolve the choice after pending background catch-up.
    """
    world = _load_or_raise(life_id)
    catchup_years, catchup_events, catchup_skipped = _catchup_with_lock(world, life_id)
    if world.protagonist().death_year is not None:
        _save_or_raise(world, life_id=life_id)
        return {
            "life_id": life_id,
            "narrative": "",
            "events": [_serialize_event(e) for e in catchup_events],
            "death_occurred": catchup_years > 0,
            "protagonist": _serialize_protagonist(world),
            "catchup_years": catchup_years,
            "catchup_event_count": len(catchup_events),
            "catchup_skipped": catchup_skipped,
            "note": "Protagonist is already deceased — actions no longer take.",
        }
    intent = _resolve_turn_choice(world, description, category)
    director = default_director(world)
    res = director.run_year(intent)
    _save_or_raise(world, life_id=life_id)
    return {
        "life_id": life_id,
        "year": res.year,
        "action": {
            "category": intent.category,
            "description": intent.description,
            "intensity": round(intent.intensity, 2),
        },
        "narrative": res.narrative,
        "events": [_serialize_event(e) for e in res.events],
        "death_occurred": res.death_occurred,
        "protagonist": _serialize_protagonist(world),
        "catchup_years": catchup_years,
        "catchup_event_count": len(catchup_events),
        "catchup_skipped": catchup_skipped,
    }


# -----------------------------------------------------------------------
# play_turn — the one-call play loop for LLM players
# -----------------------------------------------------------------------


def _turn_snapshot(world: WorldState) -> dict[str, Any]:
    """Cheap structured-state checkpoints _detect_decision_point compares
    across a simulated year. Pure reads — no mutation, no RNG."""
    from aetherweave.simulation.life_context import derive_life_context

    prot = world.protagonist()
    return {
        "status": derive_life_context(world).status,
        "critical_clocks": {c.name for c in world.active_clocks if c.is_critical()},
        "ribbon_count": len(prot.earned_ribbons),
        "milestone_count": sum(len(a.milestones_completed) for a in prot.aspirations),
        "achieved_count": sum(1 for a in prot.aspirations if a.achieved),
        "hooks_against": sum(1 for h in world.hooks if h.target_id == prot.id),
        "exposed_secrets": sum(
            1 for s in world.secrets if s.subject_id == prot.id and s.exposed
        ),
    }


def _detect_decision_point(
    pre: dict[str, Any], world: WorldState, events: list[Any]
) -> str | None:
    """Why should the player stop drifting and decide something? Returns a
    human-readable reason, or None when the year stayed quiet. Structured
    deltas (status / clocks / milestones / leverage) outrank raw event
    noise; the event check only fires on high-signal tags, deep ripples,
    or large stat swings."""
    post = _turn_snapshot(world)
    if post["status"] != pre["status"]:
        return f"status changed: {pre['status']} -> {post['status']}"
    new_critical = post["critical_clocks"] - pre["critical_clocks"]
    if new_critical:
        return f"clock went critical: {sorted(new_critical)[0]}"
    if post["achieved_count"] > pre["achieved_count"]:
        return "aspiration achieved"
    if post["milestone_count"] > pre["milestone_count"]:
        return "aspiration milestone reached"
    if post["ribbon_count"] > pre["ribbon_count"]:
        return "ribbon earned"
    if post["hooks_against"] > pre["hooks_against"]:
        return "someone now holds leverage over you"
    if post["exposed_secrets"] > pre["exposed_secrets"]:
        return "a secret was exposed"
    for ev in events:
        # Background-NPC milestones ("Theo Park married") carry the
        # third_party tag — they are the world's texture, not the
        # protagonist's dilemma, so they never stop the turn.
        if "third_party" in ev.tags:
            continue
        if any(t in _HIGH_SIGNAL_TAGS for t in ev.tags):
            return f"major event: {ev.title}"
        if float(getattr(ev, "ripple_horizon", 0)) >= 8:
            return f"long-shadow event: {ev.title}"
        if max((abs(v) for v in (ev.impacts or {}).values()), default=0.0) >= 10:
            return f"hard swing: {ev.title}"
    return None


def _turn_stakes(world: WorldState) -> dict[str, Any]:
    """What hangs over the protagonist right now — only populated keys are
    returned so a quiet life yields a small payload."""
    from aetherweave.agents.aspirations_agent import load_aspirations_catalog
    from aetherweave.simulation.life_context import derive_life_context

    prot = world.protagonist()
    ctx = derive_life_context(world)
    stakes: dict[str, Any] = {}

    if ctx.status != "free":
        stakes["status"] = ctx.status
        if ctx.remaining_sentence_years:
            stakes["remaining_sentence_years"] = ctx.remaining_sentence_years

    clocks = [
        {"name": c.name, "remaining": c.current, "span": c.max, "critical": c.is_critical()}
        for c in world.active_clocks
    ]
    if clocks:
        stakes["clocks"] = clocks

    warnings: list[str] = []
    if prot.health.vitality < 50:
        warnings.append(f"vitality is low ({prot.health.vitality:.0f}/100)")
    if prot.health.stress_load > 0.6:
        warnings.append(f"stress is high ({prot.health.stress_load:.2f})")
    fin = getattr(prot, "finances", None)
    if fin is not None and fin.debt_principal > max(0.0, fin.liquid_savings):
        warnings.append("debt exceeds savings")
    if warnings:
        stakes["warnings"] = warnings

    templates = {t.id: t for t in load_aspirations_catalog()}
    goals = []
    for asp in prot.aspirations:
        if asp.achieved:
            continue
        tpl = templates.get(asp.id)
        ms = list(tpl.milestones) if (tpl and tpl.milestones) else []
        done = set(asp.milestones_completed)
        goals.append({
            "aspiration": asp.title,
            "progress": round(asp.progress, 3),
            "next_milestone": next((m.title for m in ms if m.id not in done), None),
        })
    if goals:
        stakes["aspirations"] = goals

    hooks_against = sum(1 for h in world.hooks if h.target_id == prot.id)
    buried = sum(1 for s in world.secrets if s.subject_id == prot.id and not s.exposed)
    if hooks_against or buried:
        stakes["leverage"] = {
            "hooks_against_you": hooks_against,
            "buried_secrets": buried,
        }
    return stakes


def _choice_reason(world: WorldState, category: str) -> str | None:
    """One factual clause on why this menu option matters right now."""
    prot = world.protagonist()
    if category == "health":
        if prot.health.vitality < 70:
            return f"vitality {prot.health.vitality:.0f}/100 and sagging"
        if prot.health.stress_load > 0.45:
            return f"stress load {prot.health.stress_load:.2f}"
    if category == "career" and prot.career.current_occupation is None:
        return "no current occupation"
    if category == "risk" and prot.traits.risk_tolerance > 0.3:
        return "high risk_tolerance trait — bold plays hit harder both ways"
    return None


def _turn_choices(world: WorldState) -> list[dict[str, Any]]:
    """The decision menu for the next play_turn call: the same age-shaped
    options the TUI's Decision modal derives, each annotated with a
    stake-aware reason, plus the always-open free-text contract."""
    from aetherweave.simulation.actions import CUSTOM_SENTINEL, derive_options

    prot = world.protagonist()
    age = world.current_year - prot.birth_year
    out: list[dict[str, Any]] = []
    for opt in derive_options(world, age):
        if opt.description == CUSTOM_SENTINEL:
            continue
        entry: dict[str, Any] = {
            "choice": opt.description,
            "category": opt.category,
            "intensity": round(opt.intensity, 2),
        }
        why = _choice_reason(world, opt.category)
        if why:
            entry["why_now"] = why
        out.append(entry)
    out.append({
        "choice": "<anything you can describe>",
        "category": "freeform",
        "note": (
            "send an exact menu label to apply it as shown, or pass other prose "
            "as `choice` to parse it; for load-bearing world mutations "
            "(crimes, windfalls, moves) use author_event instead"
        ),
    })
    return out


@mcp.tool()
def play_turn(
    life_id: str,
    choice: str | None = None,
    max_years: int = 3,
) -> dict[str, Any]:
    """THE one-call play loop — act, then live forward until something
    demands a decision. Designed for LLM players: a single call returns
    everything a turn needs (what happened, what is at stake, what you
    can do next) instead of a step_year / get_state / available_actions
    round-trip.

    * ``choice`` — optional exact current menu label or free text. A menu
      label preserves its category and intensity; other prose goes through
      the intent parser. Applies to the first year. Omit it to drift.
    * ``max_years`` — how many quiet years (1-10, default 3) to advance
      before returning anyway. The turn stops EARLY at the first
      meaningful decision point: death, a LifeContext status change
      (arrest, hospitalization, release), a clock going critical, an
      aspiration milestone or achievement, a new ribbon, fresh blackmail
      leverage, an exposed secret, or a high-signal event.

    Returns ``stop_reason``, per-year narratives, the turn's headline
    events, current ``stakes`` (clocks, warnings, aspirations, leverage)
    and the ``choices`` menu for the next call. After death the stakes
    and choices are omitted — use get_postmortem or continue_as_child.
    """
    max_years = _bounded_int(max_years, lo=1, hi=10)
    world = _load_or_raise(life_id)
    catchup_years, catchup_events, catchup_skipped = _catchup_with_lock(world, life_id)
    if world.protagonist().death_year is not None:
        _save_or_raise(world, life_id=life_id)
        return {
            "life_id": life_id,
            "stop_reason": "deceased",
            "years_advanced": 0,
            "narratives": [],
            "headline_events": [_serialize_event(e) for e in catchup_events],
            "protagonist": _serialize_protagonist(world),
            "catchup_years": catchup_years,
            "catchup_skipped": catchup_skipped,
            "note": (
                "Protagonist is deceased. Use get_postmortem for the reckoning, "
                "or continue_as_child to carry the world forward."
            ),
        }

    intent = _resolve_turn_choice(world, choice) if choice and choice.strip() else None
    director = default_director(world)
    narratives: list[dict[str, Any]] = []
    turn_events: list[Any] = []
    stop_reason = "max_years"
    for i in range(max_years):
        pre = _turn_snapshot(world)
        res = director.run_year(intent if i == 0 else None)
        narratives.append({"year": res.year, "narrative": res.narrative})
        turn_events.extend(res.events)
        if res.death_occurred:
            stop_reason = "death"
            break
        why = _detect_decision_point(pre, world, res.events)
        if why is not None:
            stop_reason = f"decision_point: {why}"
            break
    _save_or_raise(world, life_id=life_id)

    prot = world.protagonist()
    headlines = sorted(turn_events, key=_headline_score, reverse=True)[:5]
    out: dict[str, Any] = {
        "life_id": life_id,
        "stop_reason": stop_reason,
        "action": (
            {
                "category": intent.category,
                "description": intent.description,
                "intensity": round(intent.intensity, 2),
            }
            if intent
            else None
        ),
        "years_advanced": len(narratives),
        "year": world.current_year,
        "age": world.current_year - prot.birth_year,
        "narratives": narratives,
        "headline_events": [_serialize_event(e) for e in headlines],
        "protagonist": _serialize_protagonist(world),
        "catchup_years": catchup_years,
        "catchup_skipped": catchup_skipped,
    }
    if stop_reason == "death":
        out["note"] = (
            "The protagonist died this turn. Use get_postmortem for the full "
            "reckoning, or continue_as_child to keep the world alive."
        )
    else:
        out["stakes"] = _turn_stakes(world)
        out["choices"] = _turn_choices(world)
    return out


@mcp.tool()
def author_event(life_id: str, description: str) -> dict[str, Any]:
    """Author mode: type *what happens* and the world manifests it.

    Different from submit_action — which only nudges values + records
    intent. author_event classifies the free text via the rule-based
    classifier first, then (when AETHERWEAVE_LLM is configured to a
    real client and the regex tier returned a low-confidence moderate
    decision read) falls back to an LLM consult to refine the
    category / severity / karma_delta / tags. The resolved classification
    is then committed: concrete world mutations land
    (criminal_history, finances, location, death_year, fame, coping
    traits), karma updates, a real Event is appended with the
    appropriate ripple_horizon, and the year ticks normally so
    downstream agents react to the cascade.

    Response surface includes the classifier's ``confidence`` (0..1)
    and an optional ``ambiguity_hint`` string when the resolver still
    isn't sure (e.g. the LLM tier was unavailable AND the regex
    returned a catchall). A ``low_confidence_classification`` tag is
    appended to the emitted Event so postmortem / audit tooling can
    find these cases without re-classifying.

    Karma:
      * Each authored action contributes karma_delta to Character.karma
        (range [-100, 100]). Killing carries -40. Charity carries +8.
        Crime carries -10 to -25 depending on severity. Heroism +20.
      * Karma decays toward 0 by ~2%/year via the engine tick — a
        saint can sin and recover; a sinner can repent.
      * Bad karma slightly raises mortality (chaos finds you). Good
        karma slightly lowers it. The band is narrow (~±18% HR shift
        at the extremes) so karma never dominates the underlying
        health / age physics.

    Severity tiers map to consequence weight:
      * minor (0.3): everyday choices
      * moderate (1.0): significant life-shapers
      * major (2.0): life-changing — marriage, divorce, fame, illness,
        crime
      * catastrophic (3.0): the line that cannot be uncrossed —
        murder, the protagonist's own death

    Long-tail text that matches no specific pattern still produces a
    moderate decision event with mild karma drift — the surface
    "type anything and SOMETHING happens" is honored.
    """
    from aetherweave.llm import get_client
    from aetherweave.simulation.action_classifier import (
        SEVERITY_MODERATE,
        classify_action,
        compose_event,
        severity_label,
    )
    from aetherweave.simulation.events import apply_event_impacts

    world = _load_or_raise(life_id)
    catchup_years, catchup_events, catchup_skipped = _catchup_with_lock(world, life_id)
    prot = world.protagonist()
    if prot.death_year is not None:
        _save_or_raise(world, life_id=life_id)
        return {
            "life_id": life_id,
            "note": "Protagonist is already deceased — author_event is a no-op.",
            "protagonist": _serialize_protagonist(world),
            "catchup_years": catchup_years,
            "catchup_event_count": len(catchup_events),
            "catchup_skipped": catchup_skipped,
        }

    # Respect AETHERWEAVE_LLM env — returns NullLLM offline, Grok / OpenAI
    # when configured. classify_action ignores NullLLM, so the regex
    # path stays the only one exercised when no key is set.
    llm = get_client(world)
    classified = classify_action(description, world, llm=llm)
    classified.apply_mutations(world)

    # Update karma — clamped by the Pydantic field bounds (-100, 100).
    new_karma = max(-100.0, min(100.0, prot.karma + classified.karma_delta))
    prot.karma = new_karma

    # Low-confidence + moderate-severity reads land in the catchall band
    # and would otherwise look indistinguishable from a confident moderate
    # action downstream. Tag them so audit / postmortem tooling can find
    # the "I'm not sure what you meant" cases.
    low_conf = (
        classified.confidence < 0.4
        and classified.severity == SEVERITY_MODERATE
    )
    if low_conf and "low_confidence_classification" not in classified.tags:
        classified.tags.append("low_confidence_classification")

    # The authored Event is appended BEFORE the tick so ConsequenceAgent
    # registers its ripple, MemoryAgent indexes it into autobiography,
    # and the narrator sees it in this year's prose.
    event = compose_event(classified, world.current_year)
    apply_event_impacts(world, event)
    world.event_log.append(event)

    # If the action killed the protagonist directly, run the death-cause
    # bookkeeping and persist without ticking another year — the engine's
    # death check already covers most cases but a self-authored death
    # shortcut bypasses the Gompertz roll.
    self_killed = prot.death_year is not None
    director = default_director(world)
    if self_killed:
        # Don't tick agents after death — that would crash with the
        # post-death engine guard. Just save and return.
        _save_or_raise(world, life_id=life_id)
        return {
            "life_id": life_id,
            "year": world.current_year,
            "action": {
                "description": description,
                "category": classified.category,
                "severity": severity_label(classified.severity),
                "karma_delta": classified.karma_delta,
                "tags": classified.tags,
                "confidence": round(classified.confidence, 3),
                "ambiguity_hint": classified.ambiguity_hint,
            },
            "karma": prot.karma,
            "narrative": event.description,
            "events": [_serialize_event(event)],
            "death_occurred": True,
            "protagonist": _serialize_protagonist(world),
            "catchup_years": catchup_years,
            "catchup_event_count": len(catchup_events),
            "catchup_skipped": catchup_skipped,
        }

    # Normal path — run the year so all agents react to the cascade.
    res = director.run_year(None)
    _save_or_raise(world, life_id=life_id)
    # Pre-pend the authored event so the API contract reads "everything
    # that landed this year". run_year only returns events emitted by
    # the tick itself; the authored event was appended before the tick.
    all_events = [event, *res.events]
    return {
        "life_id": life_id,
        "year": res.year,
        "action": {
            "description": description,
            "category": classified.category,
            "severity": severity_label(classified.severity),
            "karma_delta": classified.karma_delta,
            "tags": classified.tags,
            "confidence": round(classified.confidence, 3),
            "ambiguity_hint": classified.ambiguity_hint,
        },
        "karma": prot.karma,
        "narrative": res.narrative,
        "events": [_serialize_event(e) for e in all_events],
        "death_occurred": res.death_occurred,
        "protagonist": _serialize_protagonist(world),
        "catchup_years": catchup_years,
        "catchup_event_count": len(catchup_events),
        "catchup_skipped": catchup_skipped,
    }


@mcp.tool()
def political_status(life_id: str) -> dict[str, Any]:
    """Read the protagonist's civic / political surface: held office (or
    None), notoriety, and public fame score. Mirrors the fields the
    civic_politics classifier writes to."""
    world = _load_or_raise(life_id)
    prot = world.protagonist()
    return {
        "life_id": life_id,
        "political_office": prot.political_office,
        "notoriety": round(prot.notoriety, 3),
        "fame_score": round(prot.fame_score, 3),
    }


@mcp.tool()
def mafia_status(life_id: str) -> dict[str, Any]:
    """Read the protagonist's organised-crime surface: mafia rank,
    criminal record counts (total + caught), notoriety, and karma."""
    world = _load_or_raise(life_id)
    prot = world.protagonist()
    return {
        "life_id": life_id,
        "mafia_rank": prot.mafia_rank,
        "criminal_record_count": len(prot.criminal_history),
        "caught_count": sum(1 for c in prot.criminal_history if c.caught),
        "notoriety": round(prot.notoriety, 3),
        "karma": round(prot.karma, 2),
    }


@mcp.tool()
def cult_status(life_id: str) -> dict[str, Any]:
    """Read the protagonist's religious / cult surface: current religion
    id, cult follower count, and accumulated paranormal marks."""
    world = _load_or_raise(life_id)
    prot = world.protagonist()
    return {
        "life_id": life_id,
        "religion_id": prot.religion_id,
        "cult_followers": prot.cult_followers,
        "paranormal_marks": list(prot.paranormal_marks),
    }


@mcp.tool()
def inner_voices(life_id: str) -> dict[str, Any]:
    """Consult the council in the protagonist's head: the inner voices
    arguing RIGHT NOW about what to do — the Climber urging the risk, Dread
    counselling retreat, the Bottle whispering, the blood tempting, a ghost
    warning. Each voice is derived purely from structured state (traits,
    mood, coping mechanisms, bloodline, the dead you carry), so it can
    never lie about who you are. Read your own mind before you act — heed
    a voice or defy it. Also returns the lifelong-dominant voice (who has
    ruled you from the inside) from the psyche ledger."""
    from aetherweave.agents.fog_of_self import compute_self_fog
    from aetherweave.agents.inner_voice import (
        dominant_psyche_register,
        dominant_psyche_voice,
        summon_council,
    )

    world = _load_or_raise(life_id)
    prot = world.protagonist()
    # The live council is the PERCEPTION channel — summoned through the
    # protagonist's fog, so a self-deluded mind hears flattering voices and
    # the alarms sink. The lifelong-dominant voice below is read straight
    # off the psyche ledger (TRUTH), so this one surface shows both the
    # delusion and the truth the player must decode against it.
    council = summon_council(world, fog=compute_self_fog(prot))
    dom_id, dom_count = dominant_psyche_voice(prot.psyche)
    return {
        "life_id": life_id,
        "council": [
            {
                "voice": v.name,
                "register": v.register,
                "stance": v.stance,
                "intensity": round(v.intensity, 3),
                "says": v.line,
            }
            for v in council
        ],
        "loudest": council[0].name if council else None,
        "lifelong_dominant_voice": dom_id if dom_count else None,
        "lifelong_dominant_register": dominant_psyche_register(prot.psyche),
        "psyche_ledger": dict(prot.psyche),
    }


_FOG_BANDS = (
    (0.10, "clear-eyed"),
    (0.25, "a little self-deception"),
    (0.45, "hazy about themselves"),
    (1.01, "a stranger to themselves"),
)

# Axis-specific reading of a SIGNED divergence (belief - truth). Positive =
# believes better of themselves than warranted; negative = harsher on
# themselves than warranted.
_AXIS_PHRASE = {
    "warmth": ("believes themselves kinder than their deeds",
               "judges themselves colder than they truly are"),
    "control": ("believes they have a grip they do not have",
                "feels more out of control than they truly are"),
    "virtue": ("believes their conscience cleaner than it is",
               "carries more guilt than their record warrants"),
}
_SEES_CLEARLY = 0.08


def _fog_band(fog: float) -> str:
    for ceiling, label in _FOG_BANDS:
        if fog < ceiling:
            return label
    return _FOG_BANDS[-1][1]


def _axis_reading(axis: str, divergence: float) -> str:
    if abs(divergence) < _SEES_CLEARLY:
        return "sees this part of themselves clearly"
    over, under = _AXIS_PHRASE[axis]
    return over if divergence > 0 else under


@mcp.tool()
def self_knowledge(life_id: str) -> dict[str, Any]:
    """Hold up the mirror: how well does the protagonist actually KNOW
    themselves? Fog of Self is the gap between who they are (the truth
    ledgers — deeds, stress, conscience) and who they believe they are. This
    returns the fog scalar, each self-image axis (what they BELIEVE vs the
    TRUTH vs the signed gap), a plain reading of where they're most deluded,
    and the band from clear-eyed to a stranger to themselves. The same fog
    bends what they hear from their own council (inner_voices) and which
    memories surface when they reach back (recall_memory) — so this is the
    key the LLM-player decodes the perceived narrative against."""
    from aetherweave.agents.fog_of_self import (
        SELF_AXES,
        axis_divergences,
        compute_self_fog,
        compute_truth,
    )

    world = _load_or_raise(life_id)
    prot = world.protagonist()
    fog = compute_self_fog(prot)
    truth = compute_truth(prot)
    divs = axis_divergences(prot)
    most = max(SELF_AXES, key=lambda a: abs(divs[a])) if prot.self_image else None
    return {
        "life_id": life_id,
        "self_fog": round(fog, 3),
        "band": _fog_band(fog),
        "axes": {
            a: {
                "believes": round(prot.self_image.get(a, truth[a]), 3),
                "truth": round(truth[a], 3),
                "divergence": round(divs[a], 3),
                "reading": _axis_reading(a, divs[a]),
            }
            for a in SELF_AXES
        },
        "most_deluded_about": most,
        "most_deluded_reading": _axis_reading(most, divs[most]) if most else None,
    }


_MISREAD_BANDS = (
    (0.08, "seen as they are"),
    (0.18, "mostly understood"),
    (0.30, "widely misjudged"),
    (1.01, "a mystery to everyone"),
)

# Axis-specific reading of a SIGNED gap (consensus - truth). Positive = the
# room believes BETTER/MORE than the truth on that axis.
_READ_AXIS_PHRASE = {
    "warmth": ("the world thinks them kinder than they are",
               "the world thinks them colder than they are"),
    "reliability": ("more trusted than their record warrants",
                    "underestimated — seen as less dependable than they are"),
    "standing": ("more admired than their deeds merit",
                 "underrated — their standing goes unseen"),
    "danger": ("feared more than they actually merit",
               "their danger goes unseen — they read as safer than they are"),
}


def _misread_band(div: float) -> str:
    for ceiling, label in _MISREAD_BANDS:
        if div < ceiling:
            return label
    return _MISREAD_BANDS[-1][1]


def _read_axis_reading(axis: str, gap: float) -> str:
    if abs(gap) < 0.08:
        return "the room sees this part of them clearly"
    over, under = _READ_AXIS_PHRASE[axis]
    return over if gap > 0 else under


@mcp.tool()
def how_they_see_me(life_id: str) -> dict[str, Any]:
    """Hold up the OUTWARD mirror: how does the world actually read the
    protagonist? Each salient NPC carries their own model of you (their
    "read"), formed from what they've witnessed and heard, biased by their
    own nature — and it can be wrong. This returns the room's consensus read
    vs the truth (per axis + the signed gap), a plain reading of where you're
    most misjudged, the band from 'seen as they are' to 'a mystery to
    everyone', and the individual reads of the people closest to you (who
    sees you how). The outward twin of self_knowledge: that tool is your
    model of yourself; this is everyone else's model of you."""
    from aetherweave.agents.npc_cognition import (
        READ_AXES,
        consensus_read,
        living_read_edges,
        objective_character,
        read_divergence,
    )

    world = _load_or_raise(life_id)
    prot = world.protagonist()
    pid = prot.id
    truth = objective_character(prot)
    consensus = consensus_read(world)
    div = read_divergence(world)

    axes_view: dict[str, Any] = {}
    most_misjudged = None
    if consensus is not None:
        gaps = {ax: consensus[ax] - truth[ax] for ax in READ_AXES}
        most_misjudged = max(READ_AXES, key=lambda a: abs(gaps[a]))
        for ax in READ_AXES:
            axes_view[ax] = {
                "the_room_believes": round(consensus[ax], 3),
                "truth": round(truth[ax], 3),
                "gap": round(gaps[ax], 3),
                "reading": _read_axis_reading(ax, gaps[ax]),
            }

    # Individual reads — the LIVING people who know you, sorted by how close.
    individuals = []
    edge_list = living_read_edges(world)
    edge_list.sort(key=lambda pair: (-pair[1].salience, pair[0]))
    for npc_id, rel in edge_list[:6]:
        char = world.characters.get(npc_id)
        individuals.append({
            "who": char.name if char is not None else npc_id,
            "confidence": round(rel.read_confidence, 3),
            "reads": {ax: round(rel.read.get(ax, 0.5), 3) for ax in READ_AXES},
        })

    return {
        "life_id": life_id,
        "read_divergence": round(div, 3),
        "band": _misread_band(div),
        "consensus": {ax: round(consensus[ax], 3) for ax in READ_AXES} if consensus else None,
        "axes": axes_view,
        "most_misjudged_about": most_misjudged,
        "most_misjudged_reading": (
            _read_axis_reading(most_misjudged, consensus[most_misjudged] - truth[most_misjudged])
            if (most_misjudged and consensus) else None
        ),
        "individual_reads": individuals,
        "people_holding_a_read": len(edge_list),
    }


@mcp.tool()
def get_tombstone(life_id: str) -> dict[str, Any]:
    """Mint the signed tombstone + life dossier for a DECEASED protagonist:
    a deterministic, tamper-evident bundle of the finished life — identity,
    final stats, ribbons earned, best and hardest years, key moments, the
    ancestral line, and an epitaph — with a SHA-256 content fingerprint and
    an HMAC signature. The same life always mints the same tombstone, so a
    shared blob can be checked with verify_tombstone to prove it's a genuine,
    unaltered AetherWeave life rather than a screenshot anyone could fake.
    Returns an error if the protagonist is still alive."""
    from aetherweave.exporters.tombstone import TombstoneError, build_tombstone

    world = _load_or_raise(life_id)
    try:
        return build_tombstone(world, life_id=life_id)
    except TombstoneError as exc:
        return {"life_id": life_id, "error": str(exc)}


@mcp.tool()
def verify_tombstone(blob: dict[str, Any]) -> dict[str, Any]:
    """Verify a tombstone blob (as returned by get_tombstone). Recomputes
    the content fingerprint from the blob's own payload and the signature
    from that fingerprint, returning {valid, reasons, name, lifespan_years}.
    A blob is valid only if the payload hashes to the stated fingerprint AND
    the fingerprint signs to the stated signature — i.e. it is genuine
    (minted by AetherWeave) and unaltered. Editing any field of a real
    tombstone makes it fail."""
    from aetherweave.exporters.tombstone import verify_tombstone as _verify

    return _verify(blob)


@mcp.tool()
def get_world_history(life_id: str) -> dict[str, Any]:
    """Read the pre-simulated world history the protagonist was born into:
    the named historical figures (rulers, artists, outlaws, builders, ...)
    of the decades before birth, the civilizational events (wars, booms,
    plagues, ...) whose aftermath shaped the era, and the protagonist's
    three-generation ancestry — including whether they descend from a
    notable figure ('old blood'). Generated deterministically at world
    genesis; the grandparents' traits are blended into the protagonist."""
    world = _load_or_raise(life_id)
    h = world.world_history
    if h is None:
        return {"life_id": life_id, "world_history": None}
    return {
        "life_id": life_id,
        "founding_year": h.founding_year,
        "depth_years": h.depth_years,
        "lineage_notability": round(h.lineage_notability, 3),
        "figures": [
            {
                "name": f.name,
                "era_year": f.era_year,
                "archetype": f.archetype,
                "deed": f.deed,
                "notability": round(f.notability, 3),
            }
            for f in h.figures
        ],
        "events": [
            {"year": e.year, "kind": e.kind, "title": e.title, "description": e.description}
            for e in h.events
        ],
        "ancestry": [
            {
                "name": a.name,
                "generation": a.generation,
                "occupation": a.occupation,
                "notable": a.notable,
                "descends_from": a.linked_figure_id,
            }
            for a in h.ancestry
        ],
    }


@mcp.tool()
def aspirations_status(life_id: str) -> dict[str, Any]:
    """Read the protagonist's long-arc goals (Sims-style aspiration
    milestone trees): each assigned aspiration with its progress, achieved
    flag, the ordered milestones reached so far, and the next milestone
    still to come. Aspirations are picked at age 16 by trait match; each
    decomposes into ordered sub-goals that gate completion and a terminal
    reward trait."""
    from aetherweave.agents.aspirations_agent import load_aspirations_catalog

    world = _load_or_raise(life_id)
    prot = world.protagonist()
    templates = {t.id: t for t in load_aspirations_catalog()}
    out = []
    for asp in prot.aspirations:
        tpl = templates.get(asp.id)
        ms = list(tpl.milestones) if (tpl and tpl.milestones) else []
        done = set(asp.milestones_completed)
        next_ms = next((m.title for m in ms if m.id not in done), None)
        out.append({
            "id": asp.id,
            "title": asp.title,
            "progress": round(asp.progress, 3),
            "achieved": asp.achieved,
            "milestones_total": len(ms),
            "milestones_completed": list(asp.milestones_completed),
            "next_milestone": next_ms,
            "reward_trait": dict(tpl.reward_trait) if (tpl and tpl.reward_trait) else None,
        })
    return {
        "life_id": life_id,
        "achieved_count": sum(1 for a in prot.aspirations if a.achieved),
        "milestones_completed_total": sum(len(a.milestones_completed) for a in prot.aspirations),
        "aspirations": out,
    }


@mcp.tool()
def secrets_status(life_id: str) -> dict[str, Any]:
    """Read the protagonist's leverage surface (CK3-style kompromat):
    buried vs exposed secrets, the live hooks held over them, and a
    compact list of each secret's kind / severity / exposure. Mirrors
    the structured state the SecretsAgent maintains — uncaught crimes
    become buried secrets that salient NPCs can discover and use to
    blackmail or expose the protagonist."""
    world = _load_or_raise(life_id)
    prot = world.protagonist()
    pid = prot.id
    own = [s for s in world.secrets if s.subject_id == pid]
    hooks_against = [h for h in world.hooks if h.target_id == pid]
    return {
        "life_id": life_id,
        "buried_count": sum(1 for s in own if not s.exposed),
        "exposed_count": sum(1 for s in own if s.exposed),
        "hooks_against_count": len(hooks_against),
        "secrets": [
            {
                "kind": s.kind,
                "source": s.source_event_kind,
                "severity": round(s.severity, 3),
                "origin_year": s.origin_year,
                "exposed": s.exposed,
                "exposed_year": s.exposed_year,
            }
            for s in own
        ],
        "hooks": [
            {
                "holder_id": h.holder_id,
                "strength": h.strength,
                "acquired_year": h.acquired_year,
                "expires_year": h.expires_year,
                "used": h.used,
            }
            for h in hooks_against
        ],
    }


@mcp.tool()
def recall_memory(
    life_id: str,
    query: str = "",
    tags: list[str] | None = None,
    max_items: int = 8,
) -> dict[str, Any]:
    """Total Recall — deliberately reach back into the protagonist's whole
    life and pull the memories most relevant to ``query`` (and/or ``tags``),
    ranked by the Stanford generative-agent score (recency × importance ×
    relevance). This is the move that an LLM-played sim can make and the
    others can't: every other LLM narrative game forgets and hallucinates
    its own past; here the memories are real, structured, and consistent, so
    you can call back to an event from forty in-game years ago to inform the
    decision in front of you — "the same bar where, decades back, you…".
    Returns the ranked memories with their year, text, salience, and tags."""
    from aetherweave.agents.fog_of_self import compute_self_fog
    from aetherweave.agents.memory import MemoryAgent

    world = _load_or_raise(life_id)
    # Deterministic: no LLM, no embedding client → jaccard relevance.
    # Perception channel: recall runs through the protagonist's own fog, so a
    # self-deluded mind surfaces the rosy subset (negative memories sink but
    # are never erased — a clear-eyed query still returns them).
    agent = MemoryAgent()
    ranked = agent.recall_ranked(
        world,
        query_tags=tags or None,
        query_text=query or None,
        max_items=max(1, min(40, max_items)),
        distortion=compute_self_fog(world.protagonist()),
    )
    return {
        "life_id": life_id,
        "query": query,
        "tags": tags or [],
        "memories": [
            {
                "year": m.year,
                "age": m.year - world.protagonist().birth_year,
                "text": m.text,
                "salience": round(m.salience, 3),
                "valence": round(m.valence, 3),
                "tags": list(m.tags),
            }
            for m in ranked
        ],
        "total_memories": len(world.protagonist().memories),
    }


@mcp.tool()
def list_clocks(life_id: str) -> dict[str, Any]:
    """Read the protagonist's visible countdown clocks (Citizen Sleeper /
    Blades-in-the-Dark): the ticking deadlines they can FEEL approaching —
    "Borrowed Time" after a grave diagnosis, etc. Each shows years remaining
    out of its full span and whether the alarm is critical. A clock never
    forces an outcome (biology still owns mortality); it makes the dread
    legible so you can act against it while there's still time."""
    world = _load_or_raise(life_id)
    return {
        "life_id": life_id,
        "clocks": [
            {
                "name": c.name,
                "description": c.description,
                "remaining": c.current,
                "span": c.max,
                "critical": c.is_critical(),
                "source": c.source,
                "started_year": c.started_year,
            }
            for c in world.active_clocks
        ],
    }


@mcp.tool()
def list_qualities(life_id: str) -> dict[str, Any]:
    """Read the protagonist's Quality-Based-Narrative qualities (Fallen
    London-style): the named narrative tokens they've accumulated through
    storylet arcs — "street_cred", "made", "connected", etc. — each with a
    level. Qualities GATE which storylet branches the world can offer next,
    so this is how you see which multi-year arcs you've unlocked and how
    far down each you've travelled."""
    world = _load_or_raise(life_id)
    prot = world.protagonist()
    return {
        "life_id": life_id,
        "qualities": dict(prot.qualities),
        "distinct_held": sum(1 for v in prot.qualities.values() if v >= 1),
    }


@mcp.tool()
def habituation_status(life_id: str) -> dict[str, Any]:
    """Read the protagonist's deeds ledger (Long-Live-the-Queen 'AFFECTED BY
    CRUELTY'): lifetime counts on the behavioral axes the protagonist
    actually ACTED on — cruelty, kindness, violence, deceit, courage,
    diligence, indulgence — independent of stated intent, and never
    decaying (distinct from karma). Returns the full ledger plus the
    dominant axis (what they were, by deed)."""
    from aetherweave.agents.habituation_agent import dominant_habituation

    world = _load_or_raise(life_id)
    prot = world.protagonist()
    axis, count = dominant_habituation(prot.habituation)
    return {
        "life_id": life_id,
        "habituation": dict(prot.habituation),
        "dominant_axis": axis if count else None,
        "dominant_count": count,
    }


@mcp.tool()
def identity_status(life_id: str) -> dict[str, Any]:
    """Read the protagonist's identity / body surface: gender identity,
    body mods, mental illnesses, military service branch (if any), and
    declared lifestyle path."""
    world = _load_or_raise(life_id)
    prot = world.protagonist()
    return {
        "life_id": life_id,
        "gender_identity": prot.gender_identity,
        "body_mods": list(prot.body_mods),
        "mental_illnesses": list(prot.mental_illnesses),
        "military_service": prot.military_service,
        "lifestyle_path": prot.lifestyle_path,
    }


@mcp.tool()
def available_actions(life_id: str) -> dict[str, Any]:
    """The menu the TUI's Decision modal would offer at the current age.
    Useful for chat clients to surface "buttons" to the user. The free-
    text submit_action path is always available too. Applies any pending
    background catch-up before deriving options so the menu reflects the
    correct age.
    """
    from aetherweave.simulation.actions import CUSTOM_SENTINEL, derive_options

    world = _load_or_raise(life_id)
    catchup_years, catchup_events, catchup_skipped = _catchup_with_lock(world, life_id)
    prot = world.protagonist()
    age = world.current_year - prot.birth_year
    options = derive_options(world, age)
    rendered = []
    for opt in options:
        if opt.description == CUSTOM_SENTINEL:
            rendered.append({"category": "custom", "label": "Custom…", "kind": "freeform"})
        else:
            rendered.append({
                "category": opt.category,
                "label": opt.description,
                "intensity": round(opt.intensity, 2),
                "kind": "menu",
            })
    return {
        "life_id": life_id,
        "age": age,
        "options": rendered,
        "catchup_years": catchup_years,
        "catchup_event_count": len(catchup_events),
        "catchup_skipped": catchup_skipped,
    }


@mcp.tool()
def get_postmortem(life_id: str) -> dict[str, Any]:
    """Return the death-screen content for a deceased protagonist:
    lifespan, cause, the five chapter narrations, closest ties by
    salience, and the ribbons earned. Returns an error if alive.

    Built from headless-core primitives only — the MCP server is
    transport-frontend code but the data path stays UI-free, so the
    same tool works equally well from Claude Desktop, Grok mobile, or
    a custom client.
    """
    from aetherweave.agents.legacy import LegacyAgent
    from aetherweave.agents.narrative_weaver import (
        ERA_BOUNDS,
        ERA_LABELS,
        NarrativeWeaver,
        era_year_range,
    )

    world = _load_or_raise(life_id)
    prot = world.protagonist()
    if prot.death_year is None:
        return {"life_id": life_id, "error": "protagonist is still alive"}

    legacy = LegacyAgent()
    ribbons = legacy.evaluate(world, peak_vitality=prot.health.vitality)

    # Chapter narrations — same NarrativeWeaver.chapter_summary the TUI
    # postmortem screen renders, walked over the 5 eras.
    weaver = NarrativeWeaver()
    chapters: list[dict[str, str]] = []
    for era_key, _lo, _hi in ERA_BOUNDS:
        start, end = era_year_range(prot.birth_year, prot.death_year, era_key)
        label = ERA_LABELS[era_key]
        if start == end:
            chapters.append({"era": label, "summary": "did not live to see it."})
            continue
        summary = weaver.chapter_summary(world, (era_key, start, end))
        chapters.append({"era": label, "summary": summary})

    # Closest ties by salience
    edges = []
    for (a, b), rel in world.graph.edges.items():
        if a == prot.id and rel.salience > 1.5:
            edges.append({
                "other": world.characters[b].name if b in world.characters else b,
                "salience": round(rel.salience, 2),
                "affection": round(rel.affection, 1),
                "trust": round(rel.trust, 1),
            })
    edges.sort(key=lambda x: x["salience"], reverse=True)

    return {
        "life_id": life_id,
        "name": prot.name,
        "birth_year": prot.birth_year,
        "death_year": prot.death_year,
        "lifespan_years": prot.death_year - prot.birth_year,
        "cause": next(
            (e.title.replace("Death by ", "") for e in reversed(world.event_log)
             if e.category == "health" and "Death" in e.title),
            "unknown",
        ),
        "chapters": chapters,
        "closest_ties": edges[:5],
        "ribbons_earned": [
            {"id": r.id, "title": r.title, "description": r.description}
            for r in ribbons
        ],
        # The death screen is the union of every built subsystem's final
        # state — reusing each subsystem's own reader logic so there's one
        # source of truth. test_postmortem_completeness pins that all keys
        # are present for any dead protagonist.
        "subsystems": _postmortem_subsystems(world, life_id),
    }


def _postmortem_subsystems(world, life_id: str) -> dict[str, Any]:
    """Project every built subsystem's final state for the death screen.
    Reuses the same readers the live status tools use — no new computation."""
    from aetherweave.agents.fog_of_self import (
        SELF_AXES,
        axis_divergences,
        compute_self_fog,
        compute_truth,
    )
    from aetherweave.agents.habituation_agent import dominant_habituation
    from aetherweave.agents.npc_cognition import (
        READ_AXES,
        consensus_read,
        living_read_edges,
        objective_character,
        read_divergence,
    )
    from aetherweave.agents.inner_voice import (
        dominant_psyche_register,
        dominant_psyche_voice,
    )
    from aetherweave.exporters.tombstone import build_tombstone

    prot = world.protagonist()
    pid = prot.id

    # Secrets (mirrors secrets_status).
    own_secrets = [s for s in world.secrets if s.subject_id == pid]
    # Aspirations (mirrors aspirations_status).
    achieved = [a.id for a in prot.aspirations if a.achieved]
    unfulfilled = [a.title for a in prot.aspirations if not a.achieved]
    # Habituation + psyche dominant axes.
    hab_axis, hab_count = dominant_habituation(prot.habituation)
    psy_voice, psy_count = dominant_psyche_voice(prot.psyche)
    # Fog of Self — how well they knew themselves at the end.
    fog = compute_self_fog(prot)
    fog_truth = compute_truth(prot)
    fog_divs = axis_divergences(prot)
    most_deluded = (
        max(SELF_AXES, key=lambda a: abs(fog_divs[a])) if prot.self_image else None
    )
    # Generative-NPC cognition — how the world read them, at the end.
    npc_truth = objective_character(prot)
    npc_consensus = consensus_read(world)
    npc_reads_held = len(living_read_edges(world))
    most_misjudged = None
    if npc_consensus is not None:
        most_misjudged = max(
            READ_AXES, key=lambda ax: abs(npc_consensus[ax] - npc_truth[ax])
        )
    # Lineage (from pre-simulated world history).
    lineage = None
    h = world.world_history
    if h is not None and h.lineage_notability > 0.0:
        notable = next((a for a in h.ancestry if a.notable), None)
        fig = None
        if notable is not None and notable.linked_figure_id is not None:
            fig = next((f for f in h.figures if f.id == notable.linked_figure_id), None)
        lineage = {
            "notability": round(h.lineage_notability, 3),
            "archetype": fig.archetype if fig is not None else None,
        }

    return {
        "tombstone": build_tombstone(world, life_id=life_id),
        "secrets": {
            "buried": sum(1 for s in own_secrets if not s.exposed),
            "exposed": sum(1 for s in own_secrets if s.exposed),
            "hooks_against": sum(1 for hk in world.hooks if hk.target_id == pid),
        },
        "aspirations": {
            "achieved": achieved,
            "milestones_completed": sum(len(a.milestones_completed) for a in prot.aspirations),
            "unfulfilled": unfulfilled,
        },
        "habituation": dict(prot.habituation),
        "dominant_habituation_axis": hab_axis if hab_count else None,
        "psyche": dict(prot.psyche),
        "dominant_psyche_voice": psy_voice if psy_count else None,
        "dominant_psyche_register": dominant_psyche_register(prot.psyche),
        "self_knowledge": {
            "self_fog": round(fog, 3),
            "self_image": {
                a: round(prot.self_image.get(a, fog_truth[a]), 3) for a in SELF_AXES
            },
            "truth": {a: round(fog_truth[a], 3) for a in SELF_AXES},
            "divergence": {a: round(fog_divs[a], 3) for a in SELF_AXES},
            "most_deluded_about": most_deluded,
        },
        "npc_cognition": {
            "read_divergence": round(read_divergence(world), 3),
            "the_room_believed": (
                {ax: round(npc_consensus[ax], 3) for ax in READ_AXES}
                if npc_consensus else None
            ),
            "truth": {ax: round(npc_truth[ax], 3) for ax in READ_AXES},
            "most_misjudged_about": most_misjudged,
            "people_who_held_a_read": npc_reads_held,
        },
        "lineage": lineage,
        "coping_traits": list(prot.coping_traits),
        "shed_coping_traits": list(prot.shed_coping_traits),
        "qualities": dict(prot.qualities),
        "clocks_active": [
            {"name": c.name, "remaining": c.current, "source": c.source}
            for c in world.active_clocks
        ],
        "clocks_faced": sum(1 for e in world.event_log if "clock_critical" in e.tags),
    }


@mcp.tool()
def get_memoir(life_id: str) -> str:
    """Return the full Markdown memoir for a life (alive or dead). Same
    output as ``aetherweave export --memoir``."""
    import tempfile
    from pathlib import Path

    from aetherweave.exporters import export_memoir

    world = _load_or_raise(life_id)
    with tempfile.NamedTemporaryFile(mode="w", suffix=".md", delete=False) as tf:
        tmp_path = Path(tf.name)
    try:
        written = export_memoir(world, tmp_path)
        return written.read_text()
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


@mcp.tool()
def eligible_children(life_id: str) -> dict[str, Any]:
    """List living direct children who can be used with continue_as_child.
    The protagonist must be deceased before continuation is allowed.
    """
    world = _load_or_raise(life_id)
    prot = world.protagonist()
    eligible = [_character_payload(world, child.id) for child in living_children_of_protagonist(world)]
    return {
        "life_id": life_id,
        "protagonist": _serialize_protagonist(world),
        "eligible_children": eligible,
        "can_continue": prot.death_year is not None and bool(eligible),
        "note": (
            "Choose one eligible child id and call continue_as_child."
            if prot.death_year is not None and eligible
            else "Continuation requires a deceased protagonist with a living direct child."
        ),
    }


@mcp.tool()
def continue_as_child(
    life_id: str,
    child_id: str,
    inheritance_rate: float | None = None,
) -> dict[str, Any]:
    """Continue a deceased protagonist's lineage as a living child.
    Saves the reseated world under a NEW life_id so the source life's
    postmortem snapshot remains intact, matching the CLI contract.
    """
    world = _load_or_raise(life_id)
    rate = None if inheritance_rate is None else max(0.0, min(1.0, float(inheritance_rate)))
    try:
        _continue_as_child(world, child_id, inheritance_rate=rate)
    except ValueError as e:
        raise ValueError(str(e)) from e
    new_life_id = _save_new_or_raise(world)
    return {
        "source_life_id": life_id,
        "life_id": new_life_id,
        "year": world.current_year,
        "protagonist": _serialize_protagonist(world),
        "inherited_from_child_id": child_id,
        "inheritance_rate": rate,
    }


@mcp.tool()
def get_diary(life_id: str) -> dict[str, Any]:
    """Return the structured JSON diary payload for a life. Same data as
    ``aetherweave export --diary`` but returned directly to the MCP
    client instead of requiring the client to read a local file.
    """
    import tempfile

    from aetherweave.exporters import export_diary

    world = _load_or_raise(life_id)
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as tf:
        tmp_path = Path(tf.name)
    try:
        written = export_diary(world, tmp_path)
        return json.loads(written.read_text())
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


@mcp.tool()
def export_visuals(life_id: str) -> dict[str, Any]:
    """Render the visual artifact set for a life to the local exports
    directory and return paths. If matplotlib is missing, returns the
    install hint instead of failing the whole tool call.
    """
    from aetherweave.exporters import VIZ_INSTALL_HINT, export_viz_all
    from aetherweave.persistence.store import get_data_dir

    world = _load_or_raise(life_id)
    out_dir = get_data_dir() / "exports" / f"{life_id}_viz"
    try:
        written = export_viz_all(world, out_dir)
    except ImportError:
        return {
            "life_id": life_id,
            "status": "missing_dependency",
            "hint": VIZ_INSTALL_HINT,
            "artifacts": {},
        }
    return {
        "life_id": life_id,
        "status": "ok",
        "artifacts": {name: str(path) for name, path in written.items()},
    }


@mcp.tool()
def god_view(limit: int = 50) -> dict[str, Any]:
    """Browse saved lives in a chat-friendly version of the TUI god-view.
    Returns compact per-life status so a remote client can pick what to
    resume, inspect, export, or continue.
    """
    limit = _bounded_int(limit, lo=1, hi=100)
    saved = _list_saved()
    lives: list[dict[str, Any]] = []
    for entry in saved[-limit:]:
        life_id = entry["id"]
        try:
            world = load_world(life_id)
        except Exception as e:
            lives.append({
                "life_id": life_id,
                "error": str(e),
                "seed": entry.get("seed"),
                "current_year": entry.get("current_year"),
                "protagonist": entry.get("protagonist", ""),
            })
            continue
        prot = world.protagonist()
        lives.append({
            "life_id": life_id,
            "seed": world.seed,
            "current_year": world.current_year,
            "protagonist": prot.name,
            "age": world.current_year - prot.birth_year,
            "alive": prot.death_year is None,
            "death_year": prot.death_year,
            "challenge": _world_challenge(world),
            "event_count": len(world.event_log),
            "memory_count": len(prot.memories),
            "eligible_children": len(living_children_of_protagonist(world)) if prot.death_year is not None else 0,
            "updated": entry.get("updated"),
        })
    return {"total_lives": len(saved), "returned": len(lives), "lives": lives}


@mcp.tool()
def run_headless_sim(seed: int = 42, lives: int = 3, years: int = 80) -> dict[str, Any]:
    """Run bounded headless lives for smoke testing and balance checks.
    This mirrors ``aetherweave sim`` but returns machine-readable rows.
    ``lives`` is capped at 10 and ``years`` at 120 to avoid runaway CPU.
    """
    lives = _bounded_int(lives, lo=1, hi=10)
    years = _bounded_int(years, lo=1, hi=120)
    rows: list[dict[str, Any]] = []
    for idx in range(lives):
        life_seed = int(seed) + idx
        results = run_years(years, seed=life_seed)
        final = results[-1]
        rows.append({
            "index": idx,
            "seed": life_seed,
            "years_advanced": len(results),
            "final_year": final.year,
            "death_occurred": final.death_occurred,
            "event_count": sum(len(r.events) for r in results),
            "sample_narrative": results[min(2, len(results) - 1)].narrative[:240] if results else "",
        })
    return {
        "seed": seed,
        "lives_requested": lives,
        "years_per_life": years,
        "lives": rows,
    }


@mcp.tool()
def run_strategy_harness(
    strategies: list[str] | None = None,
    lives_per: int = 1,
    years: int = 30,
    seed: int = 1729,
) -> dict[str, Any]:
    """Run the strategy harness behind ``aetherweave sim --strategies``.
    Returns per-strategy aggregates and writes any harness CSV under the
    user's AetherWeave data directory, not the git repo.
    """
    from aetherweave.persistence.store import get_data_dir

    _ensure_repo_scripts_importable()
    from scripts.sim_harness import available_strategies, run_harness

    selected = strategies or sorted(available_strategies())
    lives_per = _bounded_int(lives_per, lo=1, hi=5)
    years = _bounded_int(years, lo=1, hi=120)
    csv_path = get_data_dir() / "exports" / f"strategy_harness_{int(seed)}.csv"
    summary = run_harness(
        strategies=list(selected),
        lives_per=lives_per,
        years=years,
        base_seed=int(seed),
        csv_path=csv_path,
    )
    out = {
        "_meta": summary.get("_meta", {}),
        "strategies": {
            name: {
                "aggregate": payload.get("aggregate", {}),
                "lives": payload.get("lives", []),
            }
            for name, payload in summary.items()
            if name != "_meta"
        },
    }
    return out


@mcp.tool()
def run_balance_audit(
    seed_base: int = 500,
    lives_per: int = 1,
    years: int = 60,
    strategies: list[str] | None = None,
    max_report_chars: int = 12000,
) -> dict[str, Any]:
    """Run the balance auditor behind ``aetherweave audit`` with bounded
    cohort size. The markdown report is returned directly and written
    under the user's AetherWeave data directory so MCP calls do not dirty
    the repository.
    """
    from aetherweave.persistence.store import get_data_dir

    _ensure_repo_scripts_importable()
    from scripts.auditor import run_audit

    lives_per = _bounded_int(lives_per, lo=1, hi=4)
    years = _bounded_int(years, lo=1, hi=120)
    max_report_chars = _bounded_int(max_report_chars, lo=1000, hi=30000)
    report_dir = get_data_dir() / "exports" / "audit_reports"
    result = run_audit(
        seed_base=int(seed_base),
        lives_per=lives_per,
        years=years,
        report_dir=report_dir,
        strategy_names=list(strategies) if strategies else None,
    )
    report_path = Path(result["report_path"])
    report = report_path.read_text() if report_path.exists() else ""
    return {
        "report_path": str(report_path),
        "rows": len(result.get("rows", [])),
        "determinism_passed": result.get("determinism_passed"),
        "degenerate_findings": result.get("degenerate_findings", []),
        "solved_findings": result.get("solved_findings", []),
        "unobtainable_ribbons": result.get("unobtainable_ribbons", []),
        "report_markdown": report[:max_report_chars],
        "report_truncated": len(report) > max_report_chars,
    }


@mcp.tool()
def server_info() -> dict[str, Any]:
    """Identify the server: AetherWeave version + how many lives are saved."""
    return {
        "server": "aetherweave-mcp",
        "version": __version__,
        "lives_on_disk": len(_list_saved()),
        "tools": _tool_names(),
        "tool_count": len(_tool_names()),
        "read_only_tools": sorted(_READ_ONLY_TOOLS),
    }


# -----------------------------------------------------------------------
# prompts — MCP-native persona bootstrap
# -----------------------------------------------------------------------


@mcp.prompt()
def inhabit_life(life_id: str = "") -> str:
    """Boot the client into playing one life in character — first person,
    desires before optimization, memory before improvisation."""
    opener = (
        f"Resume the saved life '{life_id}' (call get_canonical first to see "
        "who you are and what is true right now)."
        if life_id
        else "Start a fresh life with start_new_life (pick a name; optionally "
        "a challenge from list_challenges)."
    )
    return (
        "You are about to LIVE a life in AetherWeave, not operate a simulator.\n\n"
        f"{opener}\n\n"
        "How to play:\n"
        "* Speak in first person. You are the protagonist, not an assistant.\n"
        "* Use play_turn as your loop: pass what you do as `choice` in plain "
        "prose, read the stakes and choices it returns, then decide again. "
        "Let quiet years drift; stop and feel the loud ones.\n"
        "* Want something. Check your aspirations in the stakes block and "
        "pursue them — or rebel against them and say why.\n"
        "* Before big decisions, call recall_memory to reach back across "
        "decades of YOUR real, structured past. Never invent memories: "
        "yours are on record.\n"
        "* Your self-image can be wrong (self_knowledge) and the room may "
        "misread you (how_they_see_me). Play the gap.\n"
        "* For irreversible swings — crimes, windfalls, vanishings — narrate "
        "them through author_event and live with the ripples.\n"
        "* When you die, read get_postmortem and reflect in character before "
        "deciding whether to continue_as_child.\n\n"
        "The structured state is the truth. The story is yours."
    )


# -----------------------------------------------------------------------
# Tool annotations — tell approval-aware MCP clients which tools are PURE
# READS (no state mutation, no file writes, no time advance) so they can
# auto-allow them and only prompt for the mutating verbs (start_new_life,
# step_year, fast_forward, submit_action, author_event, continue_as_child,
# pause/resume, set_autoplay). Without this hint a client that gates "every
# tool call" can't tell available_actions (a read) from submit_action (a
# write), so it ends up prompting for everything — including the read-only
# decision menu. MCP spec: ToolAnnotations.readOnlyHint.
# -----------------------------------------------------------------------
_READ_ONLY_TOOLS: frozenset[str] = frozenset({
    "list_challenges", "list_lives", "get_state", "get_canonical",
    "political_status", "mafia_status", "cult_status", "inner_voices",
    "self_knowledge", "how_they_see_me", "get_tombstone", "verify_tombstone",
    "get_world_history", "aspirations_status", "secrets_status", "recall_memory",
    "list_clocks", "list_qualities", "habituation_status", "identity_status",
    "available_actions", "get_postmortem", "get_memoir", "eligible_children",
    "get_diary", "god_view", "server_info",
})


def _annotate_read_only_tools() -> None:
    """Stamp readOnlyHint on the pure-read tools (runs once at import, after
    every @mcp.tool() has registered)."""
    from mcp.types import ToolAnnotations

    read_only = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
    for tool in mcp._tool_manager.list_tools():
        if tool.name in _READ_ONLY_TOOLS:
            tool.annotations = read_only


_annotate_read_only_tools()


# -----------------------------------------------------------------------
# entry points
# -----------------------------------------------------------------------


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="aetherweave-mcp",
        description="Serve AetherWeave gameplay over MCP.",
    )
    p.add_argument(
        "--transport",
        choices=["stdio", "sse", "streamable-http"],
        default=os.environ.get("AETHERWEAVE_MCP_TRANSPORT", "stdio"),
        help="MCP transport. stdio for local clients; sse / streamable-http for remote.",
    )
    p.add_argument(
        "--host",
        default=os.environ.get("AETHERWEAVE_MCP_HOST", mcp.settings.host),
        help="Host interface for HTTP transports. Defaults to 127.0.0.1.",
    )
    p.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("AETHERWEAVE_MCP_PORT", mcp.settings.port)),
        help="Port for HTTP transports. Defaults to 8000.",
    )
    p.add_argument(
        "--token-file",
        default=os.environ.get("AETHERWEAVE_MCP_TOKEN_FILE"),
        help="Path to a file containing the bearer token for remote transports.",
    )
    p.add_argument(
        "--public-url",
        default=os.environ.get("AETHERWEAVE_MCP_PUBLIC_URL"),
        help="Public HTTPS base URL for OAuth metadata, such as an ngrok domain.",
    )
    p.add_argument(
        "--allowed-host",
        action="append",
        default=[],
        help="Additional trusted Host header for HTTP transports; repeat for tunnels.",
    )
    p.add_argument(
        "--allowed-origin",
        action="append",
        default=[],
        help="Additional trusted Origin header for HTTP transports; repeat for browser clients.",
    )
    return p


def _read_token_file(path: str | None) -> str:
    if not path:
        return ""
    try:
        return Path(path).read_text().strip()
    except FileNotFoundError:
        return ""


def _remote_token(args: argparse.Namespace) -> str:
    return os.environ.get("AETHERWEAVE_MCP_TOKEN", "").strip() or _read_token_file(args.token_file)


def _configure_http_runtime(args: argparse.Namespace, token: str | None = None) -> None:
    global _active_public_url, _active_remote_token
    mcp.settings.host = args.host
    mcp.settings.port = int(args.port)
    public_url = (args.public_url or f"http://{args.host}:{args.port}").rstrip("/")
    _active_public_url = public_url
    allowed_hosts = ["127.0.0.1:*", "localhost:*", "[::1]:*", *args.allowed_host]
    allowed_origins = [
        "http://127.0.0.1:*",
        "http://localhost:*",
        "http://[::1]:*",
        *args.allowed_origin,
    ]
    mcp.settings.transport_security = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=allowed_hosts,
        allowed_origins=allowed_origins,
    )
    if token:
        _active_remote_token = token
        mcp.settings.auth = AuthSettings(
            issuer_url=public_url,
            resource_server_url=public_url,
            required_scopes=["aetherweave:play"],
        )
        mcp._token_verifier = StaticBearerVerifier(token)  # type: ignore[attr-defined]


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.transport in {"sse", "streamable-http"}:
        # Remote tools mutate persisted lives. Require an explicit token
        # and wire it into FastMCP's bearer-token verifier before serving.
        token = _remote_token(args)
        if not token:
            print(
                "Refusing to start over a remote transport without "
                "AETHERWEAVE_MCP_TOKEN or AETHERWEAVE_MCP_TOKEN_FILE set. "
                "Choose a long random value, export it or write it to a "
                "0600 token file, then pass it from clients as an "
                "Authorization: Bearer token.",
                file=sys.stderr,
            )
            return 2
        _configure_http_runtime(args, token)
    else:
        _configure_http_runtime(args)
    mcp.run(transport=args.transport)  # type: ignore[arg-type]
    return 0


if __name__ == "__main__":
    sys.exit(main())
