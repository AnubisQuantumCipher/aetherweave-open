"""Internal Auditor — runs a strategy sweep and writes a balance report.

The auditor is a thin orchestrator over the existing strategy harness
(``scripts.sim_harness``) and the postmortem ribbon engine
(``aetherweave.agents.legacy.LegacyAgent``). It runs N lives per strategy,
collects per-life metrics + the WorldState + the per-year event signature,
then projects six balance checks:

  1. Degenerate loops    — strategies where >=3 lives share an identical
                           per-year event sequence (engine is reproducing
                           itself instead of branching).
  2. Solved strategy     — one strategy dominates lifespan + career_events +
                           relationships by more than 20% over the cross-
                           strategy mean (engine has a free lunch).
  3. Death-cause balance — % accident vs chronic vs old_age. Flagged when
                           accident-rate exceeds 60% (mortality model is
                           too punishing on the young).
  4. Ribbon distribution — count observed awards and retain a concrete
                           seed/strategy witness for each observed ribbon.
                           Missing awards in a finite cohort are not proof
                           of unreachable criteria; evaluation errors fail
                           the audit.
  5. Determinism re-check — re-runs the cohort with the same seed-base and
                           confirms every metric matches the first pass.
  6. Honest null         — when none of the above fires, the report says so
                           and lists the per-strategy means anyway, so the
                           operator never has to wonder if the auditor ran.

Output:
    reports/audit_<seed_base>.md  — markdown report with the sections above
                                    plus concrete observations and a small
                                    suggested-tweak block (data-only: event
                                    weights, mortality multipliers).

CLI:
    aetherweave audit [--seed-base N]   — runs the full 4x5 sweep
    python -m scripts.auditor [...]     — standalone entrypoint
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path
from statistics import mean
from typing import Any

from aetherweave.agents.legacy import LegacyAgent, Ribbon
from aetherweave.models import WorldState

from aetherweave.utils.rng import stable_hash32

from .sim_harness import (
    STRATEGIES,
    available_strategies,
    run_single_life_detailed,
)

# Bucket definition — the design doc asks for "% accident vs chronic vs old_age."
# The mortality model emits seven labels; we map the disease-class causes
# (cardiac/cancer/stroke/chronic) into one chronic bucket so the percentages
# are comparable across runs. cognitive_decline rolls into old_age since the
# rules treat it as a senescence pathway (age >= 70 / >= 90 gates).
_CAUSE_BUCKETS: dict[str, str] = {
    "accident": "accident",
    "cardiac": "chronic_disease",
    "cancer": "chronic_disease",
    "stroke": "chronic_disease",
    "chronic": "chronic_disease",
    "old_age": "old_age",
    "cognitive_decline": "old_age",
    "alive_at_horizon": "alive_at_horizon",
}

# Dominance threshold for the "solved strategy" check. 20% per the design
# brief — strict enough to surface a real free lunch, loose enough that
# normal strategy variance doesn't false-positive.
_DOMINANCE_PCT = 0.20

# Accident-rate ceiling for the death-cause balance check. A run where >60%
# of dead lives died in accidents means the mortality model is reading the
# young as too fragile (engine balance bug, not a design choice).
_ACCIDENT_RATE_CEIL = 0.60

# Default cohort shape — 5 strategies x 4 lives = 20 lives. Years horizon
# matches the Phase 2 playtest so the auditor's numbers are comparable.
DEFAULT_LIVES_PER = 4
DEFAULT_YEARS = 90
DEFAULT_SEED_BASE = 1729
DEFAULT_REPORT_DIR = Path("reports")


def _classify_cause(cause: str) -> str:
    """Map a cause-of-death string to its bucket. Unknown causes count as
    'other' so a future engine label doesn't silently distort percentages."""
    return _CAUSE_BUCKETS.get(cause, "other")


def _bucketize_causes(lives: list[dict[str, Any]]) -> dict[str, int]:
    """Return {bucket: count} across the cohort. Empty cohort -> empty dict."""
    counts: Counter[str] = Counter()
    for life in lives:
        counts[_classify_cause(str(life["cause_of_death"]))] += 1
    return dict(counts)


def _detect_degenerate_loops(
    signatures_by_strategy: dict[str, list[tuple[tuple[str, ...], ...]]],
    min_lives: int = 3,
) -> list[dict[str, Any]]:
    """Find strategies where >= ``min_lives`` lives executed an identical event
    sequence. Returns a list of finding records (one per offending strategy)."""
    findings: list[dict[str, Any]] = []
    for strat, sigs in signatures_by_strategy.items():
        sig_counts = Counter(sigs)
        for sig, count in sig_counts.items():
            if count >= min_lives:
                findings.append(
                    {
                        "strategy": strat,
                        "duplicate_count": count,
                        "total_lives": len(sigs),
                        # Truncate the signature in the report — full sigs are
                        # available via the auditor's `--verbose` path if we
                        # ever wire it; here we want the report to stay scannable.
                        "sample_first_3_years": sig[:3],
                    }
                )
    return findings


def _detect_solved_strategy(
    per_strategy_means: dict[str, dict[str, float]],
    threshold: float = _DOMINANCE_PCT,
) -> list[dict[str, Any]]:
    """Flag any strategy that beats the cross-strategy mean by more than
    ``threshold`` on ALL of lifespan / career_events_count / relationship_count.

    Returns at most one record per strategy (a strategy can only be "solved"
    by one combined signal — we don't double-count partial dominance)."""
    metrics_to_check = ("lifespan", "career_events_count", "relationship_count")
    findings: list[dict[str, Any]] = []
    for metric in metrics_to_check:
        # No-op safety: dictionaries with a single strategy can't be "solved."
        if len(per_strategy_means) < 2:
            return []
    # Compute cross-strategy mean per metric once.
    overall = {
        m: mean(s[m] for s in per_strategy_means.values()) for m in metrics_to_check
    }
    for strat, means_dict in per_strategy_means.items():
        ratios = {m: (means_dict[m] / overall[m] - 1.0) if overall[m] > 0 else 0.0 for m in metrics_to_check}
        if all(ratios[m] > threshold for m in metrics_to_check):
            findings.append(
                {
                    "strategy": strat,
                    "ratios_pct": {m: round(ratios[m] * 100, 1) for m in metrics_to_check},
                    "strategy_means": {m: round(means_dict[m], 2) for m in metrics_to_check},
                    "cohort_means": {m: round(overall[m], 2) for m in metrics_to_check},
                }
            )
    return findings


def _evaluate_ribbon_distribution(
    lives_with_world: list[tuple[dict[str, Any], WorldState, float]],
    catalog: tuple[Ribbon, ...],
) -> tuple[dict[str, int], list[Ribbon], dict[str, dict[str, Any]], int, int]:
    """Observed awards, one reproducible witness per award, and coverage counts.

    A failed evaluator is not evidence of an unearned ribbon. Abort rather
    than generating an apparently successful distribution report.
    """
    agent = LegacyAgent()
    if agent.catalog != catalog:
        raise ValueError("Ribbon audit catalog differs from evaluator catalog")
    earned_counts: Counter[str] = Counter()
    witnesses: dict[str, dict[str, Any]] = {}
    evaluated = skipped = 0
    for metrics, world, peak_vitality in lives_with_world:
        # Only evaluate at end-of-life — that's what the postmortem screen
        # does, and that's the contract the ribbon criteria were designed
        # against. Lives still alive at the horizon are skipped because the
        # final_age_min / death_year criteria don't apply.
        prot = world.protagonist()
        if prot.death_year is None:
            skipped += 1
            continue
        try:
            earned = agent.evaluate(world, peak_vitality=peak_vitality)
        except Exception as exc:
            raise RuntimeError(
                f"Ribbon evaluation failed for strategy={metrics['strategy']}, "
                f"seed={metrics['seed']}, life_idx={metrics['life_idx']}; "
                "distribution is not qualified"
            ) from exc
        evaluated += 1
        for ribbon in earned:
            earned_counts[ribbon.id] += 1
            witnesses.setdefault(ribbon.id, {
                "strategy": metrics["strategy"], "seed": metrics["seed"],
                "life_idx": metrics["life_idx"], "death_year": prot.death_year,
            })
    counts = {ribbon.id: earned_counts.get(ribbon.id, 0) for ribbon in catalog}
    not_observed = [ribbon for ribbon in catalog if counts[ribbon.id] == 0]
    return counts, not_observed, witnesses, evaluated, skipped


def _determinism_recheck(
    base_seed: int,
    lives_per: int,
    years: int,
    first_pass: list[dict[str, Any]],
) -> tuple[bool, list[dict[str, Any]]]:
    """Re-run the entire sweep with identical seed inputs and compare the
    metric tuples element-by-element. Returns (passed, mismatches).

    A mismatch is reported as a small dict so the report can show exactly
    which (strategy, life_idx) drifted and on which metric.
    """
    # Use the EXACT same seed-construction the harness uses
    # (base + life_idx + stable_hash32(strat_name) % 100000) so this is a
    # real determinism check, not a divergent run that happens to compare
    # seeds against each other. Python's salted hash() drifts across
    # processes (PYTHONHASHSEED) and was the reason audit reports differed
    # run-to-run on the same --seed-base.
    second_pass: list[dict[str, Any]] = []
    for strat_name in sorted({row["strategy"] for row in first_pass}):
        fn = STRATEGIES[strat_name]
        for life_idx in range(lives_per):
            seed = base_seed + life_idx + stable_hash32(strat_name) % 100000
            metrics, _world, _sig, _peak = run_single_life_detailed(
                strategy_name=strat_name,
                strategy_fn=fn,
                years=years,
                seed=seed,
                life_idx=life_idx,
            )
            second_pass.append(metrics)
    mismatches: list[dict[str, Any]] = []
    # Index first_pass by (strategy, life_idx) so the comparison is order-
    # independent (in case a future refactor changes iteration order).
    first_index = {(m["strategy"], m["life_idx"]): m for m in first_pass}
    compare_keys = (
        "lifespan",
        "cause_of_death",
        "peak_vitality",
        "mean_stress",
        "career_events_count",
        "final_human_capital",
        "event_count",
        "relationship_count",
    )
    for m2 in second_pass:
        key = (m2["strategy"], m2["life_idx"])
        m1 = first_index.get(key)
        if m1 is None:
            mismatches.append({"strategy": key[0], "life_idx": key[1], "issue": "missing_in_first_pass"})
            continue
        for k in compare_keys:
            if m1[k] != m2[k]:
                mismatches.append(
                    {
                        "strategy": key[0],
                        "life_idx": key[1],
                        "metric": k,
                        "first_pass": m1[k],
                        "second_pass": m2[k],
                    }
                )
    return (not mismatches, mismatches)


def _suggest_tweaks(
    cause_buckets: dict[str, int],
    solved: list[dict[str, Any]],
    unobtainable: list[Ribbon],
    degenerate: list[dict[str, Any]],
) -> list[str]:
    """Build a short list of data-only suggestions the operator can apply
    without touching engine code. Suggestions reference data files
    (event_catalog.yaml, mortality multipliers, legacy_ribbons.yaml) so the
    operator knows exactly where to edit."""
    tips: list[str] = []
    total_deaths = sum(c for k, c in cause_buckets.items() if k != "alive_at_horizon")
    if total_deaths > 0:
        accident_rate = cause_buckets.get("accident", 0) / total_deaths
        if accident_rate > _ACCIDENT_RATE_CEIL:
            tips.append(
                f"accident rate is {accident_rate:.0%} of deaths — consider lowering "
                "the young-adult accident mortality multiplier in "
                "`src/aetherweave/simulation/rules/mortality.py` (the `accident` "
                "branch around age<25 with no chronic_conditions). Data-only tweak: "
                "raise the floor on baseline vitality for under-25 in the "
                "generator, or add a protective youth-resilience modifier to "
                "`event_catalog.yaml` health events."
            )
    for finding in solved:
        tips.append(
            f"strategy `{finding['strategy']}` dominates lifespan + career + "
            "relationships by >20% — consider rebalancing the strategy bot's "
            "intensity values in `scripts/sim_harness.py` or lowering the engine "
            "reward for its dominant action keyword."
        )
    for finding in degenerate:
        tips.append(
            f"strategy `{finding['strategy']}` produced "
            f"{finding['duplicate_count']}/{finding['total_lives']} lives with an "
            "identical event sequence — the engine isn't branching enough for "
            "this archetype. Add more variant entries to "
            "`data/event_catalog.yaml` for the matching category, or widen the "
            "per-year RNG salt in the strategy bot so two lives diverge."
        )
    if unobtainable:
        tips.append(
            f"{len(unobtainable)} ribbons were not observed. Test targeted "
            "qualifying and near-miss scenarios or larger representative cohorts "
            "before changing criteria; this sample does not prove unreachability."
        )
    return tips


def _render_report(
    *,
    seed_base: int,
    lives_per: int,
    years: int,
    rows: list[dict[str, Any]],
    per_strategy_means: dict[str, dict[str, float]],
    degenerate: list[dict[str, Any]],
    solved: list[dict[str, Any]],
    cause_buckets: dict[str, int],
    ribbon_counts: dict[str, int],
    unobtainable: list[Ribbon],
    ribbon_witnesses: dict[str, dict[str, Any]],
    ribbon_evaluated: int,
    ribbon_skipped: int,
    determinism_passed: bool,
    determinism_mismatches: list[dict[str, Any]],
    catalog: tuple[Ribbon, ...],
) -> str:
    """Render the full markdown report. Pure function — no I/O — so tests
    can call it directly and assert on the string."""
    lines: list[str] = []
    lines.append(f"# AetherWeave Internal Audit — seed_base {seed_base}")
    lines.append("")
    lines.append(
        f"Cohort: {len(per_strategy_means)} strategies x {lives_per} lives x "
        f"{years}-year horizon = {len(rows)} total lives."
    )
    lines.append("")
    lines.append(
        "Descriptive fictional simulation sample only. Strategy runs use different "
        "seed streams; these are not matched-seed causal comparisons, a "
        "calibration against human populations, or a proof of realism."
    )
    lines.append("")
    lines.append("## Per-strategy means")
    lines.append("")
    lines.append("| strategy | n | lifespan | mean_stress | career_events | rels | HC | events |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for strat in sorted(per_strategy_means.keys()):
        m = per_strategy_means[strat]
        lives_n = sum(1 for r in rows if r["strategy"] == strat)
        lines.append(
            f"| {strat} | {lives_n} | {m['lifespan']:.1f} | {m['mean_stress']:.3f} | "
            f"{m['career_events_count']:.1f} | {m['relationship_count']:.1f} | "
            f"{m['final_human_capital']:.1f} | {m['event_count']:.1f} |"
        )
    lines.append("")
    lines.append("Surviving lives are right-censored at the horizon; lifespan column is observed age, not a survival estimate.")
    lines.append("")
    lines.append("| strategy | deaths | alive at horizon | observed age range |")
    lines.append("|---|---:|---:|---:|")
    for strat in sorted(per_strategy_means):
        sample = [r for r in rows if r["strategy"] == strat]
        survivors = sum(r["cause_of_death"] == "alive_at_horizon" for r in sample)
        ages = [r["lifespan"] for r in sample]
        lines.append(f"| {strat} | {len(sample)-survivors} | {survivors} | {min(ages)}–{max(ages)} |")
    lines.append("")

    lines.append("## 1. Degenerate loops (>=3 identical event sequences)")
    lines.append("")
    if degenerate:
        for f in degenerate:
            lines.append(
                f"- **{f['strategy']}**: {f['duplicate_count']} / {f['total_lives']} "
                "lives share an identical event sequence. "
                f"First 3 years (sample): `{f['sample_first_3_years']}`."
            )
    else:
        lines.append("None detected — every strategy's lives diverged enough that no three shared an identical year-by-year event sequence.")
    lines.append("")

    lines.append("## 2. Solved strategy (>20% dominance on lifespan + career + relationships)")
    lines.append("")
    if solved:
        for f in solved:
            ratios = f["ratios_pct"]
            lines.append(
                f"- **{f['strategy']}** beats the cohort mean by "
                f"+{ratios['lifespan']:.1f}% lifespan, "
                f"+{ratios['career_events_count']:.1f}% career events, "
                f"+{ratios['relationship_count']:.1f}% relationships."
            )
            lines.append(
                f"  - strategy means: {f['strategy_means']}; cohort means: {f['cohort_means']}"
            )
    else:
        lines.append("None — no single strategy beats the cohort mean by >20% on all three signals simultaneously.")
    lines.append("")

    lines.append("## 3. Death-cause balance")
    lines.append("")
    total_deaths = sum(c for k, c in cause_buckets.items() if k != "alive_at_horizon")
    lines.append(f"Total deaths in cohort: {total_deaths} (alive_at_horizon: {cause_buckets.get('alive_at_horizon', 0)}).")
    lines.append("")
    lines.append("| bucket | count | % of deaths |")
    lines.append("|---|---:|---:|")
    for bucket in ("accident", "chronic_disease", "old_age", "other"):
        c = cause_buckets.get(bucket, 0)
        pct = (c / total_deaths * 100.0) if total_deaths > 0 else 0.0
        lines.append(f"| {bucket} | {c} | {pct:.1f}% |")
    lines.append("")
    if total_deaths > 0:
        accident_pct = cause_buckets.get("accident", 0) / total_deaths
        if accident_pct > _ACCIDENT_RATE_CEIL:
            lines.append(
                f"**FLAG**: accident rate ({accident_pct:.0%}) exceeds the {_ACCIDENT_RATE_CEIL:.0%} ceiling. "
                "This exceeds the project's heuristic threshold; investigate ages and causes."
            )
        else:
            lines.append("Accident-share heuristic not flagged (accident <= 60% of deaths). This does not establish mortality balance or realism.")
    lines.append("")

    lines.append("## 4. Ribbon distribution")
    lines.append("")
    lines.append(f"Catalog size: {len(catalog)} ribbons; lives evaluated: {ribbon_evaluated}; skipped alive at horizon: {ribbon_skipped}; evaluation failures: 0 (otherwise the audit stops).")
    lines.append("A zero count means not observed in this finite cohort, not impossible.")
    lines.append("")
    earned_n = sum(1 for ribbon in catalog if ribbon_counts.get(ribbon.id, 0) > 0)
    lines.append(f"Earned at least once: {earned_n} / {len(catalog)}.")
    lines.append("")
    if unobtainable:
        lines.append("Not observed in this cohort (earned by zero evaluated lives):")
        for ribbon in unobtainable:
            lines.append(f"- `{ribbon.id}` — {ribbon.title}")
    else:
        lines.append("Every catalog ribbon was earned by at least one life.")
    lines.append("")
    lines.append("Earned-count distribution (sorted, ribbons earned >= 1):")
    earned_items = sorted(
        ((rid, n) for rid, n in ribbon_counts.items() if n > 0),
        key=lambda x: (-x[1], x[0]),
    )
    if earned_items:
        for rid, n in earned_items:
            witness = ribbon_witnesses[rid]
            lines.append(f"- {rid}: {n}; observed witness: strategy={witness['strategy']}, seed={witness['seed']}, life_idx={witness['life_idx']}, death_year={witness['death_year']}")
    else:
        lines.append("- (none)")
    lines.append("")

    lines.append("## 5. Determinism re-check")
    lines.append("")
    if determinism_passed:
        lines.append(f"PASS — second pass at seed_base {seed_base} produced identical metrics across all {len(rows)} lives on all 8 compared fields.")
    else:
        lines.append(f"**FAIL** — {len(determinism_mismatches)} metric mismatch(es) between passes:")
        for mm in determinism_mismatches[:10]:  # cap output so a wholesale break stays readable
            lines.append(f"- {mm}")
        if len(determinism_mismatches) > 10:
            lines.append(f"- ... and {len(determinism_mismatches) - 10} more.")
    lines.append("")

    lines.append("## 6. Suggested data-only tweaks")
    lines.append("")
    tips = _suggest_tweaks(cause_buckets, solved, unobtainable, degenerate)
    if tips:
        for tip in tips:
            lines.append(f"- {tip}")
    else:
        lines.append("No sampled heuristic flags or unobserved ribbons. This is not evidence of overall balance.")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append(
        f"Reproduce: `aetherweave audit --seed-base {seed_base}` "
        f"(or `python -m scripts.auditor --seed-base {seed_base}`)."
    )
    return "\n".join(lines)


def run_audit(
    seed_base: int = DEFAULT_SEED_BASE,
    lives_per: int = DEFAULT_LIVES_PER,
    years: int = DEFAULT_YEARS,
    report_dir: Path = DEFAULT_REPORT_DIR,
    strategy_names: list[str] | None = None,
) -> dict[str, Any]:
    """Run the auditor and write the report. Returns a dict with the report
    path, the row count, and the six finding lists/dicts.

    ``strategy_names`` defaults to all built-in strategies; the integration
    test uses a single-strategy slice with ``lives_per=1`` to keep the
    fast-suite budget tight.
    """
    if type(lives_per) is not int or lives_per < 1 or type(years) is not int or years < 1:
        raise ValueError("Audit requires a positive integer cohort size and horizon")
    if strategy_names is None:
        strategy_names = sorted(available_strategies())
    if not strategy_names or len(set(strategy_names)) != len(strategy_names):
        raise ValueError("Audit requires a nonempty, unique strategy selection")
    unknown = [s for s in strategy_names if s not in STRATEGIES]
    if unknown:
        raise ValueError(f"unknown strategies: {unknown}. Available: {sorted(STRATEGIES.keys())}")

    rows: list[dict[str, Any]] = []
    lives_with_world: list[tuple[dict[str, Any], WorldState, float]] = []
    signatures_by_strategy: dict[str, list[tuple[tuple[str, ...], ...]]] = {}
    for strat_name in strategy_names:
        fn = STRATEGIES[strat_name]
        signatures_by_strategy[strat_name] = []
        for life_idx in range(lives_per):
            seed = seed_base + life_idx + stable_hash32(strat_name) % 100000
            metrics, world, signature, peak_vitality = run_single_life_detailed(
                strategy_name=strat_name,
                strategy_fn=fn,
                years=years,
                seed=seed,
                life_idx=life_idx,
            )
            rows.append(metrics)
            lives_with_world.append((metrics, world, peak_vitality))
            signatures_by_strategy[strat_name].append(signature)

    # Per-strategy means — keep the metric set compact and aligned with the
    # report's primary table; ribbon_count is intentionally excluded here
    # (the ribbon section below carries the full breakdown).
    per_strategy_means: dict[str, dict[str, float]] = {}
    for strat in strategy_names:
        strat_rows = [r for r in rows if r["strategy"] == strat]
        if not strat_rows:
            continue
        per_strategy_means[strat] = {
            "lifespan": mean(r["lifespan"] for r in strat_rows),
            "mean_stress": mean(r["mean_stress"] for r in strat_rows),
            "career_events_count": mean(r["career_events_count"] for r in strat_rows),
            "relationship_count": mean(r["relationship_count"] for r in strat_rows),
            "final_human_capital": mean(r["final_human_capital"] for r in strat_rows),
            "event_count": mean(r["event_count"] for r in strat_rows),
        }

    degenerate = _detect_degenerate_loops(signatures_by_strategy)
    solved = _detect_solved_strategy(per_strategy_means)
    cause_buckets = _bucketize_causes(rows)
    catalog = LegacyAgent().catalog
    ribbon_counts, unobtainable, ribbon_witnesses, ribbon_evaluated, ribbon_skipped = _evaluate_ribbon_distribution(lives_with_world, catalog)
    # Re-run exactly the selected cohort and compare the eight descriptive fields.
    determinism_passed, determinism_mismatches = _determinism_recheck(
        base_seed=seed_base,
        lives_per=lives_per,
        years=years,
        first_pass=rows,
    )

    report_text = _render_report(
        seed_base=seed_base,
        lives_per=lives_per,
        years=years,
        rows=rows,
        per_strategy_means=per_strategy_means,
        degenerate=degenerate,
        solved=solved,
        cause_buckets=cause_buckets,
        ribbon_counts=ribbon_counts,
        unobtainable=unobtainable,
        ribbon_witnesses=ribbon_witnesses,
        ribbon_evaluated=ribbon_evaluated,
        ribbon_skipped=ribbon_skipped,
        determinism_passed=determinism_passed,
        determinism_mismatches=determinism_mismatches,
        catalog=catalog,
    )
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / f"audit_{seed_base}.md"
    report_path.write_text(report_text, encoding="utf-8")

    return {
        "report_path": report_path,
        "rows": rows,
        "per_strategy_means": per_strategy_means,
        "degenerate_findings": degenerate,
        "solved_findings": solved,
        "cause_buckets": cause_buckets,
        "ribbon_counts": ribbon_counts,
        "not_observed_ribbons": [r.id for r in unobtainable],
        # Compatibility alias for older local callers. It is sample absence,
        # not a claim of impossibility; use not_observed_ribbons in new code.
        "unobtainable_ribbons": [r.id for r in unobtainable],
        "ribbon_witnesses": ribbon_witnesses,
        "ribbon_evaluated": ribbon_evaluated,
        "ribbon_skipped_alive": ribbon_skipped,
        "determinism_passed": determinism_passed,
        "determinism_mismatches": determinism_mismatches,
    }


def main(argv: list[str] | None = None) -> int:
    """Standalone entry point. ``aetherweave audit`` wires through the
    same `run_audit` so behavior is identical between the package CLI and
    the bare-script call."""
    parser = argparse.ArgumentParser(
        prog="aetherweave.auditor",
        description="Run the 20-life balance audit and write a markdown report.",
    )
    parser.add_argument("--seed-base", type=int, default=DEFAULT_SEED_BASE, help="Base seed for the cohort.")
    parser.add_argument("--lives-per", type=int, default=DEFAULT_LIVES_PER, help="Lives per strategy.")
    parser.add_argument("--years", type=int, default=DEFAULT_YEARS, help="Years per life.")
    parser.add_argument(
        "--report-dir",
        type=Path,
        default=DEFAULT_REPORT_DIR,
        help="Directory for the audit report (default: reports/).",
    )
    args = parser.parse_args(argv)
    result = run_audit(
        seed_base=args.seed_base,
        lives_per=args.lives_per,
        years=args.years,
        report_dir=args.report_dir,
    )
    print(f"Audit report written to {result['report_path']}")
    print(f"  rows: {len(result['rows'])}")
    print(f"  determinism: {'PASS' if result['determinism_passed'] else 'FAIL'}")
    print(f"  degenerate findings: {len(result['degenerate_findings'])}")
    print(f"  solved findings: {len(result['solved_findings'])}")
    print(f"  ribbons not observed in cohort: {len(result['not_observed_ribbons'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
