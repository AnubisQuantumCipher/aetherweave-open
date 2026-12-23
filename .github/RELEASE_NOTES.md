# AetherWeave v0.11.0 — While you were away (playtest)

Adds a separate optional journal of everyday moments to the hosted game. Enable for the current life and year, collect on return, or pause. The server alone supplies elapsed time. No automatic aging, promises, relationship status, financial changes or other major decisions; explicit annual choices remain authoritative.

Each four-hour elapsed interval can produce one recorded moment, capped at four per collection and 32 retained. Skipped intervals are not penalized. Duplicate/stale collection is refused or idempotent as applicable. A revision-bound portable export includes the enabled journal, and exact restore preserves it.

Qualification: 1,687 local Python cases passed, all five native test suites passed before and after versioning, and the installed v0.11.0 wheel passed the canonical catalog, CLI, TUI, entrypoint and ambient-module smoke checks. See [qualification and limits](../reports/ambient_life_v0.11.0.md) and the [ambient guide](../integrations/sites/native/AMBIENT-LIFE.md). This remains a playtest; client availability, production deployment, installation by another account, and real-player validation are separate gates.
