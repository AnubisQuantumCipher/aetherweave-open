# AGENTS.md — AetherWeave — Word Is Bond

In the development copy, personal_contracts.py projects actor-specific
rights and obligations from confirmed everyday steps. Reuse the exact
preview, full replay and money journal. Validate earlier romantic events
against their own journey, including closed_journeys. Empty archives must
stay absent on the wire. Run tests/test_word_is_bond.py and the native
test-life-actions.mjs plus recovery, epoch and reference checks.

This guide lets an agent (or human contributor) set up, extend, test, and balance AetherWeave safely and repeatably. The architecture is anchored by the **SSOT contract** (structured state is the single source of truth) — every extension must respect it.

**Core ethos**: Player-owned portable state, local and hosted paths, assurance-oriented engineering, fail-closed where appropriate, correctness over convenience, no fabrication, grounding (every claim backed by actual run output or model), emergent storytelling that feels alive without scripts. Cross-platform Python rules and tested hosted runtime. Reproducible seeds for tested rulesets; no whole-system proof. "Good" and "bad" emerge from player reflection.

**Permanent invariants that apply here**:
- Every work-class timeout is 3600 seconds (harness runs, long exports, sim batches). Exempt: short polls, heartbeats, signal escalation.
- Investigate broken code using reproducible failure evidence. Make the smallest scoped correction, rerun affected and independent acceptance tests, and record unresolved proof/deployment gates. No particular model or external tool is necessary to establish correctness.
- Every audit/report is grounded — no fabricated stories or stats.
- No weaponization paths in this project (life sim); if any offensive content ever appears, it is out of scope.

---

## 0) Project structure (core and playtest paths)

```
src/aetherweave/
  models/                  Pydantic v2 strict models
    state.py               Character, WorldState, HealthState, CareerState,
                           Event (with origin + cause_id), TraitVector,
                           ReputationVector, autoplay fields
    family.py              FamilyTree, multi-generation parentage
  simulation/
    engine.py              Director — LifeContext gate, agent fan-out,
                           allowed_event_categories filter, death-path
                           occupation clear
    life_context.py        SSOT spine — derive_life_context(world):
                           6-tier status priority (deceased > incarcerated
                           > hospitalized > retired > unemployed > free),
                           allowed categories, suppressed agents
    events.py              EventCurator + catalog loader
    action_classifier.py   Author-mode classifier (282 patterns across
                           10 domains), magnitude parser, prose
                           overrides, hard clamps
    llm_classifier.py      LLM fallback for author-mode prose with no
                           pattern match
    magnitude.py           Parses "$500K", "ten years", "a decade",
                           "life sentence"
    autoplay.py            compute_pending_years, apply_pending,
                           enable_autoplay, disable_autoplay
    classifier_patterns/   10 domain modules
      dark_crime.py        Heist, fraud, arson, blackmail, drug trade
      career_path.py       Startup, partner, Nobel, fired
      civic_politics.py    Ran for office, won senate, scandal
      mafia_organised.py   Made man, capo, RICO, witness protection
      cult_religious.py    Founded cult, mass apostasy, ordination
      relationships_adult.py Affair, polycule, divorce, custody
      identity_body.py     Gender transition, plastic surgery, mods
      paranormal_mythic.py Cursed, possessed, exorcism, voodoo
      mental_chronic_health.py Psychotic break, MS, addiction recovery
      lifestyle_extreme.py Hermit, circus, space, Everest
    rules/
      mortality.py         Gompertz-Makeham with lifestyle hazard
      finance_growth.py    5%/yr above $100K floor + 30% asset
                           forfeiture on caught crimes (robbery, fraud,
                           embezzlement, drug_kingpin, cartel, human_trafficking)
      skills.py            tick_skill_exponential
      career.py, health.py Pure deterministic rules
  agents/
    base.py                LifeAgent protocol
    coherence_agent.py     Pure LifeContext projection (incarceration
                           narration, force-zero income, clear occupation)
    achievement_notifier_agent.py
                           Idempotent on persisted earned_ribbons set
    narrative_weaver.py    Templates + canonical_summary(world) for SSOT
    44 registered specialists (simulation.engine.default_agents()):
                           biology, career, social, family, world,
                           event_curator, memory, consequence, coherence,
                           achievement_notifier, education, skill_ladder,
                           aspirations, mentor, children_growth, stress,
                           therapy, grief, funeral, health_screening,
                           substance, dating, wedding, religion,
                           cultural_event, pets, volunteer, finances,
                           crime, travel, hobbies, pandemic,
                           npc_background, emotion, coping_cascade,
                           secrets, habituation, inner_voice, clock,
                           fog_of_self, npc_cognition, career_catalog,
                           fame, news
                           (narrative_weaver and legacy are real agents
                           but run outside the per-year tick: the weaver
                           composes prose for the Director, legacy
                           evaluates ribbons at death)

  Newer subsystems (all SSOT-backed, deterministic, invariant-tested):
    emotion                7-axis Plutchik mood vector; tints agent rolls + prose
    stress + coping_cascade trait-congruence stress -> mental break -> coping
                           traits with real finance/relationship costs + recovery
    secrets                CK3 kompromat: uncaught crimes -> buried secrets NPCs
                           discover -> blackmail or expose -> incarceration
    npc_background          the world ages/marries/has kids/dies around you
    habituation            deeds ledger (what you DID, never decays) — LLtQ
    inner_voice            the council in your head: traits/mood/coping/bloodline/
                           ghosts argue in the prose each year (Disco Elysium)
    qualities/storylets    Quality-Based Narrative engine (Fallen London) — events
                           gate + grant named qualities, unlocking multi-year arcs
    clock                  visible ticking countdowns (Citizen Sleeper) — a dread
                           layer; biology still owns the consequence
    pre-simulated history  named historical figures + 3-gen ancestry shaping you
    checksummed tombstone  integrity diagnostic, not authenticated death proof
    Total Recall           recall_memory MCP tool over the Stanford-inspired ranked memory
                           store — the LLM-player reaches back across decades
    fog_of_self            self-image diverges from the truth ledgers under denial
                           — skipped therapy, rosy recall, muted alarm voices
    npc_cognition          each NPC's biased MODEL of you (their "read") — theory
                           of mind that can be wrong; drives expose-vs-blackmail,
                           gossip-spread reputation, self-presentation combo
  llm/
    client.py              NullLLM primary, lazy OpenAI-compat for
                           Ollama / LM Studio / xAI Grok
    intent.py              NL → strict ActionIntent Pydantic
  persistence/
    store.py               Per-life snapshot directory, stable POSIX flock, exact
                           snapshot hash comparison, unique temporary file,
                           fsync and atomic replacement; corrupt reads fail
  ui/                      Textual TUI
    app.py                 Reads earned_ribbons from persisted state
    screens/{decision,postmortem,godview}.py
  exporters/
    memoir.py              Markdown
    viz.py                 matplotlib (gated on `viz` extra)
  procedural/              Names + procedural generators
  mcp_server.py            Local stdio MCP (34 registered tools), inspect list;
                           canonical reads, offered year plans, explicit
                           commit and structured event provenance
data/
  event_catalog.yaml       68 events
  legacy_ribbons.yaml      70 ribbons
  challenges.yaml          7 starts
  skills_catalog.yaml      Catalog-driven skill seeding
  cultural_events.yaml     Cultural moments
tests/
  property/test_coherence_invariants.py
                           11 invariants × 6 seeds = 66 cases
  unit/, integration/, sim/, mcp/, autoplay/ — see dated qualification report for test totals
scripts/
  sim_harness.py           5 strategy bots (family_first, career_climber,
                           risk_taker, hedonist, balanced)
  auditor.py               20-life 4×5 strategy sweep
```

**Never** put implementation logic in tests or scripts that should live in src. Keep rules pure.

---

## 1) The SSOT contract (sacred)

Structured state is the single source of truth. Every narrator, every agent, every prose surface speaks from the same world.

**Rules every extension must follow**:

1. **LifeContext is the gate.** Read it from `getattr(world, "_life_context", None)` in the Director's tick. Authorize side effects before modifying state; do not rely on post-mutation event filtering. Honor `allowed_event_categories` and `suppressed_agents` before proposing the candidate change. Invalid emissions abort the detached turn.

2. **Every Event needs an `origin=` kwarg.** Use `agent:<name>` for specialist agents, `rule:<name>` for simulation rules, `authored` for author-mode mutations, `rule:curator` for the event catalog. Invariant 7 enforces zero `legacy` origins.

3. **No client-side reconciliation.** The MCP client must NEVER be the reconciliation layer. All structured-state mutation happens server-side. `get_canonical` returns the canonical prose every client sees.

4. **Refuse to generate contradictions.** A career generator with no career to report must stay silent — don't demote, don't fabricate. The pre-mutation LifeContext gate and staged transition validation are the proper controls.

5. **Achievements are idempotent on persisted state.** Read `prot.earned_ribbons`, not transient agent instance state. A ribbon ID in that set is the contract.

6. **Finance honesty.** Passive growth uses `apply_passive_growth(finances, growth_factor=ctx.investment_growth_factor)`. Caught crimes use `apply_asset_forfeiture(finances, kind)`. Income-must-be-zero (`ctx.income_must_be_zero`) is non-negotiable during incarceration.

7. **Concurrency.** Long-running operations use `try_lifelock(life_id)` — non-blocking, returns None on contention. Don't hold the lock across an LLM call.

8. **Property invariants are mandatory.** Any new SSOT-affecting feature ships with at least one invariant in `tests/property/test_coherence_invariants.py`.

---

## 2) Prereqs & Dev Environment

```bash
# macOS / Apple Silicon (primary)
xcode-select --install 2>/dev/null || true
# Python 3.11+ (uv manages it)
command -v uv >/dev/null || { echo "Install uv (https://github.com/astral-sh/uv)"; exit 1; }

cd /path/to/aetherweave
uv sync
uv run aetherweave --help

# Optional LLM (Ollama recommended for sovereignty)
# brew install ollama
# ollama serve & ollama pull llama3.2
# Then export AETHERWEAVE_LLM=http://127.0.0.1:11434/v1

# For viz exports (post-death charts/tree)
uv sync --extra viz

# For MCP server (Claude iOS / Grok mobile / desktop)
uv sync --extra mcp
```

User data lives in `~/Library/Application Support/AetherWeave/` (or platformdirs equivalent). Never pollute `$HOME` directly.

**Reproducible**: `uv.lock` + exact pins in `pyproject.toml`.

---

## 3) Running & Testing

```bash
# Basic
uv run aetherweave --help
uv run aetherweave sim --lives 5 --years 70 --seed 1729

# Interactive TUI
uv run aetherweave new --seed 42
uv run aetherweave list
uv run aetherweave play <id>

# Full verification (run before claiming any feature done)
uv run pytest -q                                       # current regression suite
uv run pytest tests/property/test_coherence_invariants.py -v   # 66 SSOT cases
uv run python -m scripts.sim_harness --lives 10 --seed 123 --strategies family,balanced,risk

# Determinism check (core rules)
# Same seed + same ActionIntent sequence → bit-identical core WorldState
# (LLM text ignored for equality).

# MCP smoke
uv run aetherweave-mcp --transport stdio --self-test

# Run dedicated MCP tests against disposable fixtures, not live saves.
uv run pytest tests/mcp/ -q
```

**Phase gates**:
- Every new feature: harness + manual full life + determinism + tests green + at least one property invariant.
- Author-mode pattern additions: at least one canonical test case + magnitude case + caught/uncaught case.
- No fabrication. Every "surprising arc" claim in a report must be traceable to a concrete seed + choices + log.

---

## 4) Adding / Extending

### New Agent

1. Implement in `src/aetherweave/agents/<name>.py` (or `<name>_agent.py`).
2. Inherit `AgentBase` (from `agents/base.py`).
3. Implement `tick(world, year, rng_factory) -> list[Event]`. Every returned Event must carry `origin="agent:<name>"`.
4. Read `getattr(world, "_life_context", None)` and honor `allowed_event_categories` + `suppressed_agents`.
5. Register in module-level `default_agents()` in `simulation/engine.py`.
6. Add unit tests + at least one integration test exercising the agent across a 30-year run.
7. If the agent emits events whose category should be allowed during incarceration, document it in `life_context.py::derive_life_context`.

**Example contract**: Biology & Health Agent
- Inputs: `HealthState`, `age`, `traits`, `lifestyle_flags`, `wealth_access`, `rng`.
- Outputs: updated health, new/resolved conditions, genetic payloads, events with `origin="agent:biology"`.
- LLM: none (pure probabilistic + curves).
- Must be fast and side-effect-free except via returned deltas.

### New Author-Mode Pattern Domain

1. Add a module under `src/aetherweave/simulation/classifier_patterns/<domain>.py`.
2. Each pattern returns a `ClassifiedAction` with `severity`, `karma_delta`, `mutations`, `ripple_horizon`, `confidence`, `ambiguity_hint`.
3. Hard clamp `karma_delta ∈ [-30, +20]`, `severity ≤ MAJOR`.
4. Register in `simulation/action_classifier.py`'s domain list.
5. Add at least one test case per pattern (canonical phrase + magnitude case + edge case).
6. If the pattern can produce a sentenced crime, route through `_add_crime_record(force_caught, force_sentence_years)` so the coherence agent picks it up.

### New Event / Catalog Entry

1. Add to `data/event_catalog.yaml`.
2. Context filters (age bracket, wealth, risk_tolerance, recent records, location).
3. Base impacts + `ripple_horizon`.
4. Catalog events are emitted with `origin="rule:curator"` by `EventCurator._render` — no per-entry origin needed.

### New Legacy Ribbon

1. Add to `data/legacy_ribbons.yaml` (thresholds + combinations on final vectors: family_success, professional_impact, fulfillment, social_web, stories).
2. `LegacyAgent` evaluates against final state + per-year log. Unknown criteria fail closed.
3. The `AchievementNotifier` will mirror unlocked ribbon IDs into `prot.earned_ribbons` and emit an event with `origin="agent:achievement_notifier"`. Idempotency is automatic.

### New Challenge Mode

- Data-driven swap of tables (`data/challenges.yaml`).
- Different trait baselines, era weights, career sectors.

### New MCP Tool

1. Add a `@mcp.tool()` function in `src/aetherweave/mcp_server.py`.
2. Use `_load_or_raise(life_id)` to load + validate.
3. Mutate the world, then `_save_or_raise(world, life_id=life_id)`.
4. Return a dict (FastMCP wraps it). If you return events, serialize through `_serialize_event` so `origin` + `cause_id` flow through.
5. Use the supported transactional local writer; compare exact source snapshot under the stable lock and report stale or corrupt data. Never delete the lock guard.
6. Add to the README tool surface section.

### UI Extension

- New widget in `ui/widgets/`.
- New screen in `ui/screens/`.
- Theme in `ui/theme.css` (keep the dark mythic palette; category colors: teal positive, crimson loss, amber opportunity, lavender psych/memory).
- All live updates via Textual reactivity or workers (never block the main loop for LLM or long sim).

---

## 5) Simulation Rules & Determinism (Sacred)

- Core rules (`simulation/rules/*` + engine) are **pure** and **seeded**.
- RNG: category-isolated streams in `utils/rng.py`. Deterministic strategy seeds via `crc32`.
- Snapshot RNG state on save for exact replay of core (LLM layer is the only source of non-determinism — document it clearly).
- Consequence + Ripple is the heart of "nuanced" — short/med/long trackers + reputation vectors (legal, social, professional, fulfillment, criminal_record) that bias future rolls and never fully disappear.
- Health compounds (stress/trauma as accumulators, not one-off).
- Family/legacy: parenting investment has realistic multi-gen effects; inheritance carries state + bias (configurable carry-forward, default 0.5).
- No "win" state — only stories and vectors.

**Property tests** (hypothesis) are mandatory for any math that can go negative, overflow, or violate invariants (vitality ≥ 0, graph consistency, ripple application monotonicity where expected, sentence-ledger consistency, growth-factor=0 produces no growth, etc.).

---

## 6) LLM Layer (Optional, Sovereign, Defensive)

- Primary path: **NullLLM** (rules + excellent templates). Many compelling lives exist without any LLM.
- Local-first: OpenAI-compat to Ollama / LM Studio / llama.cpp.
- Optional: xAI / Grok (direct or compat).
- Lazy init (never at import time).
- Budget + timeout + fallbacks (per-life call cap, clear "LLM unavailable, using rules" banner).
- Structured output via Pydantic models (ActionIntent, ClassifiedAction) + robust parsing fallback.
- Context: Director + MemoryAgent supply compressed relevant history (never dump entire life).
- LLM output is not canonical event truth; optional importance/reflection text and legacy classifier behavior require explicit scope and separate assurance. The legacy author-mode classifier path has hard clamps (`karma ∈ [-30, +20]`, `severity ≤ MAJOR`) + server-side reconciliation.

**Apple Silicon**: User runs Ollama with MLX backend if desired. Document external tuning but do not auto-apply.

---

## 7) Testing & Verification Discipline (Non-Negotiable)

- **Unit**: models, every pure rule function.
- **Integration**: `engine.run_years(n, seed, actions)` with assertions on ranges, consistency, death conditions, log completeness.
- **Property** (`tests/property/`): SSOT invariants × seed matrix. The 11 invariants are the contract:
  1. Incarcerated status silences freedom-coded agents
  2. Deceased emits zero events
  3. `earned_ribbons` is unique
  4. Prose faithfulness — structured state matches narration
  5. `investment_growth_factor=0` produces no growth
  6. Sentence ledger ticks consistently
  7. Every event has a non-`legacy` origin
  8. Same seed → bit-identical event-log
  9. Age/clock coherence — +1 year per tick, events stamped with their tick's year, age in human range
  10. Lineage pointer integrity — graph edges + FamilyTree pointers resolve, parents/children inverse-consistent
  11. Death-state gating — fatal tick stamps death_year, derives `deceased`, clears occupation, zeroes income

  Invariants 9–11 are regression-derived from observed bug classes. When
  a new bug class surfaces in a live session, it becomes invariant N+1 —
  the contract grows from evidence, not design intent.
- **Harness** (`scripts/sim_harness.py`): 5 strategy bots, CSV + outliers + balance report.
- **Determinism**: same ruleset, seed and action sequence under the deterministic rules path; verify exact state, not optional model-generated prose or untested configurations.
- **UI**: Textual pilot / snapshot where stable.
- **MCP**: `tests/mcp/` exercises every tool through the FastMCP harness.
- **Legacy autoplay**: retain compatibility and refusal regressions; the installed automatic ticker must not advance the world.
- **Auditor**: After every major feature, run `aetherweave audit --seed N` and inspect the descriptive balance report. A ribbon evaluation failure aborts; absence from a finite cohort is not impossibility. Use reachable witnesses and targeted near-miss fixtures. Do not equate an accident-share threshold or eight-field comparison with realism or a proof.
- **Grounding**: No "this life was surprisingly poignant because..." in reports unless the exact year logs, deltas, and choices are attached or reproducible.

**Slow tests** are marked and deselectable.

---

## 8) Persistence & Memory

New worlds use schema/ruleset version 2. Explicit historical replay selects
`create_initial_world(..., ruleset_version=1)`. The supported hosted/private
MCP next-year commit upgrades only its staged copy, preserving prior and
paused records. Local terminal explicit steps/offered choices upgrade on
commit; its separate human-selected five-year control is not Dot authority.
Free prose must not substitute for an offered action.
Local persistence uses stable POSIX flock and exact snapshot compare, unique
temporary file, fsync and atomic replace. Never unlink the guard; a lock
protects known writers only, so no claims for network filesystems, Windows or
concurrent old-version writers. Authoritative save listing reads the world
directory; legacy manifest does not decide which worlds exist. Corrupt
snapshots raise an explicit error.


- Atomic per-life snapshots are authoritative. A legacy manifest is compatibility data, not a reliable index.
- Contention or changed source snapshots must produce explicit refusal rather than overwrite.
- Hierarchical memory: short (prompt-sized context), episodic (full log), semantic (tags + recency).
- MemoryAgent reflection synthesis filters out the `"reflection"` tag to avoid recursive blowup.
- Schema version + migration (simple).
- Exports: plain `.md` (memoir with chapters from weaver), `.json` (full state), optional PNGs (matplotlib).
- Do not persist raw model request context unnecessarily. Optional generated reflection text and rated salience can be stored in the memory stream; distinguish these from canonical evidence and never claim providers or hosts retain nothing.

User data dir: `~/Library/Application Support/AetherWeave/` (macOS) or platformdirs equivalent.

---

## 9) UI / Textual (Premium Feel)

- Dark cinematic theme (deep indigo bg, gold accents, category colors: teal positive, crimson loss, amber opportunity, lavender psych/memory).
- Reactive + workers (LLM and background sim ticks never block).
- Keyboard primary, mouse friendly.
- Custom actions always available — they route through the same `author_event` classifier as the MCP tool, so TUI play and MCP play are equivalent.
- Postmortem is a first-class beautiful experience (vital arc + chapters + ribbons + reflection + lineage tree + memoir affection bands).
- Widgets are small, focused, reusable.
- `app.py` reads `self.world.protagonist().earned_ribbons` from persisted state, not transient agent attrs.

---

## 10) MCP server

- Distinguish the full local stdio MCP, private SQLite MCP playtest and hosted Native Sites plugin. Read each actual registration list; don't use obsolete remote or multi-user assumptions.
- Canonical reads are read-only and should not tick the simulation. Offer exact current plans, require explicit player authorization and current revision, and commit only the selected plan once. For succession use the confirmed current-revision offered heir tool; preserve the deceased source and refuse duplicate continuation.
- Do not invoke free-prose mutation, fast-forward or autoplay as a substitute for explicit user-approved play.
- Every reported fact derives from a committed save. Relationship interpretations and optional model-generated reflections are not canonical event facts.
- The private playtest and native plugin guides document the voice-first, recap and journal surfaces. Portable save checksums detect accidental corruption, not authenticity. No live owner's save belongs in a release or test fixture.
- Do not expose unsupported legacy HTTP, OAuth or automatic launchd routes. Use the supported owner-authenticated hosted path for remote play.

---

## 11) Balance, Emergence & Fun

- Preserve "one more year" addiction.
- Every strength creates a vulnerability (high risk_tolerance → spectacular wins *and* records that haunt).
- Family investment yields realistic long-term compounding — but is not the only meaningful path.
- Harness + Auditor catch "solved" strategies or degenerate loops.
- Wild, humorous, tragic, redemptive paths must all be reachable and coherent.
- Author mode is the "do whatever you want, with consequences" surface. Good karma compounds; bad karma forfeits assets, locks income, and seeds long-horizon ripples.

---

## 12) Git, Commits, Releases

- Small, focused commits. `fix(ssot): close 6 verification defects from SSOT rebuild`, `feat(author-mode): 10x deeper content — 282 patterns across 10 BitLife-grade domains`.
- Tag releases.
- After each phase: update runnable instructions in README, invite user test, run full verification.
- Never large "kitchen sink" commits.

---

## 13) Common Pitfalls to Avoid

- Letting the MCP client (Grok, Claude) be the reconciliation layer. **Server side only.**
- Letting the LLM affect core stat truth outside the author-mode classifier path (which has hard clamps).
- Emitting an Event without `origin=`. Invariant 7 will catch you.
- Reading transient agent instance state (`agent._notified`, `agent._cache`) from the UI or another agent. Read persisted structured state instead.
- Silent fallbacks that hide problems.
- Non-atomic writes or global mutable state.
- Holding `try_lifelock` across an LLM call.
- Changing a world on a read, paused save, or unapproved advancement.
- Over-scripting events instead of letting graph + ripples + character traits generate them.
- Claiming "surprising story" without the seed + choices + logs to reproduce it.

---

## 14) Quick "Everything" Bootstrap for a New Clone

```bash
git clone https://github.com/AnubisQuantumCipher/aetherweave-open.git
cd aetherweave-open
uv sync --extra mcp --extra viz --extra web
uv run pytest -q                                            # current regression suite
uv run aetherweave new --seed 42 --name "First Life"
uv run aetherweave play <id>                                 # play TUI
# Run a local stdio self-test (not HTTP or a tunnel):
uv run aetherweave-mcp --transport stdio --self-test
```

---

## 15) When in Doubt

- Re-read the SSOT contract (§1).
- Run the harness and look at real output.
- Add a property invariant.
- Make the rules path stronger before adding more LLM.
- Prefer small composable pure functions.
- Ground every claim.

This is a living document. Update it when you add agents, change contracts, or learn new balance lessons.

The math (rules) is the authority. Structured state is the truth. The stories emerge. The player reflects.

Welcome to the Weave.


## Cross-domain review acceptance (v0.16 candidate)

- The simulation is structured Python, not 44 autonomous LLM agents. The
  verified Ada/SPARK scalar and exact-cent authority has a narrowly scoped
  proof boundary. Identity, consent, lifecycle, histories and storage remain
  application-level contracts and adversarial tests.
- Introduce no action without a classified authority transition, revision
  guard, current-life identity, causal receipts, persistence validation,
  and actual entrypoint tests. A successful partial test cannot authorize
  the release of a different commit.
- A player's account or explicit tool parameters do not cryptographically
  attest their human presence. The optional strict MCP policy separates
  read-only tool access from browser review without claiming human proof.
- Independent fictional goals have bounded activation and initiative history.
  Goal status is evidence, not permission to invent a character's feelings.
  Cross-domain lifecycle checks prevent an annual death from retaining open
  promises, ambitions, employment or unsupported relationship states.
- Raw hosted capacity is finite. Do not delete previous histories, increase
  limits without qualification, or fabricate an heir to meet a target.
  Offline archives and explicit new-incarnation revision renewal are
  separately documented; they are not storage-backed live compaction.
- Before public release run the exact master qualification, including
  dependency, wheel install, native bridge, full regression and mandatory
  proof gates; the release-admission workflow mechanically refuses missing,
  stale or mismatched receipts. Keep local, hosted and human acceptance
  evidence distinct. Do not label demo feedback as measured retention.
