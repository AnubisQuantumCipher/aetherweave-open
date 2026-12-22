# Worlds Worth Returning To — v0.9.0

## Design and guarantees

A first fictional year should feel like a decision rather than a wall of menu options. The guide projects up to three eligible choices from the existing year-plan authority. It does not modify event logs, the clock, relationships, or resources. The full list remains accessible with a local disclosure control, and explicit plan selection retains the existing exact-revision acceptance rule. Each year still advances only on a committed player action.

The returning guide shows the most recent measured year and, when available, a relationship lead derived from a known contact who appears as a participant in a recorded event attributed to the protagonist. It never guesses another person's reaction, grants a reward, or creates historical events. Legacy unmeasured history is labeled as such. Ended lives can be reviewed without offering more years. Pending turns and capacity/family decision gates are respected; an uncertain dashboard response offers refresh rather than presenting stale actions.

The underlying simulation laws and persistent save schema are unchanged from v0.8.0. The game remains a fictional life simulator, not a real-world model or psychological prediction.

## Local qualification

- Python guide tests cover first joins across four seeds, bounded unique offered IDs, no read mutation, exact return through JSON reload, source-linked participant memory, legacy unmeasured history and ended lives. Adapter controls additionally cover unresolved inheritance, an offered family favor and the revision ceiling, with no changes to either relationship history or saved state.
- The native WebAssembly engine matches the sixteen previous v0.8.0 reference cards and checkpoint hashes exactly. The same engine rejects invalid and stale decisions, pending competing turns, and cross-player access.
- The real native engine and durable local D1 restart test create a fresh synthetic life, select a named contact, verify the next-year receipt and its exact participant, open the memory without advancing, then close the Worker. A new Worker reads exactly the same card, guide and portable checkpoint. A separate owner remains empty. One additional explicit decision advances precisely another year. No genuine player save is accessed.
- Local MCP stdio exercises the complete initial lifetime, heir handoff and guided commit. The native UI browser-script and simulated MCP host tests verify guided subset, expand without RPC, explicit revision-bound choice, memory read, pending controls and uncertain-response recovery.
- A wheel-only installation independently loads the guide with canonical catalogs, renders the terminal app and executes its installed entry points.

- Real headless Chromium 158.0.8127.0 rendered the genuine local Worker website at a 390px touch-enabled mobile viewport. A fresh random life reached its first guided choices in 4.858 seconds. A second fixed-seed replay took 4.214 seconds to first guide; the final hardened source replay took 4.380 seconds. Both exercised the one-tap start, three recommendations, cancel-without-write, exactly-one-year confirmation, reload and recorded evidence. The fixed-seed replay also checked 320px and 768px widths for horizontal overflow and visible button touch targets (at least 44 CSS pixels). Tests use a loopback-only synthetic identity and no real Site connection. The test browser was downloaded separately; it is not a product dependency.

Synthetic API elapsed times on the qualification computer: 4.290 seconds for start → guide → commit → memory → portable checkpoint; 4.677 seconds for a fresh Worker → identical read → next commit on the final source. These include local infrastructure and cold engine loading, not real human task completion, physical phone rendering, or Internet latency. Timings are observations, not latency guarantees.

Reproduce with `uv run pytest tests/test_guided_session.py`, `node integrations/chatgpt/test_card.mjs`, and from `integrations/sites/native`, `python3 build.py`, `node test.mjs`, `node test-guided-restart.mjs`, `node test-onboarding.mjs` and `node test-pilot-limits.mjs`. The CI workflow includes the restart test. For the optional real browser check, use `node tests/mobile-preview.mjs --synthetic-test-only` in one terminal, then `AETHERWEAVE_TEST_CHROMIUM=/path/to/chromium python tests/mobile_preview_check.py` with Playwright installed in a separate test environment. The preview binds only to loopback, stores disposable synthetic data, refuses external origins, and is never deployed. The test browser is an optional test dependency only; launch in a normal browser sandbox where available.

## Unverified release/pilot boundaries

The browser-script tests alone exercise a simulated DOM; the separate headless Chromium test establishes actual rendering and touch interactions at tested viewport widths, not physical iPhone/Safari compatibility, screen-reader accessibility, or human usability. The test uses the actual local Worker engine under a deliberately synthetic identity, not OpenAI sign-in. No cross-account plugin installation, real independent-player first session, real-player retention, or public-scale operation is claimed. No public access change or private life advancement is part of this milestone.

The [external first-session protocol](first_session_playtest.md) describes the next acceptance gate after explicit owner approval to open a separate shared pilot. All real external evidence remains separate from these deterministic tests.

## Final local release gate

**1,603 Python regression tests passed**, no failures or skips; one existing dependency deprecation warning (679.49 seconds). All ten focused guide and adapter tests pass. Real native Worker, isolated D1 restart, quota, browser-script and MCP host contract checks pass; the real local MCP transport completed a 68-year life, heir handoff and guided continuation, and the separate continuity test recovered a source-linked sibling offer after restart. The isolated installed wheel and real mobile-viewport Chromium check both pass against the final hardened source. Exact-source GitHub CI and live-site verification remain publication gates.
