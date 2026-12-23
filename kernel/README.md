# AetherWeave authority kernel (M1 candidate)

The Python simulation proposes a bounded fictional state transition. An explicitly selected authority profile checks its scalar year/revision/ambient counters, exact financial postings and same-amount two-account transfers. The SPARK package exposes contracts over integer arithmetic and refusal; Python controls eligibility, actor identity, journal replay, state validation and the persistence transaction. None of the latter is established by Ada proof alone.

## Profiles

- `python-v1`: reference arithmetic, portable source/wheel; no Ada calls.
- `linux-m1-v1`: isolated x86-64 Linux stage; the hash-pinned native process executes every authority request. Run `kernel/ci_linux.sh` on a normal Linux host; its strict GNATprove full-contract gate must not be skipped. `python kernel/stage_linux.py /fresh/path` creates a separate staging tree after proof/build. A missing or mismatched binary fails closed.
- `wasm-m1-v1`: mandatory static compiled Ada-origin Wasm module in Sites. See [reproducible build](wasm/README.md).

M1 preserves the bounded time and ambient contracts and adds `Post_Money` and `Move_Money`. Domain 0..10^12 cents per stock, one credit or debit at a time, refusal for out-of-range, underflow or overflow. The consumer-credit contract additionally limits each annual new borrowing decision to $12,000, available deficit and the $30,000 consumer ceiling; accrued debt above that ceiling cannot take new borrowing. Accepted internal pair transfers have exact conservation; rejected operations leave both inputs unchanged. Seven scalar exports carry canonical signed-64 decimal strings over the JS boundary; no JS Number is used for authority computations.

The native executable tests are independent integer comparisons; transport probes and fault controls are tested. The whole Python/JS simulation, compiler, database, import provenance and actual hosting availability are not formally proved. Legacy external runner writes remain refused on mandatory hosted profiles. See [M1 report](../reports/financial_authority_v0.13.0.md).
