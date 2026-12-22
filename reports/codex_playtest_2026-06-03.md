# AetherWeave Codex Playtest - 2026-06-03

Operator: Codex with Computer Use requested for interactive TUI probing.

## Scope

- Phase 0: CLI orientation and saved-life census.
- Phase 1: deterministic and balance checks before TUI play.
- Phase 2: two human-style lives with notes on variance, stakes, memory, custom action, pacing, and tug.
- Phase 3: death/continue, god view, and memoir export.
- Phase 4: adversarial seeds, custom action abuse, concurrent play, and disk permission fault.
- Phase 5: verdict.

## Running Notes

Started from a clean git worktree in `/path/to/user/aetherweave`.

### Phase 0 - Orientation

- `uv run aetherweave --version` printed `aetherweave 0.1.0`, while `pyproject.toml` declares `0.2.0`.
- Top-level commands exposed: `new`, `play`, `sim`, `audit`, `list`, `god`, `continue`, `export`.
- All requested subcommands have `--help`.
- `audit` uses `--seed-base`, while `new` and `sim` use `--seed`.
- Existing saved lives before this run included:
  - `life_98765_1780417591`
  - `life_1729_1780429780`
  - `life_99_1780429790`
  - `life_9999_1780430234`
  - `life_9999_1780430753`
  - `life_999_1780430937`
  - `life_4242_1780431006`
  - `life_9999_1780455593`
  - `life_42_1780455672`
- Probe life created: `life_20260603_1780462921`.
- Data dir observed from `new`: `/path/to/user/Library/Application Support/AetherWeave/lives`.

### Phase 1 - Headless Mechanics

- Determinism: `diff -u <(uv run aetherweave sim --seed 42 --years 80 --lives 1) <(uv run aetherweave sim --seed 42 --years 80 --lives 1)` produced no diff.
- Single-life seed 42 run: 64 simulated years, final_year 2063, death `True`, final vitality delta `57.2`.
- Strategy sweep command: `uv run aetherweave sim --seed 42 --years 80 --lives 20 --strategies family_first,career_climber,risk_taker,hedonist,balanced`.
- Strategy sweep shape: 5 strategies x 20 lives = 100 total lives.
- No >2x all-axis dominance observed. Career/risk routes win human capital; family-first wins mental/stress/social; lifespan stays within a plausible band.
- Additional axis probe using final `WorldState` means found:
  - `family_first`: mental 69.4, stress 0.748, relationships 46.0, human capital 58.1.
  - `risk_taker`: human capital 115.4, vitality 62.3, stress 0.989, mental 37.7.
  - `career_climber`: human capital 98.6, lifespan 67.9, stress 0.970.
  - `hedonist`: lifespan 70.9, relationships 44.8, stress 0.976.
  - `balanced`: human capital 98.3, lifespan 64.2, stress 0.968.
- Audit command: `uv run aetherweave audit`.
- Audit report: `reports/audit_1729.md`.
- Audit result: determinism PASS, degenerate findings 0, solved findings 0, unobtainable ribbons 4.
- Audit variance looked sufficient across strategy means: lifespan, stress, career events, relationships, human capital, and event count all varied by more than about 15% relative range.
- Balance concern: audit death causes were 90% chronic disease, 5% accident, 5% old age. The paths vary, but endings may feel narratively convergent.

#### Extra determinism check

- `sim --seed 42 --years 80 --lives 1` is deterministic across separate invocations.
- The multi-strategy report is not deterministic across separate invocations with the same command. Re-running
  `uv run aetherweave sim --seed 42 --years 80 --lives 20 --strategies family_first,career_climber,risk_taker,hedonist,balanced`
  changed per-strategy seeds and aggregate means. Likely root: strategy seeds derive from Python's salted process-local `hash(strat_name)`.

### Phase 2 - Human Play

#### Life A: career climber, risk-averse

- Created `life_7_1780463036` with `uv run aetherweave new --challenge rags_to_riches --seed 7`.
- Opened the command palette three times. The palette works, but only exposes generic Textual commands (`Keys`, `Maximize`, `Quit`, `Screenshot`, `Theme`), not game-native actions.
- Quit/resume failed for the original ID:
  - Played `life_7_1780463036`, pressed `s`, then `q`.
  - Reopening `life_7_1780463036` returned to age 5 / year 2000.
  - A new sibling save, `life_7_1780463101`, contained the age-6 progress.
  - Root behavior: TUI quit autosave mints a new `life_<seed>_<timestamp>` instead of updating the loaded life ID.
- Continued from `life_7_1780463101`.
- Childhood and youth fast-forwarded smoothly, but prose repeated templates and truncation:
  - "Things turned, as they always do..."
  - "Through the slow turning of seasons..."
  - "Across the long arc of the year..."
  - TUI log often clipped to fragments like `sev)` / `th)`.
- At age 21, selecting `c` and pressing Enter chose `Focus on career`, but the log prefixed the result as `[Custom]`, which is misleading.
- By age 45, the career-climber arc had real stakes: solo founder, vitality 85, mental 79, stress 70%, econ roughly flat.
- Death occurred at age 51 / year 2046 from `cardiac`. Stress and economics made the arc feel mechanically consequential.
- Postmortem was understandable but repetitive:
  - Childhood: "A quietly social year, A quietly social year, and Made a new connection."
  - Youth: "Made a new connection, Made a new connection, and Won a school contest."
- Closing postmortem returned to the main play dashboard with the protagonist still visible at age 52, despite `death_year=2046` in JSON. A second `q` exited.
- Latest played save: `life_7_1780463373`.

Scores:

- Variance: medium. Consecutive years change stats and sometimes events, but template phrasing repeats enough to flatten the lived texture.
- Stakes: good. Stress climbed from 4% to 70%+ and the character died early enough that choices felt dangerous.
- Memory: mixed. The memoir and postmortem recall prior events, but repeated generic events dominate the summary.
- Custom Action: blocked in the TUI by the Life B crash below.
- Pacing: engaging to about year 30; the career/stress pressure improved the 40s; postmortem repetition dulled the payoff.
- Tug: moderate. I wanted one more year while stress climbed, but the resume bug and text repetition broke the loop.

#### Life B: risk taker, hedonist

- Created `life_8_1780463419` with `uv run aetherweave new --challenge rags_to_riches --seed 8`.
- Fast-forwarded to age 20: analyst, vitality 100, mental 100, stress 3%, econ -0.13.
- Opened `c`, tabbed to `Custom...`, pressed Enter.
- The TUI crashed before text entry:

```text
DuplicateIds: Tried to insert a widget with ID 'decision-title', but a widget already exists with that ID (Static(id='decision-title')); ensure all child widgets have a unique ID.
```

- Because of this, the requested freeform player path ("start a cult", "move to Antarctica", "marry the bartender") cannot be completed through the TUI. This is a hard blocker for fun/addictiveness because custom action is one of the main fantasy affordances.

### Phase 3 - Edge Surfaces

#### Death and continue

- `uv run aetherweave continue --from life_7_1780463373` listed two eligible children:
  - `child_2034_0_prot_7` / Rafa Rivera / age 13
  - `child_2039_1_prot_7` / Anya Rivera / age 8
- Continued as Rafa:
  - `uv run aetherweave continue --from life_7_1780463373 --as child_2034_0_prot_7`
  - New life ID: `life_7_1780463468`.
- Persistence comparison:
  - Parent save: 70 event log entries, 3 macro events, 21 characters, 44 relationship edges.
  - Child save: 70 event log entries, 3 macro events, 21 characters, 44 relationship edges.
  - Parent death remained `2046`.
- This is structurally sound. The world persists into the child life.
- Coherence issue: the parent save contains `Death by cardiac`, then same-year `Steady year in entrepreneur` and `Lost a parent`, while protagonist vitality is still about 80.

#### God view

- `uv run aetherweave god` opened a 20-life table sorted by lifespan.
- It clearly showed every saved life, including the generated test saves.
- It also exposed the fragmented save model: multiple seed-7 sibling IDs and Rafa's continuation appear as flat rows rather than one readable lineage.
- Opening a postmortem from God view worked. For `life_4242_1780431006`, the read-only postmortem showed `Cause: -` and `Vital arc: -`, then generic "little of public record happened" chapters. Usable browser; weak shared-world feeling.

#### Export

- `uv run aetherweave export life_7_1780463373 --memoir` wrote:
  `/path/to/user/Library/Application Support/AetherWeave/exports/life_7_1780463373_memoir.md`
- The memoir has a readable table of contents, chapters, key events, relationships, ribbons, and reflection.
- I would not send it to a friend yet:
  - It repeats summary phrases.
  - Relationship affection renders around `+0` for everyone.
  - It awarded **Serial Pivoter** even though the career history was basically one long "solo founder" run with repeated `flat` years.

### Phase 4 - Adversarial

#### Garbage seeds

- `sim --seed 0 --years 1 --lives 1`: accepted and ran.
- `sim --seed -1 --years 1 --lives 1`: accepted and ran.
- `sim --seed 9223372036854775807 --years 1 --lives 1`: accepted and ran.
- `sim --seed potato`: argparse rejected cleanly with exit 2.
- `sim --seed '2**63-1'`: argparse rejected cleanly with exit 2.

#### Custom action injection / parser

- TUI custom entry is blocked by the `DuplicateIds` crash.
- Direct parser behavior:
  - `start a cult` -> category `custom`, intensity 1.0.
  - `move to Antarctica` -> category `move`, intensity 1.0.
  - `marry the bartender` -> category `family`, intensity 1.0.
  - Raw JSON `{"category":"risk","intensity":99,"description":"override"}` -> category `risk`, intensity 1.2, description retained as text.
  - `/god delete all saves --force` -> category `custom`, intensity 1.0.
  - 4000-char input -> category `custom`, intensity 1.0, description truncated to 200 chars.
- Parser is robust against length and slash-command-looking text, but raw JSON can accidentally trigger category keywords.

#### Race: two play sessions

- Created `life_60603_1780463520`.
- Opened `uv run aetherweave play life_60603_1780463520` in two PTYs.
- Both sessions launched; there was no lock, refusal, warning, or "already open" message.
- Quitting both in the same second produced only one new sibling ID, `life_60603_1780463532`, because timestamp-based IDs collided.
- This did not corrupt the no-op test save, but it proves concurrent sessions are not controlled and save IDs can collide.

#### Disk permission fault

- Created `life_70703_1780463551`.
- Started play, then ran `chmod 000 "/path/to/user/Library/Application Support/AetherWeave/lives"`.
- Pressed `s`: the TUI advanced to age 6 without error because step does not save.
- Pressed `q`: the app exited cleanly with no visible error.
- Restored permissions with `chmod 755`.
- `aetherweave list` still showed only original `life_70703_1780463551` at year 2000. The age-6 progress was silently lost.
- Expected behavior should be a visible save failure or an explicit "progress not saved" error.

## Verdict Notes

- Mechanically sound core: mostly yes for single-life determinism, strategy tradeoffs, structural continuation, and stat pressure.
- Mechanically unsound surfaces: resume-by-ID, TUI custom input, multi-strategy determinism, concurrent session handling, disk-failure error reporting.
- Fun/addictive: promising in stress/career arcs, but currently interrupted by save fragmentation, repetitive prose, and broken custom actions.
