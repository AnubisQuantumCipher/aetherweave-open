# Meaningful Life Paths — v0.8.0

## Player experience

The user sees context-specific choices through the existing year-plan command in the browser and MCP dashboard. The assistant can explain explicit tradeoffs and read the same persisted evidence without making a turn. Only an offered ID at the actual current revision can commit a year.

| Path | Direct rule and limitations |
| --- | --- |
| Higher education | Eligible ages 18–21 for college and 22–25 for graduate study with actual qualifying degree/attendance. Explicit annual choice sets enrollment; missing attendance cannot be fabricated. Intensive study reduces actual earned pay to 70% in that attended year and adds bounded stress. Non-study choice does not guarantee employment. |
| Household budget | Adult free/unemployed/retired path reduces discretionary share of income above essentials from 70% to 30%; debt repayment and savings remain derived from actual resources. Adds 1.5 stress points, no invented income. |
| Healthy routines | Bounded health, vitality, mental stability and stress interventions. Rest remains a separate shorter-stress intervention. No immunity or guaranteed lifespan. |
| Career | Existing eligible career-capital and performance-dependent wage rules; no guaranteed job or promotion. |
| Family or friends | Existing actual contacts rather than self-targeting. Broad focus changes outgoing ties. Targeted plans require a living existing eligible contact and can update that contact's existing reverse trust according to conflict and personality. A recorded NPC memory links to the actual decision event. |
| Skill | Existing explicit bounded skill focus and costs. Earlier skill roles remain available; the plan list cap increases from 20 to 32 with all catalog skill offers still covered. |

All explicit annual decisions carry compact measured before/after metrics on the same canonical decision event. Path receipts are attached only to newly recorded decisions, not backfilled from historical prose. The current-life read shows the six most recent records; ancestry shows up to four separate ancestor records, attributed to their recorded actors. Trust means include counts of living existing inbound contacts; membership changes can affect the mean. The records use compact internal metric keys to limit storage; read responses expand the names. The observed delta includes other independent annual events, rather than asserting a counterfactual causal estimate.

## Matched-seed evaluation

Fixed seeds 0–9, 42 and 100. Compare five actual years beginning at age 25, using separate copies of the exact same seeded world with JSON reload after each turn. The experiment rejects an eligible choice that cannot produce meaningful aggregate differentiation; no forced outcome, scripted promotions, or seeded artificial fortune.

- All 12/12 matched health/career pairs eligible; health has lower stress in 11/12 and greater vitality in 12/12; career has greater capital in 12/12.
- All 12/12 matched budget/family pairs eligible; budget has higher liquid net worth in 12/12.
- All 12/12 matched targeted relationship/rest pairs eligible; targeted contact has higher reciprocal trust in 12/12.
- Four independently matched education branches produce actual bachelor's versus secondary-school outcomes; the college attendance counters differ by four, and JSON reload preserves the decision.
- A real seeded parent life reaches an eligible child: the new protagonist sees only the parent's retained ancestral evidence until making an explicit decision. A selected bond's source-linked memory survives reload.

Run `uv run python -B tests/life_path_audit.py` from the checkout and `uv run pytest tests/test_meaningful_life_paths.py`.

## Assurance and boundaries

The v0.7.1 fail-closed turn staging and actor/kinship/continuity fixes remain required. The old reference fixture is preserved; new measurements intentionally change checkpoint hashes. Both a synthetic v0.7.0 archive and v0.7.1 archive import byte-exactly and continue with correct revision and preserved paused worlds. Historical unmeasured decisions remain unmeasured. No live owner data is included. The model is fictional and incomplete; it does not prove human psychological or macroeconomic realism, arbitrary user-authored world validity, full causal identification, commercial product readiness, outside-player adoption or whole-system formal verification.

Public browser distribution and independent second-account play remain separate access/consent gates. No automatic year advancement.

Use the [first-session playtest protocol](first_session_playtest.md) for the external player acceptance gate when access is specifically authorized.

The exact native Python checkpoint adapter was also exercised for two complete lives (seed 5): the first death at revision 69, five eligible heirs; the second death at revision 109, one eligible heir. The largest checkpoint was 709,959 bytes, below the existing 1,100,000-byte Worker checkpoint cap. Six current and four ancestral measured records remained readable at the second death. This is a bounded two-generation result, not a claim of unlimited hosted storage. Reproduce with `uv run python -B tests/life_path_generation.py`.

## Final local gate

**1,593 Python regression tests passed** (no failures or skips, one dependency deprecation warning; 680.75 seconds). The strengthened prior behavioral audit and new matched-seed audit both exited successfully. A real 68-year MCP life reached a legitimate heir; restart and one-time sibling assistance passed. The native Worker matched all 16 new reference cards and hashes, with nine cards and fifteen checkpoint hashes intentionally changed from the v0.7.1 fixture because receipts/participant evidence are new. Both prior-version portable checkpoints restored and continued, forged/stale/cross-owner checks refused, and browser/dashboard tests passed. The standalone installed wheel rendered the TUI and verified a real path receipt. Exact-source public CI remains the publication gate.
