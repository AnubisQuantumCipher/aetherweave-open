# Behavioral integrity correction — v0.7.1

The independent review of v0.6.2 (commit `dfbdfd4`) exposed behavioral counterexamples despite green regression tests. The correction is based on v0.7.0; it does not expand the simulation's domain. Evidence below is from synthetic worlds only.

| Finding | Correction | Qualification |
| --- | --- | --- |
| Invalid kinship and dating | Directed parent/child edges, conservative legacy projection, close kin exclusion, explicit actor identity for attributable deeds | Original review: 32 lives, 1,940 annual turns, zero parent-dating events and zero parent/child cycles; focused sibling, half-sibling, ancestry, ambiguity and actor tests |
| Lost continuation state | Persist education and stress tracking, milestone and specialist latches; eliminate cross-world memory cache identity error | Original 20 paired education runs matched; full canonical state and event equivalence tests with JSON reload |
| Partial turn on exception | Stage whole year and validate candidate before publishing/committing; failure invalidates Director; plan pre-interventions also staged | Fault injection left year 2000 and savings 0 unchanged; invalid output/history and failed narration rollback checks |
| Empty recaps | Classify actual major records, identify participant/subject only with recorded evidence, cursor pagination | Zero empty feeds across 32 complete lives; no fabricated legacy milestones |
| Weak choice effects | Direct bounded health and existing-contact interventions; actual selected plan receipts | Same social graph 0/32 paired initial states; same health 1/111 adult comparisons; distinct career records 111/111 |
| Unearned childhood pay | Require occupational eligibility; explicit units, conservative legacy provenance, expenses and debt/savings constraints | Age-five unemployed salary 0. Seed 100 family route ends with zero liquid savings and debt rather than an automatic fortune. Income model remains fictional. |
| Story chapters never progress | Commit grants on both storyteller and ordinary selection, retaining eligibility gates | Seed 5 gains street cred in 2017, connected in 2062, made in 2065 |
| Broken standalone installation | Include canonical game catalogs, CSS, namespaced diagnostics and six entrypoints | Isolated built-wheel installation, real year, Textual render, CLI diagnostics; direct/sdist comparison and CI wheel gate |

The original reproduction program exited zero on the combined candidate. The old 16 native reference checkpoints were first reproduced byte-for-byte from v0.7.0; all 16 checkpoint hashes and 14 cards intentionally changed because the model now records corrected state and trajectories. The old hash/card fixture is retained; a synthetic archived active + paused v0.7.0 checkpoint restores exactly and continues one year on v0.7.1. The 16 new reference cards and hashes match native Worker execution.

## Reproduce

```sh
uv sync --extra mcp --extra viz
uv run python -B tests/behavior_audit.py
uv run pytest
uv run python -B integrations/chatgpt/test_stdio.py
uv run python -B integrations/chatgpt/test_continuity.py
(cd integrations/sites/native && npm ci --ignore-scripts && python3 build.py && node test.mjs && node test-pilot-limits.mjs && node test-onboarding.mjs)
```

## Scope and migration

- Seeds are reproducible within a qualified rules version, not guaranteed to have identical outcomes across versions that intentionally correct faulty rules. Seed 100 no longer guarantees a living heir; a different positive heir fixture must establish real succession, not force a historical trajectory. Existing serialized events, balances and kinship evidence are not silently rewritten. Unknown legacy deeds are not given invented actor attribution.
- The historical native hashes remain an explicit prior-version reference, not a gate requiring the corrected simulator to reproduce known faulty outcomes. The new reference replays do not independently prove simulation correctness; the behavioral controls are separate.
- The paired strategy comparison still often shares death and family outcomes because random streams and other causes are common. Career vs family final savings match only 1/12 in this sweep; health vs family matches 6/12. Economic realism, long-horizon causal agency, external player retention and arbitrary user-authored world validity remain open research and product questions.
- A failed simulation does not commit a partial year or notify subscribers of speculative events. Persistence layers still enforce revision/owner checks; arbitrary malicious Python extensions are not sandboxed. Optional external LLM narration is not claimed deterministic. No whole-system formal verification.
- Public browser admission, direct plugin distribution, cross-account onboarding and directory review are separate deployment gates. No private game data is included.

## Combined local gate

The combined Python suite completed with **1,582 passed**, no failures or skips, one dependency deprecation warning (705.16 seconds). The subsequent read-only actor/participant response additions were independently checked with 37 MCP tests, the real restarted MCP continuity run and the rebuilt native Worker; final exact-source CI remains a publication gate. The 68-year stdio fixture reached a legitimate heir and rejected repeat inheritance. A separate real MCP continuity run restored a sibling's offer across process restart and accepted it once. The strengthened behavioral audit exited successfully. The standalone installed wheel, exact old checkpoint restoration, native Worker, admission/rate limits, browser onboarding and dashboard tests passed.
