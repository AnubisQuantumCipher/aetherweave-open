# AetherWeave v0.10.1 — Integrity & Authority

Corrective interoperability playtest; not a formal safety certification or a
calibrated model of human life. Base: exact public v0.10.0 commit
`619296816e048ce9257602040e9f664e9b3e667b`, tree
`3d1c900ed658d542f0297b7d825350f336e0e20f`.

The review was independently reproduced against disposable examples and exact
published source. This release deliberately freezes gameplay-domain expansion
to correct the observed failures. No private player checkpoint was used for
qualification. A new run may have different outcomes from v0.10.0.

## Corrective claims and boundaries

| Finding | Corrective measure | Evidence type |
|---|---|---|
| Death recorded before ordinary life events; age drift | Corrected rules apply terminal mortality at the end of the lived year; current occupation and income zeroed, terminal record archived. Only impossible-promise cancellation bookkeeping follows death. Age at death is derived from death year. | Directed synthetic and actual native hosted-engine test |
| Context filtered events after mutations | Check relevant specialist capability and restricted player action before mutation. Preserve earned degree/grief/clock evidence; unexpected forbidden specialist events cause atomic turn refusal rather than hidden effects. Hospitalized existing employee's bounded sick pay is explicit. | Directed hospital, prison, retirement, income and failure injection |
| Mortality/vitality draw correlation | Separate named mortality stream in ruleset 2, retain historical ruleset 1 explicitly. | Directed actual engine draw observation and replay |
| Spouse duplication and dead-child events | Reciprocal known marriage markers; no extra anonymous spouse, dead/ineligible partner refused, no deceased-child milestones. | Directed tests, actual seed 5 and seed 2 lives |
| Phantom estate | Parent death does not fabricate a cash transfer or shadow wealth increase; graph parent IDs used in v2. Existing succession inheritance remains separate. | Directed parent-death and heir checks |
| Read or restart divergence | Corrected default narrative selection uses persisted facts and deterministic calendar selection, not the Director's transient memory of emitted lines. | Full world and annual result equality across interrupted/recreated Directors |
| Concurrent local lock/index loss | POSIX stable guard inode and OS flock; unique staging file, file/directory fsync and atomic rename; exact prior snapshot hash compare-and-swap under lock. Directory of snapshots is authoritative, obsolete manifest is not. | Process competition, stale refusal, crash recovery, failure injection |
| Misleading remote MCP permission and OAuth | Retire legacy HTTP/OAuth/bearer and both automatic/tunneled launchers. Local stdio is trusted single-owner; revision-bound explicit plan and eligible heir actions. | Real wire lifecycle, refused stale/invalid/ambiguous operations |
| Untrusted prose commits | Retire public author/free-prose and automatic multi-year tools; terminal custom input requires an exact offered label or category. Explicit human terminal fast-forward remains separate from the conversational one-year contract. | Directed invalid and explicit valid selection |
| Public HMAC called genuine attestation | Tombstone v2 checks content SHA-256 only, older v1 checksum compatibility explicitly ignores public HMAC. No authorship or proof of actual gameplay. | Positive/negative format and checksum tests |
| Misleading evidence | Actual registry of 44 annual rules specialists; correct catalog counts; evaluator errors fail, no sample observation is not impossibility, observed award witnesses recorded. | Source checks and directed evaluator witnesses |

## Version boundary

The existing `schema_version` distinguishes historical rule version 1 from
corrected version 2. The portable container stays at format version 1. New
worlds use v2. Old checkpoints stay byte-identical on read, restart and
import/export. On the next explicitly selected annual decision, the active
world stages v2 and commits exactly one year only if successful. Prior events
are not recalculated; older serialized events may acquire default/null
fields when the active world is saved again, never invented provenance.
Paused raw checkpoints remain exact on ordinary active-world decisions.
Switching lives can intentionally change the archive.

Explicit `create_initial_world(seed, ruleset_version=1)` is retained for
historical deterministic library replays, not ordinary hosted play. The old
v0.10.0 reference file, original release commit and independently captured
fingerprints are preserved. The v2 reference is distinct and compared
against the actual Pyodide/D1 Worker runtime. A supplied save checksum is
integrity evidence, not proof of creation by the game.

## Qualification evidence

- Exact old source versus v1 candidate: **240 world checkpoint SHA-256
  matches and 236 annual narrative matches**, four independent seeded
  trajectories. The immutable fixture records the release commit/tree.
  Four complete v2 trajectories matched serialized world and complete annual
  result under retained versus recreated Directors, including terminal
  state; replay checks passed under two different Python hash seeds.
- Eight natural v2 lifetimes (seeds 0,1,2,3,5,42,100,999) completed without
  context aborts. A separate 96-fixture, 192-turn directed cohort explicitly
  exercised hospital, prison and retirement contexts; zero unexpected aborts.
- Actual native Miniflare/Pyodide/D1: all sixteen distinct v2 card/checkpoint
  references matched CPython; synthetic multi-owner isolation, forged/stale
  operations, competing turns, relationship receipts, cursor, portable
  restore/erase, old v0.7.0/v0.7.1/v0.10.0 migration and terminal-year closure
  passed. Existing v0.10.0 fixture digest matches the published reference:
  `4f0c643f1e3a9695af11f34af2f9789f494d2aa6df34515f26dc66db19fdd67c`.
- Native cold restart/restore, playthrough continuity, same committed
  browser/MCP result, DOM onboarding/decision contract, actual pilot quota
  D1 checks: passed. Real second-user ChatGPT authentication and physical
  device voice flow are **not** represented by synthetic identity tests.
- Actual private local MCP lifecycle, generational share/restart/one-off
  family callback, signed compatibility bridge, forged/duplicate/stale
  refusal: passed. Standalone installed wheel smoke includes all 15 YAML
  catalogs, terminal stylesheet, actual terminal render, six entry points,
  installed CLI and full local MCP wire selection with 34 registered tools.
- Local regression counts: **1,670 passed** on Python 3.12.16, zero failures or skips.
  Executed as disjoint final partitions: 1,113 unit, 77 integration, 110
  directed/top-level, and 370 property cases (92 + 84 + 91 + 103). One
  Starlette/httpx dependency deprecation warning. The wider suite caught
  and the final run verified an additional regression in the revised
  terminal-death recap filter: it recognizes the v2 record and its recorded
  deceased subject without inventing an actor. The first unsuccessful run
  was not counted as a pass.
- Final installed wheel SHA-256:
  `7357df4b2ae051dd03c91bb6a4bc592cb670cb144e9faa379093397881a9eb77`.
  All 159 package Python module payloads matched the staged source bytes.
  The pinned native engine ZIP SHA-256 is
  `6bc6137663ef9a1e5c958ec53fdbbe9981a55a4c9d94b91beada562ae385bd6f`;
  178 embedded source/catalog files matched the staged source bytes.
  The 445-file source candidate passed AST checks for 358 Python files,
  syntax checks for 16 JavaScript modules, and JSON parsing. Added-line
  privacy-pattern scan was clean; synthetic fixtures contain no private
  player or hosting credentials. No live deployment or GitHub CI has run
  for this candidate; both require separate publication authorization.

## Explicit limits

No claim that every state transition or agent code path is proven. The
ordered rule specialists are ordinary Python, not mutually isolated
capability kernels or independent language models. Explicit client
confirmation is not independent proof the human spoke or clicked. The local
POSIX locking contract applies to cooperating current-version processes on
a local filesystem, not network shares, multi-host concurrent access, Windows
or old writers. A crash after an atomic replacement but before confirmed
durability is reported as uncertain; reload rather than blindly repeat.

The ordinary estate model does not yet calculate a complete legal estate
for every death. Simulated demographics, mortality distribution and financial
balance are game model behavior, not validated actuarial data; sample
absence and a single balance flag establish neither reachability nor
calibration. Optional model prose and generated reflections can be wrong
and are not canonical world events. External plugin submission, actual new
account installation, public adoption, all-device voice usability and paid
service capacity are outside this corrective qualification.

## Reproduction

From a clean source checkout with pinned project dependencies:

```sh
uv sync --locked --extra mcp --extra viz --extra sites
uv run pytest
uv run pytest tests/test_v0100_replay_compatibility.py
PYTHONPATH="$PWD/src" uv run python -B integrations/chatgpt/test_stdio.py
PYTHONPATH="$PWD/src" uv run python -B integrations/chatgpt/test_continuity.py
PYTHONPATH="$PWD/src" uv run python -B integrations/chatgpt/test_lives.py
cd integrations/sites/native
npm ci
python3 build.py
node test.mjs
node test-guided-restart.mjs
node test-onboarding.mjs
node test-pilot-limits.mjs
```

The wheel qualification in CI builds and installs the actual distribution
outside the checkout, then calls `tests/packaging/check_installed_wheel.py`.
Do not replace historical hashes with new expected hashes to conceal drift.

## Cross-interpreter CI witness

The first publication CI run exposed four v1 raw-checkpoint differences on Python 3.11 versus the original Python 3.12 fixture, while narratives matched. The exact v0.10.0 source (commit and tree recorded above) was then replayed on CPython 3.11.18 using locked dependencies independently of the candidate. All 240 world checkpoint bytes and 236 narrative hashes matched the candidate on that interpreter; each of the four CI failing checkpoint hashes matched the original 3.11 engine. The original 3.12 replay also matched its original fixture. Small floating-point differences in original trait and career values occur across Python versions; byte identity is qualified per interpreter, not claimed across interpreters. The independently captured 3.11 fixture and genesis assertion preserve the exact historical replay gate. No simulation code or hosted runtime was changed for this correction.

## Strategy harness integration witness

The second CI run passed both complete Python suites but exposed an integration
boundary: the standalone strategy harness could still request intensive career
actions while a fictional character was hospitalized or incarcerated. The
corrected engine properly refused the year. The harness now makes the explicit
health choice before executing such a restricted turn, counts substitutions in
CSV and aggregates, and does not catch unrelated turn failures. It also reads
the committed protagonist anew after every staged commit rather than retaining
a stale nested snapshot. Directed hospitalization, incarceration, measured
career/health and failure-propagation controls cover these paths. This is a
diagnostic harness fix; the actual simulation and Sites engine are unchanged.
