# AetherWeave Internal Audit — seed_base 500

Cohort: 5 strategies x 4 lives x 90-year horizon = 20 total lives.

## Per-strategy means

| strategy | n | lifespan | mean_stress | career_events | rels | HC | events |
|---|---:|---:|---:|---:|---:|---:|---:|
| balanced | 4 | 76.2 | 0.836 | 55.2 | 43.5 | 100.8 | 130.0 |
| career_climber | 4 | 68.2 | 0.920 | 48.8 | 49.0 | 94.1 | 118.2 |
| family_first | 4 | 76.5 | 0.430 | 54.8 | 51.2 | 63.5 | 129.0 |
| hedonist | 4 | 56.2 | 0.654 | 37.5 | 36.2 | 70.6 | 81.5 |
| risk_taker | 4 | 61.8 | 0.844 | 44.8 | 32.8 | 120.0 | 105.5 |

## 1. Degenerate loops (>=3 identical event sequences)

None detected — every strategy's lives diverged enough that no three shared an identical year-by-year event sequence.

## 2. Solved strategy (>20% dominance on lifespan + career + relationships)

None — no single strategy beats the cohort mean by >20% on all three signals simultaneously.

## 3. Death-cause balance

Total deaths in cohort: 20 (alive_at_horizon: 0).

| bucket | count | % of deaths |
|---|---:|---:|
| accident | 1 | 5.0% |
| chronic_disease | 19 | 95.0% |
| old_age | 0 | 0.0% |
| other | 0 | 0.0% |

Distribution is within balance (accident <= 60% of deaths).

## 4. Ribbon distribution

Catalog size: 20 ribbons; lives evaluated: 20.

Earned at least once: 19 / 20.

Unobtainable in this cohort (earned by zero lives):
- `iron_constitution` — Iron Constitution

Earned-count distribution (sorted, ribbons earned >= 1):
- peak_vigor: 20
- serial_pivoter: 20
- clean_record: 16
- quiet_risk_taker: 15
- lonely_legend: 12
- chronic_burden: 11
- late_bloomer: 11
- long_marriage: 7
- crooked_survivor: 6
- freedom_first: 6
- solitary_seeker: 6
- builder_of_things: 5
- anchor_of_calm: 3
- family_tree: 3
- brief_comet: 1
- cut_short: 1
- founder_of_lines: 1
- marathon_run: 1
- steady_anchor: 1

## 5. Determinism re-check

PASS — second pass at seed_base 500 produced identical metrics across all 20 lives on all 8 compared fields.

## 6. Suggested data-only tweaks

- ribbon `iron_constitution` (Iron Constitution) earned by zero lives — either tighten the criteria in `data/legacy_ribbons.yaml` to match engine reality, or add the missing engine pathway (event tag, career milestone) so the ribbon becomes reachable.

---

Reproduce: `aetherweave audit --seed-base 500` (or `python -m scripts.auditor --seed-base 500`).