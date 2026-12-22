# AetherWeave Internal Audit — seed_base 1729

Cohort: 5 strategies x 4 lives x 90-year horizon = 20 total lives.

## Per-strategy means

| strategy | n | lifespan | mean_stress | career_events | rels | HC | events |
|---|---:|---:|---:|---:|---:|---:|---:|
| balanced | 4 | 66.2 | 0.788 | 48.2 | 38.0 | 95.8 | 105.0 |
| career_climber | 4 | 72.5 | 0.863 | 52.8 | 40.0 | 102.0 | 122.2 |
| family_first | 4 | 79.0 | 0.486 | 56.0 | 50.0 | 58.8 | 127.5 |
| hedonist | 4 | 60.2 | 0.657 | 43.2 | 44.5 | 73.3 | 90.8 |
| risk_taker | 4 | 66.5 | 0.876 | 46.0 | 36.2 | 113.5 | 112.5 |

## 1. Degenerate loops (>=3 identical event sequences)

None detected — every strategy's lives diverged enough that no three shared an identical year-by-year event sequence.

## 2. Solved strategy (>20% dominance on lifespan + career + relationships)

None — no single strategy beats the cohort mean by >20% on all three signals simultaneously.

## 3. Death-cause balance

Total deaths in cohort: 20 (alive_at_horizon: 0).

| bucket | count | % of deaths |
|---|---:|---:|
| accident | 1 | 5.0% |
| chronic_disease | 18 | 90.0% |
| old_age | 1 | 5.0% |
| other | 0 | 0.0% |

Distribution is within balance (accident <= 60% of deaths).

## 4. Ribbon distribution

Catalog size: 20 ribbons; lives evaluated: 20.

Earned at least once: 16 / 20.

Unobtainable in this cohort (earned by zero lives):
- `steady_anchor` — The Steady Anchor
- `family_tree` — Family Tree
- `marathon_run` — The Marathon
- `founder_of_lines` — Founder of Lines

Earned-count distribution (sorted, ribbons earned >= 1):
- peak_vigor: 20
- serial_pivoter: 20
- clean_record: 17
- lonely_legend: 13
- quiet_risk_taker: 12
- late_bloomer: 11
- solitary_seeker: 11
- chronic_burden: 10
- crooked_survivor: 8
- freedom_first: 8
- builder_of_things: 7
- long_marriage: 4
- anchor_of_calm: 3
- iron_constitution: 2
- brief_comet: 1
- cut_short: 1

## 5. Determinism re-check

PASS — second pass at seed_base 1729 produced identical metrics across all 20 lives on all 8 compared fields.

## 6. Suggested data-only tweaks

- ribbon `steady_anchor` (The Steady Anchor) earned by zero lives — either tighten the criteria in `data/legacy_ribbons.yaml` to match engine reality, or add the missing engine pathway (event tag, career milestone) so the ribbon becomes reachable.
- ribbon `family_tree` (Family Tree) earned by zero lives — either tighten the criteria in `data/legacy_ribbons.yaml` to match engine reality, or add the missing engine pathway (event tag, career milestone) so the ribbon becomes reachable.
- ribbon `marathon_run` (The Marathon) earned by zero lives — either tighten the criteria in `data/legacy_ribbons.yaml` to match engine reality, or add the missing engine pathway (event tag, career milestone) so the ribbon becomes reachable.
- ribbon `founder_of_lines` (Founder of Lines) earned by zero lives — either tighten the criteria in `data/legacy_ribbons.yaml` to match engine reality, or add the missing engine pathway (event tag, career milestone) so the ribbon becomes reachable.

---

Reproduce: `aetherweave audit --seed-base 1729` (or `python -m scripts.auditor --seed-base 1729`).