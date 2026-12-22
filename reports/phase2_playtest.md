# Phase 2 Playtest — 20-Life Strategy Sweep

Gate run for Phase 2. Five strategy bots, four lives per bot, ninety-year
horizon, base seed `200`.

Reproduction:

```
uv run aetherweave sim \
    --strategies family,career,risk,hedonist,balanced \
    --lives 4 --years 90 --seed 200 \
  > /tmp/p2_playtest.txt 2>&1
```

Raw per-life rows: `/tmp/aetherweave_harness.csv`.

## Run-time precondition

The first attempt at this gate raised
`pydantic_core.ValidationError: CareerState.human_capital` — the engine's
`risk`/`bold` branch in `src/aetherweave/simulation/engine.py` did an
unbounded `+= 4.0` and overran the model's `le=120.0` ceiling on a long
career-climber life. Fixed by clamping at the engine site
(`min(120.0, ...)`); model contract unchanged. Full test suite remains
100/100 green after the fix.

## Per-strategy summary

n = 4 lives per row. All numbers are means over the four lives unless
otherwise stated.

| strategy        | lifespan (mean / min–max) | mean stress | career events | final HC | rels | accolades* |
|-----------------|--------------------------:|------------:|--------------:|---------:|-----:|-----------:|
| family_first    | 74.25 / 72–80             | 0.515       | 55.5          |  56.88   | 48.75 | 13 |
| career_climber  | 75.75 / 71–81             | 0.911       | 55.5          |  96.45   | 42.75 | 17 |
| risk_taker      | 65.50 / 61–72             | 0.914       | 48.5          | 120.00   | 44.50 | 16 |
| hedonist        | 60.00 / 46–74             | 0.699       | 42.75         |  75.71   | 47.75 | 13 |
| balanced        | 63.50 / 42–77             | 0.786       | 45.25         |  94.91   | 40.75 | 16 |

\* "Accolades" here means sum of ribbon-tags awarded across the four
lives. The harness emits seven ribbon categories
(`lived_past_80`, `centenarian`, `peak_vitality_95`, `low_stress_life`,
`career_grinder`, `high_human_capital`, `rich_social_graph`). No life in
this run earned `centenarian` or `low_stress_life`.

### Cause-of-death distribution (20 lives total)

| cause             | count |
|-------------------|------:|
| cardiac           | 11    |
| chronic           | 4     |
| cancer            | 3     |
| cognitive_decline | 2     |
| alive_at_horizon  | 0     |

Every life ran to death inside the 90-year horizon. No survivors —
mortality model is binding.

## Top 3 stories

1. **Longest lived — `career_climber` life #1, seed 25358 → 64599.**
   Reached age 81 (chronic cause-of-death), mean stress 0.95 the whole
   way, peak vitality 97.3, 56 career events, final human capital 94.9.
   Ribbons: `lived_past_80 · peak_vitality_95 · career_grinder ·
   high_human_capital · rich_social_graph`. Career grind paid in
   longevity *and* HC despite near-saturated stress.

2. **Most career events — `family_first` life #0, seed 25357.** 56
   career events over a 73-year life. Notable because the bot never
   emits a `career`-coded action — every entry on the career timeline
   comes from the engine's own role-assignment passes firing on a life
   that was deliberately steering toward family. Surfaces an engine
   behavior: career history accumulates regardless of declared
   strategy. Mean stress 0.59, peak vitality 100, final HC 54.8.

3. **Most ripples (event_count) — `career_climber` life #2, seed
   64600.** 147 lifetime events in 67 years (≈2.2 events/yr versus the
   run-wide mean of ≈1.7). Ended at age 71, cardiac, peak vitality
   96.5, final HC 91.6. This is the closest thing to a
   "high-action-density" run in the sample and the only `career_climber`
   life that died before lifespan 73 — suggests density is bought with
   years.

## Balance observations

1. **RiskTaker is a clamped attractor, not a distribution.** All four
   risk_taker lives finished at human_capital exactly 120.00. The
   clamp added in the engine fix surfaces a deeper design issue: the
   risk/bold branch is one-way upward on success and the bot fires
   risk almost every year, so the cap saturates roughly mid-life and
   stays there. Suggested follow-up: a stochastic decay or a
   risk-of-loss leg on the same branch.

2. **FamilyFirst delivers low stress (0.51, ~0.4 below career/risk) and
   flat career growth (final HC 56.9 vs 96+ for career/risk/balanced).**
   This matches the design example in the task brief and is the
   cleanest single piece of evidence that strategy choice moves
   `health.stress_load` and `career.human_capital` in opposite
   directions.

3. **Hedonist has the widest lifespan variance (46–74, span 28 years)
   and the worst mean lifespan (60).** No other bot has a sub-60 life
   either floor or mean. The 18% "bold pursuit" branch plus the
   no-invest action grammar is producing real volatility, which is the
   intended shape — Hedonist is the high-variance lane and it shows.

4. **Ribbon thresholds are no longer discriminative.** All 20 lives
   earned `peak_vitality_95`, `career_grinder`, and
   `rich_social_graph`. The first two are uniformly saturated; the
   third is uniformly hit. Suggested follow-up: raise
   `career_grinder` from `>=5` toward `>=30` (current min is 25,
   median ~50), tighten `peak_vitality_95` to `>=99`, and lift
   `rich_social_graph` threshold above the current saturated band.
   Without this, ribbons can't differentiate Tier-A outcomes from
   typical ones.

5. **Cardiac dominates cause-of-death (11/20).** No alternative cause
   exceeds 4 in 20 lives. Either the cardiac branch in `resolve_cause`
   is over-weighted relative to chronic/cancer/cognitive_decline, or
   the mortality model funnels too many high-stress endings into the
   same bucket. Worth a `resolve_cause` distribution audit before
   Phase 3 ships any cause-specific narrative content.

## Files

- Raw CSV: `/tmp/aetherweave_harness.csv` (20 rows + header)
- Run log: `/tmp/p2_playtest.txt`
- Harness source: `scripts/sim_harness.py`
- Engine clamp applied: `src/aetherweave/simulation/engine.py` lines
  149–152
