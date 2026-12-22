"""Strategy-bot simulation harness.

Runs multiple lives per strategy through the real engine (``Director.run_year``),
producing per-life metrics (lifespan, cause_of_death, peak vitality, mean stress,
career events count, final human capital, event count, relationship count, simple
ribbons) plus per-strategy aggregates and outliers.

Each strategy is a tiny callable ``(world, age, year, rng) -> ActionIntent | None``.
The five built-ins listed in __all__ each return ActionIntents whose category
and/or description deliberately include the substrings the engine currently keys
on (``family`` / ``risk`` / ``invest`` / ``bold``) so behavior diverges measurably
year over year. We keep that engine surface intact rather than expanding it from
the harness; future engine work can read ``action.category`` directly and the
bots will still produce sensible labels.

Outputs:
    /tmp/aetherweave_harness.csv  — one row per life
    JSON summary on stdout when run as ``python -m scripts.sim_harness`` or wired
    through ``aetherweave sim --strategies ...``
"""
from __future__ import annotations

import csv
import json
import random
import sys
from pathlib import Path
from statistics import mean
from typing import Any, Callable, Dict, List, Optional

from aetherweave.models import ActionIntent, WorldState, YearResult
from aetherweave.simulation import create_initial_world, default_director
from aetherweave.simulation.life_context import derive_life_context
from aetherweave.utils.rng import make_rng, stable_hash32

# Where the per-life CSV gets written. Stable path so the operator can diff runs.
DEFAULT_CSV_PATH = Path("/tmp/aetherweave_harness.csv")

# Type alias for a strategy bot. The engine year/age are passed so bots can
# evolve their behavior across the life arc without smuggling extra state.
StrategyFn = Callable[[WorldState, int, int, random.Random], Optional[ActionIntent]]


# ---------------------------------------------------------------------------
# Strategy bots
# ---------------------------------------------------------------------------
# Engine surface contract (engine.py lines ~100-108):
#   - "family" in action.category.lower() OR "invest" in action.description.lower()
#     boosts values_alignment["family"]
#   - "risk" in action.category.lower() OR "bold" in action.description.lower()
#     does a high-variance human_capital / stress roll
# Each bot below stays within that contract so its choices actually move state.


def _family_first(world: WorldState, age: int, year: int, rng: random.Random) -> ActionIntent:
    """Family / health prioritization. Always touches the family bucket so the
    engine boosts values_alignment["family"]; older lives occasionally invest in
    health-coded actions whose description still trips the "invest" keyword."""
    if age < 18:
        return ActionIntent(category="family", description="spend time with parents and siblings", intensity=1.0)
    if age < 35:
        return ActionIntent(category="family", description="invest in starting a family", intensity=1.2)
    if age < 60:
        return ActionIntent(category="family", description="invest in family stability and home", intensity=1.1)
    return ActionIntent(category="family", description="invest in elder family care and routine health", intensity=1.0)


def _career_climber(world: WorldState, age: int, year: int, rng: random.Random) -> ActionIntent:
    """Career-first. Young = risk-taking ladder climbing (engine fires the
    bold/risk branch). Mid = pure career grind. Late = prestige consolidation
    (still career-coded but lower intensity and no risk keyword)."""
    if age < 30:
        # Engine "risk" branch — high variance human_capital roll.
        return ActionIntent(category="risk", description="bold career bet on a stretch role", intensity=1.5)
    if age < 55:
        return ActionIntent(category="career", description="invest in deep skill mastery and network", intensity=1.3)
    return ActionIntent(category="career", description="consolidate prestige, mentor, transition gracefully", intensity=0.9)


def _risk_taker(world: WorldState, age: int, year: int, rng: random.Random) -> Optional[ActionIntent]:
    """Almost yearly bold/risk action; small (~15%) chance of a recovery year to
    keep stress from saturating immediately. High variance by design."""
    if rng.random() < 0.15:
        return ActionIntent(category="health", description="recover and reset after a streak", intensity=0.8)
    descriptions = [
        "bold venture launch",
        "bold relocation across the country",
        "bold pivot into a new industry",
        "risk-on speculative bet",
        "bold public stance on a controversial topic",
    ]
    return ActionIntent(
        category="risk",
        description=descriptions[rng.randrange(len(descriptions))],
        intensity=1.6,
    )


def _hedonist(world: WorldState, age: int, year: int, rng: random.Random) -> ActionIntent:
    """Pleasure / social / impulsive. Lower conscientiousness expression. Rarely
    invests; occasionally takes a bold risk for thrill rather than gain."""
    if rng.random() < 0.18:
        return ActionIntent(category="risk", description="bold pursuit of pleasure, consequences later", intensity=1.4)
    options = [
        ("social", "throw a party with friends"),
        ("social", "weekend trip with the crew"),
        ("custom", "spend on a luxury experience"),
        ("social", "chase a new romance"),
        ("custom", "lazy season, no commitments"),
    ]
    cat, desc = options[rng.randrange(len(options))]
    return ActionIntent(category=cat, description=desc, intensity=1.0)


def _balanced(world: WorldState, age: int, year: int, rng: random.Random) -> ActionIntent:
    """Round-robin across family / career / social / risk keyed off year. Mild
    variance so two seeded lives don't share an identical action sequence."""
    rotation = [
        ("family", "invest in family time"),
        ("career", "invest in skill growth"),
        ("social", "deepen friendships"),
        ("risk", "bold but measured experiment"),
    ]
    idx = (year + age) % len(rotation)
    cat, desc = rotation[idx]
    # 20% jitter into the next slot for variety.
    if rng.random() < 0.2:
        cat, desc = rotation[(idx + 1) % len(rotation)]
    return ActionIntent(category=cat, description=desc, intensity=1.0)


STRATEGIES: Dict[str, StrategyFn] = {
    "family_first": _family_first,
    "career_climber": _career_climber,
    "risk_taker": _risk_taker,
    "hedonist": _hedonist,
    "balanced": _balanced,
}

# Short aliases let operators type ``--strategies family,career,risk`` instead
# of the longer canonical names. Canonical names remain the keys in STRATEGIES
# and in CSV/JSON output so downstream consumers see one stable label per bot.
STRATEGY_ALIASES: Dict[str, str] = {
    "family": "family_first",
    "career": "career_climber",
    "risk": "risk_taker",
}


def available_strategies() -> List[str]:
    return list(STRATEGIES.keys())


def _resolve_strategy(name: str) -> str:
    """Map a user-supplied strategy token to its canonical key, or return it
    unchanged so the unknown-name guard below can still raise a clear error."""
    return STRATEGY_ALIASES.get(name, name)


# ---------------------------------------------------------------------------
# Per-life run
# ---------------------------------------------------------------------------


def _simple_ribbons(metrics: Dict[str, Any]) -> List[str]:
    """Tiny achievement-tag set so the operator can spot interesting lives at a
    glance. Kept small and obviously honest — no fabricated milestones."""
    ribbons: List[str] = []
    if metrics["lifespan"] >= 80:
        ribbons.append("lived_past_80")
    if metrics["lifespan"] >= 100:
        ribbons.append("centenarian")
    if metrics["peak_vitality"] >= 95:
        ribbons.append("peak_vitality_95")
    if metrics["mean_stress"] <= 0.20:
        ribbons.append("low_stress_life")
    if metrics["career_events_count"] >= 5:
        ribbons.append("career_grinder")
    if metrics["final_human_capital"] >= 80:
        ribbons.append("high_human_capital")
    if metrics["relationship_count"] >= 6:
        ribbons.append("rich_social_graph")
    return ribbons


def run_single_life_detailed(
    strategy_name: str,
    strategy_fn: StrategyFn,
    years: int,
    seed: int,
    life_idx: int,
) -> tuple[Dict[str, Any], WorldState, tuple[tuple[str, ...], ...], float]:
    """Run one life and return (metrics, final WorldState, per-year event signature, peak_vitality_raw).

    The event signature is a tuple of per-year tuples of ``"category:title"``
    strings. Two lives with identical signatures executed exactly the same
    sequence of engine events — the auditor uses this to detect degenerate
    loops without smuggling extra state through the metrics dict.

    Public so the auditor (and future analysis tools) can re-use the engine
    loop without re-implementing it.
    """
    world = create_initial_world(seed)
    director = default_director(world)
    prot = world.protagonist()
    # Per-life RNG kept separate from engine streams; same seed input -> same
    # action sequence.
    bot_rng = make_rng(seed, 0, "psych", extra_salt=f"bot_{strategy_name}_{life_idx}")

    results: List[YearResult] = []
    restricted_substitutions = 0
    cause_of_death: Optional[str] = None
    peak_vitality = float(prot.health.vitality)
    stress_samples: List[float] = [prot.health.stress_load]

    for _ in range(years):
        age = world.current_year - prot.birth_year
        action = strategy_fn(world, age, world.current_year, bot_rng)
        # Bots obey the same restriction as real players. Choose an explicit
        # recovery action before requesting a turn, never catch an aborted
        # simulation and pretend its year succeeded.
        context = derive_life_context(world)
        if (world.schema_version >= 2 and context.status in {"incarcerated", "hospitalized"}
                and action is not None and action.category.strip().lower() not in {"health", "family", "recovery"}):
            action = ActionIntent(category="health", description="Tend to health", intensity=1.0)
            restricted_substitutions += 1
        year_result = director.run_year(action)
        results.append(year_result)
        # A staged commit replaces nested models. The previous protagonist is
        # only a snapshot, so all measured outcomes must read the committed one.
        prot = world.protagonist()
        peak_vitality = max(peak_vitality, float(prot.health.vitality))
        stress_samples.append(float(prot.health.stress_load))
        if year_result.death_occurred:
            cause_of_death = str(year_result.deltas.get("cause_of_death", "unknown"))
            break

    final_year = world.current_year - 1 if results else world.current_year
    lifespan = final_year - prot.birth_year if results else 0
    career_history = prot.career.history
    event_count = sum(len(r.events) for r in results)
    # Salient relationships only — same filter the engine uses for protagonist
    # support — so this number reflects "ties that still matter," not zombie edges.
    salient_relationships = sum(
        1
        for (a, b), rel in world.graph.edges.items()
        if rel.salience > 1.0 and (a == prot.id or b == prot.id)
    )

    metrics: Dict[str, Any] = {
        "strategy": strategy_name,
        "life_idx": life_idx,
        "seed": seed,
        "years_run": len(results),
        "restricted_substitutions": restricted_substitutions,
        "lifespan": lifespan,
        "cause_of_death": cause_of_death or "alive_at_horizon",
        "peak_vitality": round(peak_vitality, 2),
        "mean_stress": round(mean(stress_samples), 4) if stress_samples else 0.0,
        "career_events_count": len(career_history),
        "final_human_capital": round(float(prot.career.human_capital), 2),
        "event_count": event_count,
        "relationship_count": salient_relationships,
    }
    metrics["ribbons"] = _simple_ribbons(metrics)
    event_signature = tuple(
        tuple(f"{ev.category}:{ev.title}" for ev in r.events) for r in results
    )
    return metrics, world, event_signature, peak_vitality


def _run_single_life(
    strategy_name: str,
    strategy_fn: StrategyFn,
    years: int,
    seed: int,
    life_idx: int,
) -> Dict[str, Any]:
    """Backwards-compatible wrapper for callers that only need the flat metrics dict."""
    metrics, _world, _sig, _peak = run_single_life_detailed(
        strategy_name=strategy_name,
        strategy_fn=strategy_fn,
        years=years,
        seed=seed,
        life_idx=life_idx,
    )
    return metrics


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------


def _aggregate(lives: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Per-strategy means + outliers. Empty input returns zero-valued shape so
    downstream JSON consumers don't have to special-case missing strategies."""
    if not lives:
        return {
            "count": 0,
            "means": {},
            "outliers": {"longest_lived": [], "shortest_lived": [], "highest_stress": [], "lowest_stress": [], "most_career_events": [], "fewest_career_events": []},
        }

    means = {
        "lifespan": round(mean(l["lifespan"] for l in lives), 2),
        "peak_vitality": round(mean(l["peak_vitality"] for l in lives), 2),
        "mean_stress": round(mean(l["mean_stress"] for l in lives), 4),
        "career_events_count": round(mean(l["career_events_count"] for l in lives), 2),
        "final_human_capital": round(mean(l["final_human_capital"] for l in lives), 2),
        "event_count": round(mean(l["event_count"] for l in lives), 2),
        "relationship_count": round(mean(l["relationship_count"] for l in lives), 2),
        "restricted_substitutions": round(mean(l["restricted_substitutions"] for l in lives), 2),
    }

    def _top_bottom(key: str, n: int = 2, reverse: bool = True) -> List[Dict[str, Any]]:
        sorted_lives = sorted(lives, key=lambda x: x[key], reverse=reverse)
        # Compact projection — full row is in the CSV, this is for the JSON glance.
        return [
            {"life_idx": l["life_idx"], "seed": l["seed"], key: l[key], "cause_of_death": l["cause_of_death"]}
            for l in sorted_lives[:n]
        ]

    outliers = {
        "longest_lived": _top_bottom("lifespan", 2, reverse=True),
        "shortest_lived": _top_bottom("lifespan", 2, reverse=False),
        "highest_stress": _top_bottom("mean_stress", 2, reverse=True),
        "lowest_stress": _top_bottom("mean_stress", 2, reverse=False),
        "most_career_events": _top_bottom("career_events_count", 2, reverse=True),
        "fewest_career_events": _top_bottom("career_events_count", 2, reverse=False),
    }
    return {"count": len(lives), "means": means, "outliers": outliers}


# ---------------------------------------------------------------------------
# CSV writer
# ---------------------------------------------------------------------------

_CSV_FIELDS = [
    "strategy",
    "life_idx",
    "seed",
    "years_run",
    "restricted_substitutions",
    "lifespan",
    "cause_of_death",
    "peak_vitality",
    "mean_stress",
    "career_events_count",
    "final_human_capital",
    "event_count",
    "relationship_count",
    "ribbons",
]


def _write_csv(rows: List[Dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=_CSV_FIELDS)
        writer.writeheader()
        for row in rows:
            payload = {k: row.get(k, "") for k in _CSV_FIELDS}
            # CSV-friendly serialization of the ribbons list.
            payload["ribbons"] = ";".join(row.get("ribbons", []))
            writer.writerow(payload)


# ---------------------------------------------------------------------------
# Public entrypoint
# ---------------------------------------------------------------------------


def run_harness(
    strategies: List[str],
    lives_per: int,
    years: int,
    base_seed: int,
    csv_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Run ``lives_per`` lives for each strategy and return a dict keyed by
    strategy with ``{lives, aggregate}`` plus a flat ``rows`` list and the CSV
    path so callers can chain without re-reading the file.

    Raises ValueError on an unknown strategy name so typos fail loud rather than
    silently dropping a strategy from the run.
    """
    csv_path = csv_path or DEFAULT_CSV_PATH
    strategies = [_resolve_strategy(s) for s in strategies]
    unknown = [s for s in strategies if s not in STRATEGIES]
    if unknown:
        raise ValueError(
            f"unknown strategies: {unknown}. Available: {sorted(STRATEGIES.keys())} "
            f"(aliases: {sorted(STRATEGY_ALIASES.keys())})"
        )

    out: Dict[str, Any] = {}
    all_rows: List[Dict[str, Any]] = []
    for strat_name in strategies:
        fn = STRATEGIES[strat_name]
        lives: List[Dict[str, Any]] = []
        # Deterministic per-strategy offset. ``hash()`` is salted per-process by
        # PYTHONHASHSEED, so using it here meant the same --seed produced
        # different per-strategy means across runs. ``stable_hash32`` is a
        # zlib.crc32-backed deterministic hash that is stable across processes
        # and Python versions; modulo 100_000 preserves the original offset
        # magnitude so seed neighborhoods stay roughly where they used to be.
        strategy_offset = stable_hash32(strat_name) % 100_000
        for life_idx in range(lives_per):
            # Distinct seeds across strategies AND lives so no two runs share state.
            seed = base_seed + life_idx + strategy_offset
            metrics = _run_single_life(strat_name, fn, years, seed, life_idx)
            lives.append(metrics)
            all_rows.append(metrics)
        out[strat_name] = {"lives": lives, "aggregate": _aggregate(lives)}

    _write_csv(all_rows, csv_path)
    out["_meta"] = {
        "csv_path": str(csv_path),
        "lives_per_strategy": lives_per,
        "years_per_life": years,
        "base_seed": base_seed,
        "total_lives": len(all_rows),
    }
    return out


def main(argv: Optional[List[str]] = None) -> int:
    """Standalone entrypoint. Defaults are small so ``python -m scripts.sim_harness``
    runs in seconds without arguments."""
    import argparse

    parser = argparse.ArgumentParser(
        prog="aetherweave.sim_harness",
        description="Run AetherWeave strategy bots and emit metrics CSV + JSON summary.",
    )
    parser.add_argument(
        "--strategies",
        default=",".join(available_strategies()),
        help="Comma-separated strategy names. Default: all five.",
    )
    parser.add_argument("--lives-per", type=int, default=3, help="Lives per strategy.")
    parser.add_argument("--years", type=int, default=80, help="Years per life cap.")
    parser.add_argument("--seed", type=int, default=1729, help="Base seed.")
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV_PATH, help="CSV output path.")
    args = parser.parse_args(argv)

    names = [s.strip() for s in args.strategies.split(",") if s.strip()]
    summary = run_harness(
        strategies=names,
        lives_per=args.lives_per,
        years=args.years,
        base_seed=args.seed,
        csv_path=args.csv,
    )
    # Strip the per-life payload for stdout; keep aggregate + meta. Operators
    # who want the raw lives can read the CSV.
    compact = {k: v for k, v in summary.items() if k == "_meta"}
    for k, v in summary.items():
        if k == "_meta":
            continue
        compact[k] = v["aggregate"]
    print(json.dumps(compact, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
