# AetherWeave Internal Audit — seed_base 1236

Cohort: 5 strategies x 4 lives x 90-year horizon = 20 total lives.

## Per-strategy means

| strategy | n | lifespan | mean_stress | career_events | rels | HC | events |
|---|---:|---:|---:|---:|---:|---:|---:|
| balanced | 4 | 65.8 | 0.826 | 47.0 | 44.0 | 105.4 | 104.2 |
| career_climber | 4 | 69.8 | 0.907 | 50.2 | 47.2 | 91.8 | 123.8 |
| family_first | 4 | 76.5 | 0.464 | 54.8 | 43.5 | 55.6 | 120.0 |
| hedonist | 4 | 66.0 | 0.675 | 47.2 | 50.0 | 79.0 | 110.5 |
| risk_taker | 4 | 70.5 | 0.911 | 53.5 | 47.5 | 120.0 | 131.0 |

## 1. Degenerate loops (>=3 identical event sequences)

None detected — every strategy's lives diverged enough that no three shared an identical year-by-year event sequence.

## 2. Solved strategy (>20% dominance on lifespan + career + relationships)

None — no single strategy beats the cohort mean by >20% on all three signals simultaneously.

## 3. Death-cause balance

Total deaths in cohort: 20 (alive_at_horizon: 0).

| bucket | count | % of deaths |
|---|---:|---:|
| accident | 0 | 0.0% |
| chronic_disease | 15 | 75.0% |
| old_age | 5 | 25.0% |
| other | 0 | 0.0% |

Distribution is within balance (accident <= 60% of deaths).

## 4. Ribbon distribution

Catalog size: 20 ribbons; lives evaluated: 20.

Earned at least once: 17 / 20.

Unobtainable in this cohort (earned by zero lives):
- `brief_comet` — Brief Comet
- `marathon_run` — The Marathon
- `cut_short` — Cut Short

Earned-count distribution (sorted, ribbons earned >= 1):
- peak_vigor: 20
- serial_pivoter: 20
- clean_record: 16
- quiet_risk_taker: 14
- chronic_burden: 13
- late_bloomer: 13
- lonely_legend: 13
- builder_of_things: 8
- crooked_survivor: 7
- freedom_first: 7
- solitary_seeker: 7
- anchor_of_calm: 4
- long_marriage: 4
- founder_of_lines: 3
- family_tree: 2
- iron_constitution: 1
- steady_anchor: 1

## 5. Determinism re-check

PASS — second pass at seed_base 1236 produced identical metrics across all 20 lives on all 8 compared fields.

## 6. Suggested data-only tweaks

- ribbon `brief_comet` (Brief Comet) earned by zero lives — either tighten the criteria in `data/legacy_ribbons.yaml` to match engine reality, or add the missing engine pathway (event tag, career milestone) so the ribbon becomes reachable.
- ribbon `marathon_run` (The Marathon) earned by zero lives — either tighten the criteria in `data/legacy_ribbons.yaml` to match engine reality, or add the missing engine pathway (event tag, career milestone) so the ribbon becomes reachable.
- ribbon `cut_short` (Cut Short) earned by zero lives — either tighten the criteria in `data/legacy_ribbons.yaml` to match engine reality, or add the missing engine pathway (event tag, career milestone) so the ribbon becomes reachable.

---

Reproduce: `aetherweave audit --seed-base 1236` (or `python -m scripts.auditor --seed-base 1236`).