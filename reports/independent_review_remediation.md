# Independent review remediation — acceptance ledger

Scope: review dated December 23, 2026, 23 sections (724 lines); review pinned
v0.14.0 commit 2ac0f212d6e07ad975553807a975c55ea51415af and observed v0.15.0
draft qualification. Remediation starts at the subsequently published v0.15.0
commit c8f2395c13ac56a944a13e89ae49f55d37a313f1, rather than silently treating
older observations as current. No live saves, credentials, access changes or
private player data belong in this report.

**Evidence vocabulary:** PROVED means scoped mechanically checked contracts;
TESTED means a reproducible test with defined entry point and assertions;
OBSERVED means an actual observed result; ASSUMED identifies premises;
UNPROVEN means evidence is missing; FAILED means a check actually failed.
Synthetic gameplay can test internal behavior, not retention, desire or human
presence. Correcting a defect does not invalidate legitimate remaining concerns.

| Review section | Criticism / boundary | Required remediation and acceptance |
| --- | --- | --- |
| 1–2 | v0.15 then in draft; source inspection incomplete | v0.15 tag and exact commit now observed; qualification results are separate from whole-source manual audit. |
| 3–5 | architecture credible but rule-driven modules, not autonomous LLMs | Preserve authoritative structured world and correct specialist terminology. Add distinct bounded NPC personal agency, not more specialist names. |
| 6 | staged in-process transition is not durable cross-adapter transaction proof | Reproduce real durable replay/recovery and stale, invalid, duplicate decisions. Require persisted evidence and explicit storage claims by transport. |
| 7 | psychology is computational approximation | NPC independent preferences and outcome-driven initiatives, measured from simulation records. No claim of validated human cognition. |
| 8 | memory narrative may contradict canonical facts | Provide actual evidence retrieval and grounding acceptance corpus; treat external model narration as untrusted interpretation. Real voice qualification remains separate. |
| 9 | limited actions and templated characters | Preserve consent, independence, and recorded journey. Add own NPC goals and initiatives from which meaningful conversations can arise; no invented facts or unbounded autonomous actions. |
| 10 | one bounded home-readiness ambition, not arbitrary goals or property | Keep shared savings separately owned, no automatic property/marriage. Add independent character ambitions without changing existing consent; broaden only through explicit schema and qualifying rules. |
| 11 | simplified economic assumptions; calibration | Matched cohort and cross-domain expense/income/estate tests; explicit versioned assumptions and measured results, no real-world adequacy claim. |
| 12 | identity and authorization not proved by scalar arithmetic | Enforce application and boundary integrity separately. Do not present tested Python rules, host approval or ordinary hashes as proved. |
| 13 | portable hashes do not authenticate origin | Archive integrity and replay checks with explicit trust boundary; do not claim a hash chain proves human or legitimate historical origin; preserve exact source bytes. |
| 14 | finite 1,000 revisions, 1.1 MB raw checkpoint, 1.5 MB envelopes, 8 paused lives, year cap | Verify measured finite capacity; implement bounded historical evidence/archival and safe continuation where possible. Do not simply increase limits or trim historical events. Actual ten-generation long-run test required before claiming that campaign span. |
| 15 | universal Dot/public distribution, cross-account/device behavior unestablished | Document actual browser and MCP scope and qualification steps. Keep private owner-only until separately approved. |
| 16 | large trusted boundary, release admission, human authorization, retention, code coupling, realism, grounding, platform dependency | Machine gate exact release commit and artifacts before publication, refuse wrong or missing receipts; separate opt-in browser authority; test lifecycle and grounded queries; collect genuine pilot observations with consent. |
| 17 | incomplete Power of Ten coverage | Specific bounded contracts and explicit rejection; review control-flow and resource claims only by scoped evidence; no entire-game compliance claim. |
| 18–19 | comparisons conceptual, product/scale/readiness weaker than architecture | Separate competitive hypothesis from observed UX and commercial readiness; independent player data needed. |
| 20–21 | prioritize NPC independent life reasons, 10 generations, exact recovery, adversarial transactions, grounding, release integrity, 30 testers and D1/D7/D30 | Scope each gate separately; no substitution of fixtures for players, no manipulation of invitations or retention. |
| 22–23 | independent execution and review incomplete; emotional appeal unproven | Demonstrate reproducible code paths and evidence, honest open gates, player-readable README; invite voluntary, separate pilot only after approved access. |

## Product qualification protocol (external evidence remains UNPROVEN)

Recruiting people, public sharing and directory submission require owner approval.
Use only a separate pilot with fresh synthetic worlds; do not provide access to
the owner's private save. Participants choose whether to continue and can stop.
There is no automatic telemetry; collect only manual anonymous observations with
consent, preferably with an independent observer who can attest account
separation without recording account identifiers. No personal data, transcripts,
screenshots of identifying accounts, or save files in the dataset.

1. Separate new account, start and first decision; observe time to first decision.
2. Confirm exact offered choice and one committed year despite repeat/replay.
3. Ask about a real contact, NPC ambition and recorded event; check what is fact,
   modeled belief, option, or narrative inference; absence of evidence must remain absence.
4. Resume after closing app; check exact save ownership/revision on another
   available device. Try text fallback if rendering unavailable.
5. Use synthetic/disposable accounts for interrupted, stale, and cross-account tests.
   Do not attempt access to any other real account or private save.
6. Download a portable checkpoint; restore only a fresh compatible test life.
7. Optional feedback: would you return, did you care about any character, which
   choice mattered or was confusing? No pressure or rewards conditioned on returning.
8. A participant may opt into subsequent anonymous observations. Exact-day D1,
   D7 and D30 are based on voluntarily initiated sessions; prompted testing
   sessions are not organic returns. Preserve missing follow-up as missing, not
   as presumed churn. Record separate self-reports, which do not enter the
   independently observed retention denominator.

Use `python -m scripts.pilot_evidence records.json` in the source checkout
with a bounded anonymous JSON file. The empty dataset is
`{"schema":1,"as_of":"2026-12-23","records":[]}`. See the script for the closed
schema and gate names; each record uses a random opaque code of form
`p-0123456789ab`, not a name, account ID, phone number or email. Set
`record_type` to `observed_independent`, `self_reported_independent`, or
`synthetic`. `enrolled` and `observed_through` are ISO calendar dates;
`sessions` includes unique ordered day offsets and a boolean `voluntary`.
An enrollment session is never an organic return. Every gate independently
takes `pass`, `fail`, or `not_observed`; optional first-decision seconds,
would-return and attachment responses may be null. The tool refuses identifying
free-form fields, double-counted codes, duplicate session days, invalid dates,
and oversized inputs. It never infers that a declared observation is authentic,
never counts synthetic or self-reported records as independent observations,
makes no commercial claim, and reports exact denominators and missing follow-up.

Initial target: at least 30 independent participants and 30 mature day-30
observations, not a guaranteed conversion rate. At v0.15.0 no such cohort or
retention results were established. Even completing the technical remediation
cannot make those observations exist; the ledger remains open until real data
is gathered. No claim of unconditional superiority to existing life sims.


## Implemented candidate results (local evidence, subject to final qualification)

- **TESTED:** release-admission gate rejects 48 adversarial cases and binds the exact GitHub run/attempt, required job and step receipts and wheel/source digests. Actual GitHub workflow dispatch remains unqualified until the reviewed candidate is approved and CI runs; repository owner controls and GitHub-hosted execution are external trust boundaries.
- **TESTED:** independent NPC agency selects up to four real known contacts with distinct modeled preferences, three annual initiative records, and evidence-backed status; actual seed-1 ordinary life reaches adulthood, activates without advancing game time or changing money/relations, and three years replay exactly after restart. Terminal, orphan, forged actor, impossible circumstances and unrelated mutation refusal are checked. This is a finite cohort, not unrestricted NPC cognition.
- **TESTED:** future schema-2 budgets now account for living minor dependents and severe health costs, including exact cent receipts and credit caps. Lifecycle contracts require current-turn evidence for new death, immutable prior character/death identities, terminal job/income/vitality consistency and closure of relevant promises and agreements. One actual terminal scenario tests all of those plus succession and conserved estate transfer. Schema-1 historical reference hashes remain unchanged; corrected future outcomes may differ from prior versions. Numeric policies are fictional.
- **TESTED:** local archive appends exact portable checkpoints, checks pinned heads and prefixes, indexes historical recorded events and rejects stale/modified records. Renewal at the transport revision cap creates a new portable envelope with rebased transport metadata only. A fresh genuine world generation is required on import. Integrated real simulation audit: seed 5 two generations, 108 revisions, 741,279 raw bytes and 14 preserved segments; seeds 100 and 42 ended with no eligible heir. All 30 segments verified. Raw checkpoint footprint is still growing and the hosted 1.1 MB cap remains. No ten-generation claim.
- **TESTED:** exact event query rejects wrong life identity, epoch, revision, actor, participant, year, index and displayed title. One thousand read-only queries preserve state and restart. Optional strict MCP policy blocks mutating and unknown requests before game access, with independent authenticated browser route remaining for public play and no browser promise for the private plugin. This separates the channels; it cannot attest a human operator or guarantee external text.
- **TESTED:** offline bounded pilot evaluator contains neither telemetry nor account identifiers. Synthetic and self-reported observations are excluded from independent retention counts; duplicate IDs, malformed data, future dates and prompted returns are refused or excluded. Zero independent participants were collected in this engineering exercise.
- **UNPROVEN:** whole-system proof, full archival active-state compaction and ten-generation hosted durability, real human presence, external model voice accuracy, real devices and cross-account public access, 30 independent players, D1/D7/D30 engagement, market demand, and superiority to other games. These are explicit gates, not defects to declare solved through assertions.

## v0.17 reassessment against all 23 sections

The [Enduring Generations report](enduring_generations.md) supersedes the older
hosted limits discussion where indicated. The approved baseline is v0.16.0
at 7e0c9fd9b745853e94a5da452b22bff5c265f332.

| Sections | Current disposition |
|---|---|
| 1, 2 | Baseline identified. v0.17 published at 80e0b16; independent exhaustive source audit remains open. |
| 3, 4, 5 | Structured Python rules, 44 specialists, mandatory qualified native profiles and portable reference remain separate. |
| 6 | One-row pages and receipt batch, competing epoch renewal, stale and recovery tests. No proof across all adapters. |
| 7, 9, 10, 21 | Keep bounded NPC initiatives, relationship consent and shared goals. Psychological validity, broader ambitions and player attachment remain unmeasured. |
| 8 | Exact historical year lookup and event evidence after succession. External narration fidelity remains unproven. |
| 11 | Cent arithmetic preserved. Fictional policy and synthetic savings cannot establish real-world calibration. |
| 12, 17 | No Ada contract changes. Bounded expansion and adversarial tests add evidence. Local Why3 socket failure was followed by successful strict GitHub proof on both isolated PR and master. No whole-system compliance claim. |
| 13, 14 | Exact compressed snapshots, explicit renewal, historical indexes and bounded recovery. Imports lack signed provenance. Full reconstruction, finite limits and natural campaign survival remain risks. |
| 15 | Browser and regular ChatGPT/Dot API paths exercised locally; two existing owner-only Sites published and checked. Independent sign-in, physical devices and public distribution unqualified. |
| 16 | Added mandatory campaign receipt to release admission. Application trust, intent, coupled rules, grounding, platform quotas and actual retention remain independent gates. |
| 18, 19 | No controlled comparison, economic demand or readiness conclusion. |
| 20 | Ten consecutive synthetic handoffs and exact replay tested. Ten natural lifetimes and 30 independent participants with D1/D7/D30 follow-up remain open. |
| 22, 23 | Local execution evidence only. Human interest and emotional continuity require an approved separate pilot. |

## Publication and qualification (December 23, 2026)

Published as [v0.17.0 prerelease](https://github.com/AnubisQuantumCipher/aetherweave-open/releases/tag/v0.17.0)
at commit `80e0b16ef4c04c28df68434905f5358a9fbf5a05`.
[Isolated PR CI](https://github.com/AnubisQuantumCipher/aetherweave-open/actions/runs/51367980933)
and [master CI](https://github.com/AnubisQuantumCipher/aetherweave-open/actions/runs/51372140243)
each passed five jobs, including 1,991 Python regressions on each of Python 3.11 and 3.12,
the signed bridge, the native Sites runtime and the strict Linux M1 proof and integration.
The scoped SPARK proof reports 57 + 142 proved diagnostics with no nonpassing result;
it does not prove the complete game or its Python, JavaScript or hosting boundaries.
The [release admission workflow](https://github.com/AnubisQuantumCipher/aetherweave-open/actions/runs/51378532155)
verified the tested wheel, exact source and qualification manifest before publishing
and verified the published assets. Two existing owner-only Sites were then deployed
and verified with no change to their saved lives or sharing policy.
Public plugin admission, independent sign-ins, physical-device behavior, natural
ten-lifetime campaigns, human attachment and retention remain unqualified.

## v0.18 model-player reassessment

See [A Life Worth Returning To](independent_player_v0.18.0.md). A separate Sol 6.2 evaluator played 38 committed fictional years in two disposable local stdio worlds and exposed packaging, memory consistency, invitation discoverability and return-loop issues. Corrections are independently retested; exact release and hosting qualification are separate. No synthetic model observations enter the human pilot evaluator's independent retention denominator. Natural lifetime survival, career selection, dialogue variety, human attachment, public distribution and device testing remain open.
