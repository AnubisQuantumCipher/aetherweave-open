# Linux M0 integration review

**Hold for proof and independent review.** This is an isolated change to [v0.11.0 at e0be2d2](https://github.com/AnubisQuantumCipher/aetherweave-open/tree/e0be2d2bc6f14a7464bb76febe8cf679d5859715). It changes no published version or persistent schema. There are two separate build profiles.

* **python-v1** ships in this source tree, its Python wheel and the Pyodide Worker. All use the common Python transition policy. There is no Ada execution claim for these builds.
* **linux-m0-v1** is generated only by `kernel/stage_linux.py` into a new directory. The profile requires a specific digest-bound Linux executable. The executable supplies the accepted scalar successor. Python checks that response against the exact expected tuple and retains authority over domain rules. A missing or wrong executable, timeout, nonzero exit, malformed or disagreeing result, or stderr refuses the write. No operational fallback switch exists. Staging alone does not certify a build. Use the staged tree directly, never package it as a wheel or Worker.

## Review from a clean checkout

Use Linux x86_64, Python 3.12, the locked development and Sites dependencies, Node 24 and a temporary data root. Start in the unpacked source. These commands build and test only synthetic data. Leave any production database or key configuration out of the environment.

```sh
export HOME="$(mktemp -d)"
export XDG_DATA_HOME="$HOME/data"
unset AETHERWEAVE_ALPHA_DB AETHERWEAVE_LLM AETHERWEAVE_STORYTELLER
uv sync --locked --extra sites --extra viz
export PATH="$PWD/.venv/bin:$PATH"
export PYTHONPATH="$PWD/src:$PWD"
python -m pytest -q
python -m pytest -q tests/property/test_coherence_invariants.py
python -m scripts.sim_harness --lives 5 --seed 123 --strategies family,career,balanced
bash kernel/ci_linux.sh
```

The last command fetches three public release archives to a temporary directory, checks every digest in `evidence/toolchain-pins.txt` before extraction and calls `verify_linux.sh`. Inspect the pins against the [compiler](https://github.com/alire-project/GNAT-FSF-builds/releases/tag/gnat-15.1.0-2), [prover](https://github.com/alire-project/GNAT-FSF-builds/releases/tag/gnatprove-15.1.0-1) and [builder](https://github.com/alire-project/GNAT-FSF-builds/releases/tag/gprbuild-25.0.0-1) releases. The tested archive versions are GNAT 15.1.0-2, GNATprove 15.1.0-1 and GPRbuild 25.0.0-1. The prover itself prints FSF 15.0 with Why3 1.7.1+git. The [Alire crate notes](https://alire.ada.dev/crates/gnatprove) explain why FSF tools can differ from Pro documentation. A PATH containing these three already verified bin directories is sufficient for the offline command `sh kernel/verify_linux.sh`. This review used the previously checksum-verified tools directly. The new download script and GitHub job were syntax checked only. No hosted CI run was requested.

The strict command runs `prove.sh` before integration. GNATprove must produce a complete successful report for `authority.adb` with run-time safety and functional contracts discharged. Inspect the unit, warning, justified, unproved and assumption counts. Never count an empty report, a flow-only summary or a failed invocation as functional success. The [command-line reference](https://docs.adacore.com/spark2014-docs/html/ug/en/appendix/command_line_invocation.html) distinguishes analysis modes. Check the pinned binary's help first. On this host the official full invocation stopped at the Why3 Unix socket. No documented option in the installed help removed the IPC dependency. Reducing parallelism, suppressing checks or treating cached reports as proof would not resolve that requirement. Use an authorized runner with normal local IPC. Keep the gate red until it succeeds.

For isolated diagnostics only, these commands reproduce the independent tests even when full proof is unavailable. They never approve a release.

```sh
gprbuild -p -P kernel/authority_kernel.gpr
gnatprove -P kernel/authority_kernel.gpr -u authority.adb --mode=flow --checks-as-errors=on --warnings=error --report=all
python kernel/tests/check_model.py
python kernel/tests/test_differential.py
python kernel/tests/test_successors.py
work=$(mktemp -d)
python kernel/stage_linux.py "$work/linux"
python kernel/tests/test_engine_boundary.py "$work/linux"
python kernel/tests/test_authoritative.py "$work/linux"
python kernel/tests/test_local_stdio.py "$PWD" python-v1
python kernel/tests/test_local_stdio.py "$work/linux" linux-m0-v1
```

Run the transport checks in both source roots. Configuration generates fresh throwaway test keys only in the temporary directory. Never use a preconfigured deployment tree.

```sh
for tree in "$PWD" "$work/linux"; do
  (
    set -eu
    cd "$tree"
    export PYTHONPATH="$PWD/src:$PWD"
    for test in test_stdio test_legacy test_lives test_continuity; do
      python -B "integrations/chatgpt/$test.py"
    done
    node integrations/chatgpt/test_card.mjs
    cd integrations/sites
    keys="$(mktemp -d)/synthetic"
    node configure.mjs appgprj_ci "$keys"
    bash scripts/build.sh
    node scripts/validate-artifact.mjs
    node test-bridge.mjs ../.. "$keys/signing-key.pem"
  ) || exit 1
done
(
  set -eu
  cd integrations/sites/native
  npm ci --ignore-scripts
  python build.py
  for test in test test-ambient test-onboarding test-pilot-limits test-guided-restart test-recovery; do
    node "$test.mjs"
  done
)
```

## Commit and recovery contract

1. **Director and planned years.** Work on a copy. The annual result must advance exactly one year for a living protagonist, retain seed, actor and event history, and satisfy existing validation. The planned-year outer commit runs the gate again after receipt work. A failed Director must be rebuilt from the committed world before a deliberate retry. The in-memory root and publication are distinct from durable storage.
2. **Local CLI, TUI and registered MCP writes.** The file sink takes its existing OS lock, checks the original byte-digest token, validates the serialized candidate, checks the successor, then performs the existing atomic file write. A local MCP plan or heir still requires explicit confirmation and the canonical revision digest. A new heir gets an independent file. Multiple unsaved TUI years carry an in-memory checked span. The native profile additionally binds approval to an exact serialized payload. These private Python fields never enter saves. An unchanged old save retains its original bytes. Preserve existing stale/lock and uncertain-durability errors. Reload from disk before any retry.
3. **Private MCP, memory, SQLite, headless Pyodide and signed runner.** `integrations/chatgpt/decisions.py` owns the ten decision implementations, including the internal host-clock operation. It checks the offered stage, actor, previous history, paused lives, legacy and offer linkage, expected successor, final serialized model and card. Memory, the headless context and SQLite consume a matching before/after permit. SQLite still uses its transaction. `start_life` on a populated session returns the current card. New and resumed lives switch archive entries and disable their clocks. A restored checkpoint is admission of fictional state, never evidence of original gameplay.
4. **Hosted storage.** Browser actions and authenticated tool calls share the Worker. It checks the saved digest and card, reserves at most one pending request at a base, reuses identical pending work and uses fresh job identities after cancellation. The D1 batch couples the player change to the exact pending job and completion receipt. Re-read uncertain outcomes. The signed service retains its signature and owner checks. Its importer and browser restore only insert into eligible empty accounts. Only the native browser path supports export, import and typed erase. Those storage operations keep their separate database predicates and do not simulate a year.
5. **Refusal and recovery.** A typed detached decision refusal can release only its matching pending reservation. Other engine errors or interruptions leave work pending. Read the card. On explicit request use `retry_pending` for the same native job, or `cancel_pending` with job ID, exact base and confirmation. The signed runner can finish a pending job or the owner can cancel it. On that bridge `cancel_pending_import` requires the exact unconsumed ticket and confirmation. An orphaned ticket can be retrieved through the existing preparation action. Completed work cannot be deleted by cancellation. If a race changes the reservation, refresh before offering any action. Quotas and job metadata can change even when the fictional world does not.
6. **Rollback.** This is a disposable build. Keep production binaries, endpoints, databases and saves unchanged. Discard the isolated tree to roll back tests. For any future deployment, stop writers first, preserve exact bytes and outstanding reservations, reconcile completion receipts and verify recovery on copies. Never silently downgrade a native-required world to Python. A cross-version profile/epoch policy must precede mixed-client rollout.

## Kernel scope

`src/authority.ads` specifies the scalar contracts with bounded integer subtypes, explicit data dependencies, case splits and termination. The body uses no heap allocation, recursion, unbounded loops, unchecked conversions or proof assumptions. The CLI parser, process spawning, Python adapter, database and compiler are outside the SPARK proof boundary.

| Operation | Accepted output |
| --- | --- |
| Start | Exactly (0,0,0) becomes (2000,1) |
| Annual | Year 1800 through 4999 becomes year + 1 |
| Other active decision | Same year within 1800 through 5000 |
| New or resume | Year 2000 or the selected archived year |
| Session revision | 1 through 999 becomes revision + 1, with 1000 terminal |
| Local tick or hold | Increment or preserve year, with 0 only an ABI sentinel for file revisions |
| Ambient collection | Use whole 14,400-second slots, consume at most four records, advance clock by all elapsed slots, cap skipped count at 4,102,444,800 and refuse cursor overflow past 1,000,000 |
| Transfer model | Positive exact cents, sufficient donor and recipient capacity, both balances in 0 through 10^12, exact sum conserved |

Rejected numeric transitions preserve incoming scalars and rejected transfers preserve both balances. No accepted state is returned on an invalid CLI call. The native profile obtains its year, revision and collection values from the executable. The original receipt predicates and `authority_boundary.py` are test helpers. They do not authorize money changes.

**No money migration.** Legacy finances include binary floats and existing rounding rules. A 50-dollar test and the bounded transfer predicate establish no general cent-exact relationship with those fields. Preserve fractional-cent saves. Before introducing a ledger, specify signed debt and account identity, capacity, sources and sinks, rounding and residual policy, taxes, inheritance splits, rollback and an explicit versioned conversion. Reconcile every component on copies and require player consent for any value change.

## Limits and next experiments

The Python profile preserves legacy low-level file serialization for fixture edits and simple legal year changes. Arbitrary in-process code, old binaries or independent file and SQL writers are outside enforcement. The native executable digest assumes a trusted immutable installation and does not authenticate the calling software. Existing revision-only client requests do not bind an account epoch after erase and recreate. Before rollout, agree on epoch tokens and reject stale generations, qualify job cancellation against real D1 failure modes, bind signatures to a deployment profile and measure process costs. The proof does not cover authorization, durable atomicity, narratives or kinship.

The [GNAT LLVM build instructions](https://github.com/AdaCore/gnat-llvm) require an appropriate compiler toolchain. This host has no qualified Ada-to-Wasm compiler, linker or runtime. [Cloudflare Workers](https://developers.cloudflare.com/workers/runtime-apis/webassembly/) requires precompiled modules for instantiation. The present Worker pins Pyodide assets and a static registry. The Linux executable and its subprocess interface cannot run there. No Ada module was fabricated or shipped. Next qualify a separate statically imported module with bounded scalar parameters and outputs, an ABI version, no undeclared imports, audited initialization and traps, no dynamic compilation and a pinned build. Use BigInt for i64 on the JS side. Demand equivalent reference digests, negative vectors, cold-start costs, no-commit on traps or version mismatch, legacy restores and interrupted-job recovery in an isolated Worker before any hosted authority claim.
