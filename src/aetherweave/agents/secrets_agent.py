"""SecretsAgent — the leverage layer: kompromat, blackmail, exposure.

This turns the protagonist's hidden actions into a permanent, living
liability — CK3's most-praised mechanic, grounded in AetherWeave's
existing structured state. Every uncaught crime is a skeleton in the
closet that salient NPCs can stumble onto, and once someone knows, they
hold a hook: a lever they can pull to bleed you for silence money, or to
blow the whole thing open and send a fifteen-year-old heist crashing into
your present.

The lifecycle each tick (skipped while incarcerated / deceased)
---------------------------------------------------------------
1. DERIVE — scan the protagonist's ``criminal_history`` for uncaught
   crimes and mint a durable Secret for any not already tracked. Keyed
   deterministically by (subject, year, kind) so re-deriving is
   idempotent. Higher-severity crimes make higher-severity secrets.

2. DISCOVER — for each un-exposed protagonist secret not yet known by a
   given salient NPC, roll discovery. Probability rises with the secret's
   age (the longer it sits, the more chances to slip), the NPC's salience
   (closer people notice more), and the protagonist's notoriety (a public
   figure leaks). On a hit, mint a Hook held by that NPC over the
   protagonist; strong if the secret is severe, else weak. A low-key
   "Someone learned the truth" event surfaces the new exposure to risk.

3. USE — each live hook may be cashed in. The holder's disposition
   decides how: an NPC who likes the protagonist (positive affection)
   prefers BLACKMAIL — a recurring price for silence that drains liquid
   savings, scaled by severity. An NPC who resents them (affection < 0)
   prefers EXPOSURE — the secret goes public: the underlying uncaught
   crime flips to caught, gets a fresh sentence dated to NOW, and the
   existing LifeContext incarceration machinery takes it from there next
   tick. Exposure burns the hook and latches the Secret.

4. EXPIRE — a hook left unused past its ``expires_year`` fades (the
   holder moved on / the secret stopped mattering).

Provenance: every Hook references its Secret; every Secret references the
crime kind + year that spawned it. The blackmail/exposure events carry
``origin="agent:secrets"`` and reference the secret. The whole chain is
auditable from state.

Determinism: all rolls go through ``rng_factory("leverage")`` — a
dedicated category-isolated stream — so the kompromat history replays
identically at the same seed.

Order: runs AFTER CrimeAgent (this year's new uncaught crimes are visible
to DERIVE) and BEFORE ConsequenceAgent / EmotionAgent / CoherenceAgent so
blackmail/exposure events ripple + tint mood + project into SSOT the same
tick. Exposure sets the conviction year to the current year, so
incarceration is recognized at the TOP of next tick's derive_life_context.
"""
from __future__ import annotations

from aetherweave.agents.base import AgentBase, RngFactory
from aetherweave.models import money
from aetherweave.models import Event, Hook, Secret, WorldState
from aetherweave.utils.rng import make_rng

# A secret is "leverageable" only above this severity — a jaywalking
# ticket isn't kompromat. Uncaught crimes below this don't mint secrets.
_MIN_SECRET_SEVERITY: float = 0.25

# Discovery tuning.
_DISCOVERY_BASE: float = 0.015          # per (secret, NPC) per year
_DISCOVERY_AGE_GAIN: float = 0.004      # +per year the secret has existed
_DISCOVERY_NOTORIETY_GAIN: float = 0.5  # × (1 + notoriety) multiplier
_DISCOVERY_SALIENCE_FLOOR: float = 1.0
_MAX_KNOWERS_PER_SECRET: int = 3        # cap how many NPCs can hold a hook
_MAX_DISCOVERY_NPCS: int = 8            # only the most-salient NPCs notice

# Strong-hook threshold on secret severity.
_STRONG_HOOK_SEVERITY: float = 0.6

# Hook lifetime (years) before an unused hook fades.
_HOOK_TTL_YEARS: int = 10

# Usage tuning.
_USE_BASE_PROB: float = 0.20            # weak hook annual use probability
_USE_STRONG_BONUS: float = 0.20        # strong hooks act more readily
# Blackmail price = severity × this fraction of liquid savings, per year.
_BLACKMAIL_FRACTION: float = 0.12
# Exposure sentence (years) = round(severity × this), min 1.
_EXPOSURE_SENTENCE_SCALE: float = 12.0
# An NPC exposes (rather than blackmails) when their disposition toward the
# protagonist is below this — resentment (or fear) turns the knife.
_EXPOSE_AFFECTION_CEIL: float = 0.0
# Generative-NPC cognition: the holder's MODEL of the protagonist shifts the
# expose-vs-blackmail call. Reading you as dangerous/cold pushes toward
# EXPOSURE (cut off the threat); warm/safe pushes toward BLACKMAIL (milk
# someone you don't fear). A holder who MISREADS you as dangerous exposes
# when a truth-based actor would have blackmailed. Zero when no read exists,
# so the decision is unchanged for un-modelled NPCs.
_READ_DANGER_WEIGHT: float = 0.30
_READ_WARMTH_WEIGHT: float = 0.20


def _secret_id(subject_id: str, year: int, kind: str) -> str:
    return f"sec_{subject_id}_{year}_{kind}"


def _hook_id(holder_id: str, secret_id: str) -> str:
    return f"hook_{holder_id}_{secret_id}"


class SecretsAgent(AgentBase):
    """Owns the secret → hook → blackmail/exposure lifecycle.

    See the module docstring for the full contract + ordering.
    """

    name = "secrets"

    def tick(self, world: WorldState, year: int, rng_factory: RngFactory) -> list[Event]:
        prot = world.protagonist()

        # DERIVE always runs (cheap, idempotent) so secrets exist even
        # while the active-leverage machinery is paused.
        self._derive_secrets(world, year)

        ctx = getattr(world, "_life_context", None)
        if ctx is not None and ctx.status in {"incarcerated", "deceased"}:
            # No new discovery / blackmail / exposure while already locked
            # up or gone — but secrets persist for when freedom returns.
            return []

        rng = rng_factory("leverage")
        events: list[Event] = []
        events.extend(self._discover(world, year, rng))
        events.extend(self._use_hooks(world, year, rng))
        self._expire_hooks(world, year)
        return events

    # ------------------------------------------------------------------
    # 1. DERIVE
    # ------------------------------------------------------------------

    @staticmethod
    def _derive_secrets(world: WorldState, year: int) -> None:
        prot = world.protagonist()
        existing = {s.id for s in world.secrets}
        for cr in prot.criminal_history:
            if cr.caught:
                continue  # caught crimes aren't secret — they're on the record
            if cr.severity < _MIN_SECRET_SEVERITY:
                continue
            sid = _secret_id(prot.id, cr.year, cr.kind)
            if sid in existing:
                continue
            world.secrets.append(Secret(
                id=sid,
                kind="uncaught_crime",
                subject_id=prot.id,
                severity=cr.severity,
                origin_year=cr.year,
                source_event_kind=cr.kind,
            ))
            existing.add(sid)

    # ------------------------------------------------------------------
    # 2. DISCOVER
    # ------------------------------------------------------------------

    def _discover(self, world: WorldState, year: int, rng) -> list[Event]:
        prot = world.protagonist()
        events: list[Event] = []
        # Index hooks by secret to enforce the per-secret knower cap and
        # avoid the same NPC double-holding the same secret.
        hooks_by_secret: dict[str, set[str]] = {}
        for h in world.hooks:
            hooks_by_secret.setdefault(h.secret_id, set()).add(h.holder_id)

        npcs = _salient_npcs(world, max_n=_MAX_DISCOVERY_NPCS)
        notoriety_mult = 1.0 + _DISCOVERY_NOTORIETY_GAIN * max(0.0, prot.notoriety)

        for secret in world.secrets:
            if secret.subject_id != prot.id or secret.exposed:
                continue
            knowers = hooks_by_secret.setdefault(secret.id, set())
            if len(knowers) >= _MAX_KNOWERS_PER_SECRET:
                continue
            age = max(0, year - secret.origin_year)
            base = (_DISCOVERY_BASE + _DISCOVERY_AGE_GAIN * age) * notoriety_mult
            for npc_id, salience in npcs:
                if npc_id in knowers:
                    continue
                if len(knowers) >= _MAX_KNOWERS_PER_SECRET:
                    break
                prob = min(0.5, base * (0.5 + 0.5 * min(salience, 4.0)))
                if rng.random() >= prob:
                    continue
                strength = "strong" if secret.severity >= _STRONG_HOOK_SEVERITY else "weak"
                world.hooks.append(Hook(
                    id=_hook_id(npc_id, secret.id),
                    holder_id=npc_id,
                    target_id=prot.id,
                    secret_id=secret.id,
                    strength=strength,  # type: ignore[arg-type]
                    acquired_year=year,
                    expires_year=year + _HOOK_TTL_YEARS,
                ))
                knowers.add(npc_id)
                other = world.characters.get(npc_id)
                other_name = other.name if other is not None else "someone"
                events.append(Event(
                    year=year,
                    category="social",
                    title="Someone learned the truth",
                    description=(
                        f"{other_name.split(' ', 1)[0]} found out about "
                        f"{prot.name}'s buried {secret.source_event_kind}."
                    ),
                    involved=[npc_id],
                    tags=["secret", "discovery", "leverage", secret.source_event_kind],
                    ripple_horizon=2,
                    origin="agent:secrets",
                ))
        return events

    # ------------------------------------------------------------------
    # 3. USE
    # ------------------------------------------------------------------

    def _use_hooks(self, world: WorldState, year: int, rng) -> list[Event]:
        prot = world.protagonist()
        events: list[Event] = []
        secrets_by_id = {s.id: s for s in world.secrets}
        surviving: list[Hook] = []
        for hook in world.hooks:
            if hook.target_id != prot.id:
                surviving.append(hook)
                continue
            secret = secrets_by_id.get(hook.secret_id)
            if secret is None or secret.exposed:
                # Underlying secret gone/already public → hook is spent.
                continue
            use_prob = _USE_BASE_PROB + (_USE_STRONG_BONUS if hook.strength == "strong" else 0.0)
            if rng.random() >= use_prob:
                surviving.append(hook)
                continue
            # Decide blackmail vs exposure by the holder's disposition —
            # their affection SHIFTED by how they read the protagonist.
            affection = _affection_toward(world, hook.holder_id, prot.id)
            disposition = affection + _read_disposition_shift(
                world, hook.holder_id, prot.id
            )
            if disposition < _EXPOSE_AFFECTION_CEIL:
                ev = self._expose(world, year, hook, secret)
                events.append(ev)
                # Exposure burns the hook (not appended to surviving).
            else:
                ev = self._blackmail(world, year, hook, secret)
                events.append(ev)
                hook.used = True
                surviving.append(hook)  # blackmail is recurring
        world.hooks = surviving
        return events

    @staticmethod
    def _blackmail(world: WorldState, year: int, hook: Hook, secret: Secret) -> Event:
        prot = world.protagonist()
        fin = prot.finances
        price = 0.0
        if fin.liquid_savings > 0.0:
            if money.historical_replay():
                price = fin.liquid_savings * (_BLACKMAIL_FRACTION * secret.severity)
                fin.liquid_savings = fin.liquid_savings - price
            else:
                cents = money.ratio(fin.cents("liquid_savings"), money.decimal(_BLACKMAIL_FRACTION) * money.decimal(secret.severity))
                holder = world.characters.get(hook.holder_id)
                if cents and holder is not None and holder.id != prot.id and holder.death_year is None:
                    fin.transfer_to(holder.finances, cents, donor_id=prot.id, recipient_id=holder.id)
                    price = cents / 100
        holder = world.characters.get(hook.holder_id)
        holder_name = holder.name if holder is not None else "someone"
        return Event(
            year=year,
            category="chaos",
            title="Paid for silence",
            description=(
                f"{holder_name.split(' ', 1)[0]} leaned on what they knew; "
                f"{prot.name} paid {price:,.0f} to keep the "
                f"{secret.source_event_kind} buried."
            ),
            involved=[hook.holder_id],
            actor_id=hook.holder_id,
            tags=["secret", "blackmail", "leverage", "trauma", secret.source_event_kind],
            ripple_horizon=2,
            impacts={"stress_load": 0.08},
            origin="agent:secrets",
        )

    @staticmethod
    def _expose(world: WorldState, year: int, hook: Hook, secret: Secret) -> Event:
        prot = world.protagonist()
        # Latch the secret.
        secret.exposed = True
        secret.exposed_year = year
        # Flip the underlying uncaught crime to caught, dated to NOW so the
        # incarceration window opens from the conviction year — the
        # sentence ledger stays consistent (year_of_term == 1 next tick).
        sentence = max(1, round(secret.severity * _EXPOSURE_SENTENCE_SCALE))
        new_history = []
        flipped = False
        for cr in prot.criminal_history:
            if (
                not flipped
                and not cr.caught
                and cr.kind == secret.source_event_kind
                and cr.year == secret.origin_year
            ):
                new_history.append(cr.model_copy(update={
                    "caught": True,
                    "sentence_years": min(50, int(sentence)),
                    "year": year,  # conviction lands now
                }))
                flipped = True
            else:
                new_history.append(cr)
        prot.criminal_history = new_history
        # Public fallout: notoriety up, social reputation down.
        prot.notoriety = max(-1.0, min(1.0, prot.notoriety + 0.25 * secret.severity))
        prot.reputation.social = max(-1.0, min(1.0, prot.reputation.social - 0.3 * secret.severity))
        holder = world.characters.get(hook.holder_id)
        holder_name = holder.name if holder is not None else "someone"
        return Event(
            year=year,
            category="chaos",
            title="The past caught up",
            description=(
                f"{holder_name.split(' ', 1)[0]} blew it open: {prot.name}'s "
                f"{secret.source_event_kind} from {secret.origin_year} is public. "
                f"A {sentence}-year reckoning lands."
            ),
            involved=[hook.holder_id],
            actor_id=hook.holder_id,
            tags=["secret", "exposure", "leverage", "scandal", "trauma", secret.source_event_kind],
            ripple_horizon=6,
            impacts={"stress_load": 0.25},
            origin="agent:secrets",
        )

    # ------------------------------------------------------------------
    # 4. EXPIRE
    # ------------------------------------------------------------------

    @staticmethod
    def _expire_hooks(world: WorldState, year: int) -> None:
        world.hooks = [
            h for h in world.hooks
            if h.expires_year is None or year < h.expires_year
        ]


# ----------------------------------------------------------------------
# Module helpers
# ----------------------------------------------------------------------


def _salient_npcs(world: WorldState, *, max_n: int) -> list[tuple[str, float]]:
    """Top-N living NPCs by max edge salience to the protagonist, as
    (npc_id, salience). Same salience rule the other agents use."""
    pid = world.protagonist_id
    salience_by_id: dict[str, float] = {}
    for (a, b), rel in world.graph.edges.items():
        if rel.salience < _DISCOVERY_SALIENCE_FLOOR:
            continue
        if a == pid:
            other = b
        elif b == pid:
            other = a
        else:
            continue
        salience_by_id[other] = max(salience_by_id.get(other, 0.0), float(rel.salience))
    ranked = sorted(salience_by_id.items(), key=lambda kv: (-kv[1], kv[0]))
    out: list[tuple[str, float]] = []
    for cid, sal in ranked[:max_n]:
        char = world.characters.get(cid)
        if char is None or char.is_protagonist or char.death_year is not None:
            continue
        out.append((cid, sal))
    return out


def _affection_toward(world: WorldState, holder_id: str, target_id: str) -> float:
    """Holder→target affection (normalized to ~[-1, 1] from the edge's
    [-100, 100]). Missing edge reads as neutral 0.0."""
    rel = world.graph.get(holder_id, target_id)
    if rel is None:
        return 0.0
    return max(-1.0, min(1.0, rel.affection / 100.0))


def _read_disposition_shift(world: WorldState, holder_id: str, target_id: str) -> float:
    """How the holder's MODEL of the protagonist (their read) shifts the
    expose-vs-blackmail disposition. Reading you as dangerous/cold lowers it
    (toward exposure); warm/safe raises it (toward blackmail). 0.0 when no
    read has formed — so an un-modelled holder behaves exactly as before."""
    rel = world.graph.get(holder_id, target_id)
    if rel is None or not rel.read:
        return 0.0
    danger = rel.read.get("danger", 0.5)
    warmth = rel.read.get("warmth", 0.5)
    return _READ_WARMTH_WEIGHT * (warmth - 0.5) - _READ_DANGER_WEIGHT * (danger - 0.5)


__all__ = ["SecretsAgent"]
