# AetherWeave Internal Audit — seed_base 500 (BEFORE balance pass)

Cohort: 5 strategies x 4 lives x 90-year horizon = 20 total lives.

## Per-strategy means

| strategy | n | lifespan | mean_stress | career_events | rels | HC | events |
|---|---:|---:|---:|---:|---:|---:|---:|
| balanced | 4 | 68.5 | 0.817 | 49.0 | 36.2 | 93.9 | 114.0 |
| career_climber | 4 | 68.5 | 0.904 | 50.2 | 47.2 | 95.5 | 117.2 |
| family_first | 4 | 74.5 | 0.475 | 50.2 | 49.8 | 55.1 | 114.0 |
| hedonist | 4 | 70.5 | 0.738 | 53.0 | 40.8 | 75.0 | 110.5 |
| risk_taker | 4 | 74.8 | 0.913 | 54.8 | 41.5 | 120.0 | 118.5 |

## 1. Degenerate loops (>=3 identical event sequences)

None detected — every strategy's lives diverged enough that no three shared an identical year-by-year event sequence.

## 2. Solved strategy (>20% dominance on lifespan + career + relationships)

None — no single strategy beats the cohort mean by >20% on all three signals simultaneously.

## 3. Death-cause balance

Total deaths in cohort: 20 (alive_at_horizon: 0).

| bucket | count | % of deaths |
|---|---:|---:|
| accident | 0 | 0.0% |
| chronic_disease | 19 | 95.0% |
| old_age | 1 | 5.0% |
| other | 0 | 0.0% |

Distribution is within balance (accident <= 60% of deaths).

## 4. Ribbon distribution

Catalog size: 20 ribbons; lives evaluated: 20.

Earned at least once: 11 / 20.

Unobtainable in this cohort (earned by zero lives):
- `brief_comet` — Brief Comet
- `family_tree` — Family Tree
- `crooked_survivor` — Crooked Survivor
- `marathon_run` — The Marathon
- `clean_record` — Clean Record
- `cut_short` — Cut Short
- `founder_of_lines` — Founder of Lines
- `freedom_first` — Freedom First
- `anchor_of_calm` — Anchor of Calm

Earned-count distribution (sorted, ribbons earned >= 1):
- peak_vigor: 20
- serial_pivoter: 20
- quiet_risk_taker: 16
- late_bloomer: 13
- lonely_legend: 12
- chronic_burden: 11
- builder_of_things: 8
- long_marriage: 6
- solitary_seeker: 6
- steady_anchor: 2
- iron_constitution: 1

## 5. Determinism re-check

PASS — second pass at seed_base 500 produced identical metrics across all 20 lives on all 8 compared fields.

## 6. Suggested data-only tweaks

- ribbon `brief_comet` (Brief Comet) earned by zero lives — either tighten the criteria in `data/legacy_ribbons.yaml` to match engine reality, or add the missing engine pathway (event tag, career milestone) so the ribbon becomes reachable.
- ribbon `family_tree` (Family Tree) earned by zero lives — either tighten the criteria in `data/legacy_ribbons.yaml` to match engine reality, or add the missing engine pathway (event tag, career milestone) so the ribbon becomes reachable.
- ribbon `crooked_survivor` (Crooked Survivor) earned by zero lives — either tighten the criteria in `data/legacy_ribbons.yaml` to match engine reality, or add the missing engine pathway (event tag, career milestone) so the ribbon becomes reachable.
- ribbon `marathon_run` (The Marathon) earned by zero lives — either tighten the criteria in `data/legacy_ribbons.yaml` to match engine reality, or add the missing engine pathway (event tag, career milestone) so the ribbon becomes reachable.
- ribbon `clean_record` (Clean Record) earned by zero lives — either tighten the criteria in `data/legacy_ribbons.yaml` to match engine reality, or add the missing engine pathway (event tag, career milestone) so the ribbon becomes reachable.
- ribbon `cut_short` (Cut Short) earned by zero lives — either tighten the criteria in `data/legacy_ribbons.yaml` to match engine reality, or add the missing engine pathway (event tag, career milestone) so the ribbon becomes reachable.
- ribbon `founder_of_lines` (Founder of Lines) earned by zero lives — either tighten the criteria in `data/legacy_ribbons.yaml` to match engine reality, or add the missing engine pathway (event tag, career milestone) so the ribbon becomes reachable.
- ribbon `freedom_first` (Freedom First) earned by zero lives — either tighten the criteria in `data/legacy_ribbons.yaml` to match engine reality, or add the missing engine pathway (event tag, career milestone) so the ribbon becomes reachable.
- ribbon `anchor_of_calm` (Anchor of Calm) earned by zero lives — either tighten the criteria in `data/legacy_ribbons.yaml` to match engine reality, or add the missing engine pathway (event tag, career milestone) so the ribbon becomes reachable.

---

Reproduce: `aetherweave audit --seed-base 500` (or `python -m scripts.auditor --seed-base 500`).
