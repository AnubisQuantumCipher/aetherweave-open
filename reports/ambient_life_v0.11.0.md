# Ambient life v0.11.0 — qualification record

## Contract
This is optional, bounded catch-up, not continuous background simulation. It records routine journal moments only, not major decisions or annual world evolution. See the native ambient-life guide for opt-in, pause, collection, limits, and portable restore. There is no scheduled task or arbitrary webhook. Dot and regular ChatGPT are the primary conversational path.

## Tested candidate
The exact base source archive SHA-256 was `1ec774cd394783eb24f396b70af14dcf48196eb68b079d6bd798bf50bce1077d`. The ambient overlay archive SHA-256 was `5e92cd9947f821d8341b0d07750b8a31f57564e8a08f04c0213745b13e983e8e`. Both archives passed integrity verification. The source was reconstructed in isolation.

- **TESTED:** Python 3.12, six disjoint file-group shards, 1,687 exact unique collected test cases and 1,687 passing call receipts; zero failures/skips, one warning; six exit codes zero.
- **TESTED:** native runtime rebuilt from pinned files and five suites passed: ambient, native regression, pilot limits, onboarding, guided restart. Ambient tests used actual WebAssembly execution and exercised eight elapsed hours (two events), no-op, replay/stale requests, false clock refusal, unchanged annual world, cross-player isolation, pause, browser transport and exact portable-save restoration.
- **TESTED:** 16 original reference checkpoint replays remained exact in native regression.
- The versioned candidate changes release metadata, documentation and CI; no simulation or transport logic differs from the tested overlay.

- **TESTED:** after the version change, independently rebuilt the pinned native Worker and repeated all five native suites; all exited zero.
- **TESTED:** the v0.11.0 wheel built offline and installed in a disposable venv without source checkout on the import path. Actual Director turn, rendered Textual turn, six entry points, CLI/diagnostics, canonical catalogs/CSS and installed ambient-module import passed. External dependencies were taken from the existing qualified environment, not newly downloaded.

## Limits
Not a proof of all possible behavior, remote availability, installation by another account, voice rendering on every client or commercial superiority. No production database or player save was used. No deployment, GitHub push, access change or release publication was performed in qualification.
