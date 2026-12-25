# AetherWeave — Word Is Bond

**Speak to Dot. Review the choice. Live with what follows.**

AetherWeave is Dot-first. “Word Is Bond” has two meanings. Your spoken word
is the interface. Tell Dot what you want, and Dot grounds your intent in a
proposed action the simulation can actually perform. Your word also carries
consequences. Confirm the proposal and that choice enters your persistent
world history. Confirmed promises create obligations. Other characters can
say no, and the world remembers what happened. Asking a question changes
nothing. A choice can bind you without guaranteeing the outcome.

[Explore Word Is Bond](docs/word-is-bond.md) · [Player guide](docs/player-quickstart.md) · [Next milestone criteria](docs/earned-return-criteria.md)

Formal verification covers bounded authority operations only.
See the release admission for the exact tested commit.
[Marriage, household and succession checks](reports/word_is_bond_correction.md)

> **v0.36.4 · A Familiar Face (preview).** Find existing contacts beyond the shortlist, with clear ambiguity, consent and pending-decision safeguards. [Maintenance release](RELEASE-v0.36.4.md).

> **v0.36.3 · A Safe Connection (preview).** Respectful, age-context-aware outings and clearer caregiving eligibility; existing history remains intact. [Maintenance release](RELEASE-v0.36.3.md).

> **v0.36.2 · A Promise Worth Keeping (preview).** Clearer promise follow-through, recovery guidance and age eligibility; public-profile work remains disabled. [Maintenance release](RELEASE-v0.36.2.md).

> **v0.36.0 · A Clear Next Step (preview).** Recover safely from unavailable choices, distinguish read-only from writable routes, and confirm only a fresh actual offer. [Milestone and limits](RELEASE-v0.36.0.md).

> **v0.35.0 · Every Cent Counts (preview).** Trace annual balance changes from actual postings and bind pending inheritance terms to the recorded estate, people and evidence. [Milestone and limits](RELEASE-v0.35.0.md).

> **v0.34.0 · A Quiet Hour (preview).** Enjoy a bounded reading hour and recover interrupted decisions without attributing a later receipt to an earlier action. [Milestone and limits](RELEASE-v0.34.0.md).

> **v0.33.0 · Room to Choose (preview).** Independent study stays available alongside voluntary shared study; care and travel requests respect confirmed refusals without blocking unrelated activities. [Milestone and limits](RELEASE-v0.33.0.md).

> **v0.32.0 · Respectful Connections (preview).** Relationships grow through grounded, willing shared experiences and meaningful promises; refusals stay effective across annual plans. [Milestone and limits](RELEASE-v0.32.0.md).

> **v0.31.0 · Shared Memories (preview).** Discuss recorded coaching and childhood school experiences together without inventing causation, witnesses or consent. [Milestone and limits](RELEASE-v0.31.0.md).

> **v0.30.0 · Earning a Living (preview).** Earn a bounded same-year payment, understand the annual wage and tuition receipt, and revisit distinct evidence-grounded memories. [Milestone and recovery constraints](RELEASE-v0.30.0.md).

> **v0.29.0 · A Place to Call Home (preview).** Compare studio ownership costs, book a bounded local private room with explicit consent, and reconcile prepaid housing against annual essentials. [Housing milestone](RELEASE-v0.29.0.md).

> **v0.28.0 · A World That Remembers.** Grounded annual receipts, topic-sensitive conversations, safer cross-surface decisions, and transparent annual finances. [Playtest remediation scope](RELEASE-v0.28.0.md).

> **v0.27.0 · A Life Without Dead Ends.** Compose real actions, record family decisions, and revisit personal intentions. [Scope and player guide](docs/life-without-dead-ends.md).

**AetherWeave is a conversational, generational life simulator for ChatGPT, Dot, and local MCP clients.** Create a fictional person, grow up, make consequential decisions, build relationships, pursue a career and continue through your family legacy. Speak or type to control the same saved life, or use the optional dashboard and browser client.

The rule-driven Python simulation registers 44 annual specialist systems (not 44 independent language models), a directed social graph, character traits, event provenance, a multi-generation family tree, and deterministic rule-based progression. AI can narrate and assist with choices. Authoritative world facts and time come from committed simulation records; optional model prose is not evidence that an event occurred.

## v0.27.0 — A Life Without Dead Ends

- Reuse the same exact ordered action preview and confirmation for personal intentions, family conversations, independent pregnancy decisions, shared household responsibilities and parenting.
- Explicit fictional gestational role; a positive discussion is not consent to a pregnancy attempt. An accepted attempt may produce no pregnancy; a recorded pregnancy resolves only in a later confirmed year. A birth adds a distinct child and exact reciprocal parent links.
- Parent time and learning affect a living recorded child's measured stability, trust and career capital; these fields and evidence survive through succession. Household support requires a recorded shared home.
- Confirm, review and retire typed career, health, savings, family and relationship intentions. Read the baseline and observed change without inventing causality or future outcomes.
- Still bounded: no unrestricted free-text authority, guaranteed conception, medical simulation, adoption/custody, universal action coverage or assumed human retention. Major actions remain explicit.

[Design, limits and acceptance](docs/life-without-dead-ends.md).

## v0.26.0 — Life Threads

- Revisit a recorded shared-home ambition with its evidence-linked callback. Confirm optional stress or savings preferences and compare observed annual tradeoffs.
- Invite a current adult partner to discuss marriage or share private intimacy; independent decisions are recorded discreetly and do not imply consent to future intimacy, pregnancy or marriage.
- Reads do not advance time, invent memories, or commit actions. This first bounded thread is not arbitrary free-text memory or human retention evidence.
- [Design and limits](docs/life-threads-development.md).

## v0.25.0 — Word Is Bond

- Compose ten additional bounded actions for individual titles, relocation,
  vocational courses, work projects, wellness, caregiving, weddings,
  shared homes, spending limits and fictional invoices.
- Independently accepted proposals and weddings are distinct. The actual
  marriage receipt is projected consistently across relationships, events,
  household, family, narrative and succession. Divorce or death ends the
  union without rewriting earlier history.
- A same-year day can be chosen explicitly; activities advance the bounded
  activity calendar, not age. Existing annual choices and ambient life remain.
- Not every request is implemented: negotiated family planning, joint title
  inheritance and divorce settlements remain unsupported. Consent is never
  inferred from marriage, and a refusal never creates a fictional outcome.
- The five [earned-return criteria](docs/earned-return-criteria.md) guide
  design; no claim of measured human retention or universal action coverage.

See [play examples and scope](docs/word-is-bond.md) and [development evidence](reports/word_is_bond_correction.md).

## v0.24.0 — Living Intentions

- Discover actual game capabilities with `life_action_catalog`, preview an exact
  structured plan with `preview_life_action`, and confirm it with
  `life_action_decide`. Combine one to four everyday actions: exercise, rest,
  practice skills, hobbies, study, work, budget, apply for catalog jobs, repay
  fictional debt, give an exact player-specified amount to a known eligible contact, buy modeled aggregate assets, or choose a named generic recreational activity (bounded stress effect, not invented specialist achievement).
- Ask a known adult contact for travel preferences, derived from their current
  personality and stress, rather than an invented lifelong dream. Plan a
  1–30-day shared or solo fictional journey with measured duration, leave,
  synthetic destination and expense quote; the partner makes an independent
  response and may offer a shorter eligible trip. No real bookings.
- Separately preview a marriage proposal. An independent acceptance after
  recorded serious commitment and positive shared journey evidence is
  engagement, not marriage. Decline is a valid modeled outcome.
- Confirmed same-year plans record causal evidence and measured effects without
  advancing the annual clock. Unknown transport arguments are rejected rather
  than silently ignored. Existing annual plans and local outings remain.
- Corrected newly generated family-loss narration and funeral attribution;
  organically recorded actual adult/non-kin romances can be acknowledged
  through a fresh independently decided invitation rather than being stranded.
- Not unrestricted roleplay: choices require implemented mechanics. The
  catalog distinguishes available routes and contextual refusals and describes
  genuine alternatives without pretending unsupported outcomes occurred.
  Existing finite revision and activity limits still apply.

See [Living Intentions acceptance scope](reports/living_intentions_v0.24.0.md).

## v0.23.0 — Living Moments

- Ask a known contact to join a specific ordered outing: gym workout,
  healthy dinner, movie, walk, coffee, museum, cooking, study or park time.
  Compose one to three distinct activities with a fictional spending ceiling.
- Read the independently determined response, exact agenda, duration and total
  price with `preview_living_moment`; confirm the precise revision and digest
  with `living_moment_decide`. Acceptance is not implied by a suggestion.
- On acceptance, the engine records the request, NPC response and completed
  outing atomically, posts exact player-paid fictional cents (for both), and
  measures small health, stress, trust, affection and enjoyment effects. Decline
  or alternative costs nothing and no outing is recorded as completed.
- Dates require the existing accepted adult non-kin dating/commitment journey;
  social outings support known eligible contacts, including family and friends.
  New activity records are recoverable, source-linked and visible to both
  participants. An outing never advances a fictional year.
- Eight proposals per protagonist-year, two per contact-year; this is a bounded
  in-year activity sequence, not a daily calendar, arbitrary free-text world
  authoring, a real purchase, or a guarantee of romantic commitment.

See [Living Moments qualification and scope](reports/living_moments_v0.23.0.md).

## v0.22.0 — Intent & Consequence

- Say “Help me save for a home without making stress worse.” Map the
  request to `voice_plan(objective="home_savings", constraint="protect_stress")`.
  It compares existing budget, recovery and career offers across categories.
  No option guarantees both a future balance and a stress outcome.
- Read measured current finances and stress, previous annual evidence and
  any recorded aspirations or active shared home-readiness agreement. A
  high-stress or previously missed constraint changes the suggested discussion.
- For a named contact, require an exact recorded identity. Ambiguous names
  ask for clarification; age and existing eligibility blockers are surfaced.
  Dating and shared-home requests lead to the existing independent previews,
  never an inferred commitment, substitution or property purchase.
- The browser and conversational clients use the same read-only comparison.
  Only an explicitly confirmed offered plan advances one fictional year.
  No new goal is persisted merely by asking; current scope is a bounded
  objective/constraint vocabulary, not arbitrary planning or free-text mutation.

See [original roadmap reconciliation and scope](reports/intent_consequence_v0.22.0.md).
Physical device, second-account installation and independent human engagement
remain separate qualification gates.

## v0.21.0 — Living Choices

- Ordinary ChatGPT/Dot MCP life and recap responses no longer expose the
  classic four-category year menu. Ask for contextual choices via
  `voice_plan`, choose a focus (health, finances, career, relationships,
  education, skills or family), or ask for all eligible `year_plan` offers.
  Only `play_planned_year` with an explicitly selected offered ID and current
  revision advances a planned year. The classic call remains compatibility
  only; the browser offers it through a separate deliberate control.
- The default shortlist accounts for measured stress, health, finances,
  active shared goals, due commitments and the previous recorded plan.
  A focus only returns actually eligible matching offers. The number and
  contents vary by life; none are guaranteed future outcomes.
- Contact lists and scenes display recorded age and concrete eligibility
  blockers for dating and shared financial ambitions. Existing birthdays,
  family records, memories and saves are not rewritten. Underage, deceased
  or kin-excluded contacts remain unavailable for dating.
- The previous Chronicle visuals remain optional. The new decision
  projection does not alter the authoritative card stored in the database,
  annual rules, save schema or bounded Ada/SPARK authority.

See [Living Choices scope and verification](reports/living_choices_v0.21.0.md).
The current source candidate is not a claim of publication, physical-device
rendering or human retention; consult the exact prerelease and CI evidence.

## v0.20.0 — The Living Chronicle

- **Conversation is the game.** Ordinary life, contact and family reads do not
  attach a widget. Ask for the same committed facts in text or voice.
- **Optional visual Chronicle.** Explicit requests for a visual card display
  the saved life, recorded parent–child links, individual fictional finances
  or evidence-linked story threads. Each is a focused conversation card; its
  single refresh control never submits a decision.
- **Stories grounded in records.** Open promises, recent resolved commitments,
  shared ambitions, relationship journeys and independent NPC goals are drawn
  from one committed snapshot. No forecast, inferred marriage or fabricated
  biography. A recent-window display is not a complete history search.
- **Existing full dashboard remains optional.** Open it explicitly. If a visual
  fails, the text result and existing save are still available. No automatic
  year advancement, storage rewrite or change to the SPARK authority boundary.

[Player quickstart](docs/player-quickstart.md) · [Chronicle qualification scope](reports/living_chronicle_v0.20.0.md).
Physical iPhone/ChatGPT voice and visual compatibility, external account
installation and human retention require separate real-world evidence.

## v0.19.0 — Real-World Playtest Readiness

- **Start from a verified release:** the [player quickstart](docs/player-quickstart.md) distinguishes browser, Dot/ChatGPT and local installation paths. Do not install `aetherweave` by package name from PyPI; that is an unrelated project.
- **Recover the dashboard:** a standalone card entry offers an authoritative read, and unavailable or unsupported card responses explain how to return to the same saved life without replaying an action.
- **Offer only eligible interaction:** the contact scene exposes recorded invitation and shared-goal participant prerequisites; the actual exact preview and explicit confirmation still decide the outcome.
- **Mobile play and recovery:** the synthetic browser fixture uses current migrations and exact incarnation tokens. Real-browser checks distinguish first-launch, reconnect and portable transfer from physical-device or external-account evidence.

[Player quickstart and pilot checklist](docs/player-quickstart.md). Platform sharing, physical voice and human retention still require actual evidence.

## v0.18.0 — A Life Worth Returning To

- **Start and come back quickly:** a short, grounded voice check-in with a named
  contact, actual choices and a reason to return. The same life can be discussed
  for as long as your client permits without automatically advancing.
- **What actually happened:** exact-year contact recall now includes the recorded
  actor and participants; guide links open the exact recorded year. The older
  local MCP history surface supports bounded exact-year lookup too.
- **Meaningful promises:** the guide surfaces a due commitment before the next
  year, or a recorded personal development in someone else's life. No new
  fictional event is generated by reading.
- **Understand a refusal:** eligibility lists explain when a contact cannot
  receive a new romance invitation, while preview and explicit confirmation
  guard the actual response. Contact inspection shows recorded trust changes,
  notes when a cause is not established, and suggests an actual available step.
- **Installation:** the supported MCP major version is explicit. Both the locked
  wheel path and ordinary unlocked wheel installation receive actual handshake
  checks; no dependency upgrade can silently move to unsupported MCP 2.x.

[Full independent model play report](reports/independent_player_v0.18.0.md) ·
[Release status and downloads](https://github.com/AnubisQuantumCipher/aetherweave-open/releases/tag/v0.18.0).
The model test is not evidence of human retention, external account access,
or full natural ten-generation play. Read the actual release admission and
qualification manifest to distinguish the reviewed source from a published build.

## v0.17.0 — Enduring Generations (previous release)

- **Return to earlier generations:** ask Dot or ChatGPT about a particular recorded
  year. Read up to six source-linked events from that year in the hosted playtest,
  using their original event indexes and causal references. No invented memories.
- **Preserve rather than truncate:** larger committed worlds are stored as ordered
  compressed pages with independent checksums, a validated year index and an exact
  expanded digest. Existing ordinary saves are read unchanged; an authorized write
  packs a large checkpoint without throwing old events away.
- **Continue a long-running life:** at revision 1,000, the shared signed-in browser
  offers explicit revision renewal after downloading your save. A new epoch
  invalidates older offers and receipts while preserving fictional state and history.
  This is bounded recovery, not unlimited storage. Private signed recovery remains
  a separate owner-only path.
- **Ten-generation recovery campaign:** verified ten controlled succession handoffs
  with persistent restart, exact export and restore, historical evidence, competing
  renewal refusal and identical subsequent decisions. The fixture is accelerated,
  not ten naturally simulated lifetimes.
- **Verified release and hosted deployment:** both isolated and master suites passed,
  with 1,991 regressions on each Python version and the existing scoped SPARK
  authority proof (57 + 142 proved diagnostics), plus signed and native hosted
  transport checks. The strict release gate verified source and wheel artifacts.
  Two existing owner-only Sites were updated and the saved lives preserved.
- **Limits:** 1.1 MB stored checkpoint, 24 compressed pages/3,145,728 expanded bytes,
  1.5 MB transfer envelope, 1,000 revisions per epoch, eight paused lives and year
  5000. Other runtime limits can stop the next turn earlier. No whole-system proof,
  unrestricted public access, human retention or device compatibility claim.

[Release notes and downloads](https://github.com/AnubisQuantumCipher/aetherweave-open/releases/tag/v0.17.0)
· [Full campaign and qualification report](reports/enduring_generations.md)
· [Independent review remediation ledger](reports/independent_review_remediation.md)

**Known installation issue:** a fresh unlocked local MCP install may resolve incompatible
MCP 2.x. For v0.17 use the locked environment or explicitly install
`pip install -e '.[mcp]' 'mcp>=1.27.2,<2'` from the source checkout. This workaround
does not affect the qualified hosted runtime or alter the immutable v0.17 artifacts.

## v0.16.0 — Their Own Lives and Integrity (previous milestone)

Ask how the people in your fictional life are doing. Enable one bounded cohort of up to four important existing contacts; they independently choose a personal ambition and pursue it over three explicitly advanced fictional years. A friend may develop a skill, someone may focus on a career, or a person under stress may choose rest. Progress, constraints, outcomes and event references persist. This is bounded rule-driven NPC behavior, not unrestricted autonomous AI. Enabling is optional, preserves the year and money, and historical lives have no agency record until you opt in.

- `npc_agency_status` reads actual goals and initiative history. `npc_agency_enable` is a confirmed same-year choice; the following expressly committed years let NPCs act. `recorded_event_evidence` checks exact recorded fields, active character, revision and hosted generation before you describe a consequential event. It does not certify arbitrary generated sentences or human presence.
- Future corrected schema-2 budget turns record modeled household costs, including recorded dependent and severe-health costs. Existing histories are not rewritten; the older schema-1 replay path remains unchanged. Cross-domain authority checks coordinate death, promises, ambitions, relationships and inheritance without silently manufacturing progress.
- An optional deployment setting `AETHERWEAVE_MCP_READ_ONLY=1` exposes only reviewed read operations to MCP. The same signed-in browser requires explicit choices. This is channel separation, not independent biometric proof of human consent or universal voice/device compatibility.
- The [offline campaign archive and revision renewal](integrations/chatgpt/CAMPAIGN-ARCHIVE.md) preserves original portable checkpoints and indexed history without raising or bypassing the live byte limit. Renewal requires a fresh incarnation. See the v0.17 report for controlled succession evidence. Natural ten-lifetime campaigns remain unqualified.
- [Release admission](docs/release-admission.md) now mechanically binds publication to the exact commit, current mandatory CI and tested artifact digests. [Independent review ledger](reports/independent_review_remediation.md) tracks technical changes and remaining external proof. No automatic telemetry or claim of player retention.

## v0.15.0 — Living Relationships: From Connection to Commitment (playtest)

Choose a known adult non-relative and ask whether they would consider a date. Actual recorded positive contact, directional trust/affection/conflict, and the other character's own priorities determine an independent fictional response; no gender or real-world orientation inference, fabricated past, payment for love, or guaranteed acceptance. An invitation preview changes nothing. Explicitly confirm the exact displayed response or choose not to proceed. If the two characters date, later positive contact and an explicitly chosen commitment may support a serious partnership. A committed relationship is not marriage, children, joint finances or a guarantee of permanence.

- Read `relationship_journey_status`, then `preview_relationship_journey` for a known contact and one offered step: `invite_date`, `commit_relationship`, or `withdraw`. After displaying its independent response, `relationship_journey_decide` uses the exact revision, contact, step and digest. No year or money advances. The native browser and MCP card offer equivalent controls.
- One bounded explicit journey per world. Declined invitations, later commitments, withdrawals and impossible closure retain their own causal record. A rejected commitment does not automatically end a dating relationship. Severe recorded conflict and a broken commitment may cause independent NPC closure. Death or succession cannot transfer consent.
- Annual legacy dating/marriage/childbirth does not silently override an active journey. Existing lives without the opt-in record retain their previous behavior. A terminal relationship history cannot be silently reopened for the same pair; no automatic financial transfer or forced romance accompanies a shared savings goal.
- The relationship rules are deterministic application logic. The unchanged bounded Ada/SPARK authority continues enforcing scalar time and exact financial transitions. Test results do not establish real-world psychological accuracy, public admission, device compatibility or entertainment quality.

See [relationship-journey design and qualification boundaries](reports/relationship_journey_v0.15.0.md).

## v0.14.0 — Build a Future Together (playtest)

Propose a fictional home-readiness ambition to a known adult contact. The other character has a separate, bounded prospective budget and can independently accept, counter, decline, or refuse if the recorded facts are inadequate. Nothing is agreed on a preview alone. Exact terms, the participant's response, both consents, dated actual measurements and the end of the agreement persist as causal records. A successful goal represents individually owned liquid savings above each agreed reserve, with zero outstanding debt at settlement; it does not buy a home, open a joint account, transfer assets or establish romance.

- Ask Dot or ChatGPT for `shared_ambition_status`, then `preview_shared_ambition` using a real contact, fictional targets and reserves, and a prospective review and deadline (up to five years). The NPC policy uses its actual recorded wages, circumstances, trust and values; no unrecorded past income is invented. A known result requires an explicit confirmed, exact revision-bound `shared_ambition_propose`. For counteroffers, confirm the exact updated terms or withdraw with `shared_ambition_decide`.
- Only the usual explicit yearly decisions advance time. The participant's own modeled budget ticks once within an accepted agreement's actual annual turn, with no new NPC borrowing and no pooled funds. The game tracks measured progress, delay, respectful withdrawal, refusal, expiration and impossible closure (including death). The single bounded goal arc per world retains terminal records; no replacement arc or inherited consent is supported yet. Existing saved lives acquire no goal automatically.
- The private stdio MCP playtest, hosted browser and compatible ChatGPT/Dot MCP tools expose the same goal logic. Current shared hosted saves have a finite 1,000-revision limit, a 1.1 MB raw checkpoint limit and 1.5 MB request/native envelopes. Life-card reads now show measured capacity; read-only conversation does not consume revisions. No claim of unlimited platform voice, hosting or campaign length. Export before capacity is exhausted; no quiet truncation or rollover.
- M1's unchanged bounded Ada/SPARK scalar contracts still protect same-year/year advances and exact monetary postings. The new Python NPC/consent policy, causal event validation, UI, identity and storage logic are tested application controls, not whole-system formal proof. Device-specific behavior and player enjoyment require separate evidence.

See [shared-ambition design and qualification boundaries](reports/shared_ambition_v0.14.0.md).

## v0.13.0 — Verified Financial Authority (playtest)

The financial simulation records bounded integer cents for savings, property, other assets, debt principal and realized annual income. Existing dollar fields remain compatibility mirrors; mismatches or unposted edits refuse. The annual budget uses exact cent postings; internal gifts, sibling support and heir settlement transfer exactly the same amount from one recorded account to the other, including debiting the deceased estate. External wages, expenses, borrowing, interest and asset revaluation are explicit rule-driven postings, not a globally conserved economy.

- A new playable life starts with canonical cent balances. Historical archives are read/exported without silently rewriting their money or history. The explicit Python-only historical replay path retains the prior frozen ruleset-1 reference hashes and cannot write back a replayed world as a live save. At the next authorized financial mutation, a detached candidate converts legacy decimal-dollar amounts using round-half-even; values already expressed to cents are unchanged. A legacy subcent amount rounds by at most half a cent. Negative, nonfinite or out-of-domain monetary values refuse rather than being silently repaired.
- Each stock is bounded to 0–1,000,000,000,000 cents (USD-equivalent $10 billion); debt remains a separate stock. New annual consumer borrowing cannot exceed the amount of the deficit, $12,000, or the available $30,000 consumer limit; accrued debt above that ceiling is preserved rather than forgiven. Wage quotes carry unit information and bounded exact cents. Historical narrative amounts are not balances.
- Runtime financial operations are replayed against the prior account, with paired transfers bound to donor/recipient identities and fields. A missing, malformed or wrong arithmetic result refuses the staged commit.
- The qualified profiles are intended to be mandatory `linux-m1-v1` (staged x86-64 Linux) and `wasm-m1-v1` (Sites). The portable source/wheel `python-v1` performs the same checked reference arithmetic but does not execute Ada; it is not an Ada-authority deployment. Do not use portable writers against a mandatory-native save without a qualified transition.

See the [M1 financial authority report](reports/financial_authority_v0.13.0.md). Tests and SPARK contract proof apply to their stated boundaries, not real-world economic calibration, all platform behavior or the entire simulation. This is a playtest, not a real-money system.

## v0.12.0 — M0 authority kernel and hosted interoperability (playtest)

AetherWeave now separates the authority **build profiles** while retaining the same Python simulation, player-owned save format, and explicit decisions.

| Build | Authority profile | Boundary |
| --- | --- | --- |
| Portable source / wheel | `python-v1` | Default game and local MCP. No Ada execution is claimed. |
| Isolated Linux x86-64 native stage | `linux-m0-v1` | Mandatory digest-pinned native Ada checker, created by `kernel/stage_linux.py` after proof/build. |
| Native Sites source build | `wasm-m0-v1` | Mandatory statically imported Ada-origin Wasm scalar kernel; pinned at build, explicit ABI/profile checks at startup, no Python-only fallback. |

The SPARK kernel covers bounded scalar year/revision transitions, life switching and ambient-clock counters. The Python simulation still checks identities, action eligibility, event history, family state and storage transactions. A missing, invalid or disagreeing kernel response cannot commit a transition. The tested fictional cent-transfer primitive is not a migration of the live economy and does not authorize money changes.

The hosted Worker keeps the same browser/MCP tools and save. MCP Apps discovery/resource metadata is corrected without changing dashboard HTML, historical URI, actual tool schema or CSP. This correction is not proof of rendering on an iPhone or every ChatGPT client. No claim of whole-system formal verification, public plugin approval, real-user retention, or automatic in-place upgrades of existing Sites.

Read [the release evidence and boundaries](reports/authority_m0_v0.12.0.md) and [the Linux and native Sites qualification paths](kernel/README.md). Shared Sites additionally bind all mutations to an opaque per-owner world generation so revision numbers reused after erase/reimport cannot authorize cached choices. Existing private signed-runner Sites require a separately qualified recovery overlay and explicit transition plan.

## v0.11.0 — While you were away (playtest)

Enable an optional everyday-life journal in the hosted interface. On return, the simulation can record small routine moments using elapsed time supplied by the host. It is **not** a continuously running simulation: the world year, finances, career, health, relationships, marriage, promises and major decisions stay unchanged. Ask Dot or ChatGPT what happened while you were away, or collect moments from the browser.

- Off by default; explicitly enable or pause for the active life and year.
- One moment per four elapsed hours, at most four per collection, last 32 retained; no penalty for missed intervals.
- Collection is revision-bound, duplicate-safe and recorded in the portable save. After advancing a year, changing active lives or succession, explicitly re-enable.
- Annual advancement remains a separately confirmed player choice.

See [ambient-life controls](integrations/sites/native/AMBIENT-LIFE.md) and [qualification and limits](reports/ambient_life_v0.11.0.md). The source candidate is qualified locally; actual deployment, client availability and long-term player experience are separate evidence.

## v0.10.1 — Integrity & Authority (playtest)

This corrective release prioritizes consistent ordinary lives and player-owned state, not more simulation domains.

- New worlds use corrected ruleset 2: terminal mortality closes the lived year, health and mortality use separate deterministic random streams, restricted activities are checked before mutation, and canonical age/status/pay are derived from recorded state.
- Family corrections prevent conflicting spouse records and birthdays for deceased children. A parent's death does not fabricate an inheritance; the separately modeled succession flow remains available.
- Local single-owner JSON storage uses process-safe locks, exact checkpoint compare-and-swap, unique atomic writes and a snapshot-derived index. Stale writers and corrupt snapshots are reported rather than silently replacing or hiding lives.
- The old remote bearer/OAuth configuration and autonomous ticker are retired. Supported local MCP uses trusted stdio, explicit revision-bound offered choices and heir selection. Experimental author prose is not an ordinary play tool. Tombstone verification checks content integrity, **not** a genuine-life attestation.
- Historical ruleset 1 remains available for explicitly versioned library replays. Reads and imports preserve exact existing save bytes. A confirmed next year stages revised rules for the future; prior historical facts and paused lives are preserved. Actual future outcomes can change compared to the earlier rules.

[Integrity qualification and limitations](reports/integrity_authority_v0.10.1.md)

## v0.10.0 — Dot-Native Living World

Ask for your next three meaningful choices through the read-only `voice_plan` tool. Discuss an exact plan's costs and the current recorded state of a relevant relationship. A discussion, question, recap, or memory search never commits a decision. In this guided playtest interface, only an expressly selected offered plan with its current revision advances one fictional year; read the committed result before describing what happened.

- `inspect_contact` provides directional attitudes, recorded beliefs, promises and evidence-backed memories, including an exact-year search. Fictional beliefs and template replies are not new events or proof of private motives.
- `life_recap` is an opt-in, cursor-bound read of meaningful committed events; open promises are listed separately from events that actually happened. No schedules or webhooks are enabled by default.
- `life_journal` returns bounded, revision-pinned portable JSON pages with actual event indexes, causal references and family context. The browser supports downloading each page. A journal is not a restore archive; use the existing checksummed save export/import for that.

Native Sites and the private stdio playtest expose the same projections from the original Python engine. See [Dot platform research and implementation contract](reports/dot_native_research_v0.10.0.md) and [Native Sites setup](integrations/sites/native/README.md). Actual voice behavior through all ChatGPT clients, installation by another account, and real-player retention require separate evidence; the transport tests do not establish those. See [v0.10.0 qualification evidence](reports/dot_native_qualification_v0.10.0.md).

## v0.9.0 — Worlds Worth Returning To

A guided first session presents up to three actual offered plans, with reasons and tradeoffs; experienced players can expand to every eligible option. Reading the guide does not advance the game. Returning players can review their last measured choice and follow a recorded relationship lead when one exists. Earlier unmeasured years are not invented. Pending or ended lives cannot advance through the guide.

The browser and MCP dashboard use the same revision-bound plan authority. Explicit selection is required for each year, and portable saves retain the underlying evidence. This is a guided playtest, not evidence of public adoption or retention.

[Guided first-session qualification](reports/guided_first_session_v0.9.0.md)

## v0.8.0 — Meaningful Life Paths

One deliberate year at a time. Choose education or a non-study year in eligible windows, career effort, household budgeting, healthy routines, family/friend time, a specific existing contact, rest, or a focused skill. Higher-education focus trades paid work hours for recorded attendance; a degree still requires the actual schooling threshold. Budgeting reduces discretionary costs rather than inventing money. Targeted contact time can improve the other person's recorded trust and creates a source-linked memory without inventing a relationship.

The year-plan view now includes measured before/after outcomes and recent evidence, with a separate ancestral history after succession. Previous unmeasured years are not reconstructed. A matched-seed five-year experiment distinguishes career, health, budget and directed trust outcomes. These are fictional, observed whole-year changes, not guaranteed outcomes or exclusive causal attribution.

[Meaningful Life Paths evidence and limits](reports/meaningful_life_paths_v0.8.0.md)

## v0.7.1 — Behavioral integrity and standalone installation

Corrects independently reproduced simulation defects rather than adding more systems:

- Family direction and close-kin romantic eligibility; ambiguous legacy ties are conservatively projected, not rewritten.
- Persisted education, stress and other specialist continuity state; recreated Directors and uninterrupted simulations use the same canonical facts.
- Full-year staging with explicit failure and no partial world/event commit. An aborted Director must be rebuilt from the last committed state.
- Recorded milestone recaps and storytelling grants; explicit deed attribution and year-aligned promise settlement.
- Occupational pay, adult living expenses and bounded finance rules; health and social/family choices apply observable interventions. The economy remains a fictional model, not a real-world forecast.
- Standalone Python wheel with canonical catalogs and stylesheet, CLI/MCP entrypoints and actual installation smoke tests.

See the [behavioral audit correction report](reports/behavioral_integrity_v0.7.1.md) for evidence, changed expectations, compatibility limits and reproducibility commands. Historical events and accumulated legacy counts are not retrospectively rewritten. New simulated futures can diverge from older releases by design.

## v0.7.0 — Player-owned worlds · public playtest

- **Open and play:** simplified mobile-first browser onboarding, one-tap random world, optional seed, explicit recovery from interrupted decisions. No terminal or GitHub required for a shared browser pilot once opened.
- **Portable saves:** download a versioned, checksum-verified copy of active and paused fictional worlds directly to your device, restore only to an empty account, then continue at the exact saved revision. The checksum detects accidental corruption; it is not a signature proving gameplay history. Files are not encrypted.
- **Player control:** the browser can erase its own active and paused game records only after typing a confirmation at the current revision and with no pending action. Export first if you want to keep the world.
- **Plan the year:** inspect the actual character's circumstances, aspirations, education, occupation, and skills; choose a specific offered plan with visible tradeoffs. Rest and recovery, family priorities, career pushes, and eligible skill development use the actual simulation and report observed results. No outcome or career promotion is guaranteed.
- **Bounded public pilot:** the shared runtime admits up to 100 players and caps expensive/mutating requests per owner per hour; previous worlds can continue. Browser and MCP use one committed save. No automatic time advancement.

[Public pilot guide](reports/public_pilot.md) · [Portable save specification](integrations/sites/native/PORTABLE-SAVES.md) · [Native installation](integrations/sites/native/README.md) · [Plugin submission preparation](integrations/sites/native/submission-draft/README.md)

**Distribution limitation:** OpenAI's personal-account Sites plugin cannot currently be shared directly with unrelated ChatGPT accounts. Public browser access and public-directory MCP permission are separate. The public-directory submission draft is not an installable approved listing; a real authenticated second-user test is required. Eligible players can still deploy and install their own native Site privately.

## v0.6.2 — Living Relationships and Dot-native playtest

- **Conversation as gameplay:** ask about a contact's recorded past, their traits, trust, affection and existing beliefs about the player.
- **Consequential relationships:** appreciate someone, apologize for a recorded hurt, make a next-year promise, keep or break it, or offer bounded fictional financial support. Missing a promise changes trust; death closes an impossible commitment without blame. Each consequence links to its source event.
- **Family legacy:** inspect recorded family connections, replay evidenced memories, pause/resume lives and continue as a living heir. Family history is preserved rather than regenerated.
- **Native ChatGPT dashboard:** relationship scenes, exact decision controls and family tree through standard MCP Apps resources and optional ChatGPT entrypoints. Client support varies.
- **Same life everywhere:** authenticated native Sites hosting runs the original Python simulation through a pinned WebAssembly runtime. No separate Python runner needs to be online for successful native turns. The browser and MCP tools share one committed save; stale and competing decisions are refused.
- **Opt-in recaps:** a cursor-based read-only world update feed is available for player-requested Dot schedules. Automatic aging and unrestricted event-webhook delivery are not enabled.

| Play path | Supported experience |
|---|---|
| ChatGPT / Dot voice and chat | Read your committed life and explicitly choose a listed decision using the connected Site plugin. |
| Native Sites browser | Sign in with ChatGPT; start, continue, inspect contacts and family, and make decisions with the same save. |
| Standard local MCP | Use the local playtest server and its separate player-owned SQLite save. |
| Local terminal / full MCP | Run the broader original local simulation and its optional narration tools. |
| Legacy signed Sites bridge | Optional older owner-only configuration using an independently available Python runner. |

**Start here:** [Native Sites deployment (recommended)](integrations/sites/native/README.md) · [Local MCP playtest](integrations/chatgpt/README.md) · [Living Relationships design and evidence](reports/living_relationships.md) · [Legacy runner bridge](integrations/sites/README.md)

Every fresh installation starts empty. No personal saves, account-specific deployment identity or private keys are included. This is an interoperability **playtest**: the engine and hosted interactions have been tested, but cross-account shared-plugin installation, native UI availability on every client, secure MCP push events and public-scale operation are not qualified. Hosting availability and quotas depend on ChatGPT Sites. No claim is made that simulated personalities predict real human behavior.

## Previous interoperability releases

- v0.6.1: native Sites engine, playable browser client, shared-save and isolation controls, pinned runtime builder.
- v0.6.0: signed, revisioned owner-private Sites transport with Python runner; [original evidence](reports/sites_interop_v0.6.0.md). The legacy bridge still functions, but it is no longer the recommended hosted path.

## What's fixed in v0.5.3

- **Family changes stay in sync with the story.** During an active prison sentence, the game skips the family simulation before it can add unrecorded children or marriages. Normal family simulation resumes when the sentence ends. Family events already recorded before a conviction in the same turn still count.
- **Existing saves remain readable.** Historical records are not rewritten. A 61-turn MCP replay and four regression tests verified the fix, including a saved handoff to the next generation.

## What's fixed in v0.5.2

- **MCP choices do what the menu says.** Submit an exact menu label to use the listed category and intensity. For example, “Spend time with friends and family” stays Social when offered as Social, and “Tend to health” uses the offered strength. Other prose still goes through the intent parser.
- **The story cannot randomly announce a first child.** A birth now comes from the family simulation, which creates the child and links them to the family tree. A real birth can stop an MCP turn so the player can respond. Existing saves remain compatible; historical text is not rewritten.
- **Includes the v0.5.1 fixes.** Career focus shows the actual tradeoff, wedding entries refer to recorded marriages, and memoirs give life events priority over repeated choice labels.

**Playtest:** 64 years through the MCP interface, all nine exact menu selections checked, a server restart, a separate parent-to-child handoff, and 64 full simulated lives. See [release notes](.github/RELEASE_NOTES.md).

## Tested verification (fresh clone)

**Previous qualified release v0.17.0:** 1,991 Python regressions on each of 3.11 and 3.12; five isolated and five repeat master jobs passed. [Exact master CI](https://github.com/AnubisQuantumCipher/aetherweave-open/actions/runs/51372140243) and [strict release admission](https://github.com/AnubisQuantumCipher/aetherweave-open/actions/runs/51378532155) are the qualified evidence for the published tag. The controlled ten-handoff campaign, installed wheel and separate bounded component proof are reported in [Enduring Generations](reports/enduring_generations.md). Older counts below are historical.


The v0.10.0 qualification recorded **1,616 local pytest cases passed**; see the [dated qualification report](reports/dot_native_qualification_v0.10.0.md) for exact transport evidence and unqualified surfaces. These are tested behaviors, not a proof of whole-system correctness or calibrated human-life realism. The current release must pass its own gates; do not treat historical counts below as current results.

The v0.7.0 combined Debian regression run passed **1,536 tests**, no skips or failures, with one dependency deprecation warning. The real 79-year MCP lifecycle and heir continuation, 16 exact native reference checkpoints, portable restore and erase refusal controls, concurrent pilot admission, contextual plans and browser/dashboard bridge tests passed. These are local qualification results; public plugin directory approval and second-account onboarding are not claimed.

The v0.6.2 local Debian regression run passed all **1,526 tests**, with one dependency deprecation warning and no skipped tests. Native Worker replay, browser/MCP isolation, relationship causality, family tree and dashboard host-bridge checks also passed. See the [design and evidence report](reports/living_relationships.md).

The v0.6.0 public snapshot passed all 1,516 inherited game tests in a fresh macOS ARM64 environment, and the separate ChatGPT/Sites tests passed; see [interoperability evidence](reports/sites_interop_v0.6.0.md).

The following are the project’s established verification commands. GitHub Actions
(`.github/workflows/ci.yml`) runs the test suite, the SSOT property
invariants, the deterministic sim smoke, the strategy harness, and an MCP
tool-registration self-check, plus the local and native Sites integration checks. Review the actual CI result for the release you install.

```bash
cd /path/to/aetherweave
uv sync

# Full test suite — tests across unit, integration, property (hypothesis), sim, UI snapshot, MCP, autoplay, SSOT invariants.
uv run pytest -q

# Property invariants — 11 SSOT contracts × 6 seeds = 66 cases.
uv run pytest tests/property/test_coherence_invariants.py -v

# Headless smoke — 2 deterministic lives, 30 years each, fixed seed.
uv run aetherweave sim --lives 2 --years 30 --seed 1729

# 20-life strategy sweep + balance report under reports/audit_<seed>.md.
uv run aetherweave audit --seed 500

# Single-life harness (5 strategy bots, CSV + outliers).
uv run python -m scripts.sim_harness --lives 10 --seed 123 \
    --strategies family,career,risk,hedonist,balanced

# New life + interactive TUI.
uv run aetherweave new --seed 42
uv run aetherweave list
uv run aetherweave play <id>

# After death — continue as a child (carries world state + inheritance).
uv run aetherweave continue <deceased_id> --as-child <child_id>

# God-view browser over every saved life (read-only postmortems + lineage tree).
uv run aetherweave god

# Memoir + viz exports.
uv run aetherweave export <id> --memoir
uv sync --extra viz
uv run aetherweave export <id> --viz       # writes life curves, timeline, family tree
```

> "Good" and "bad" emerge from your reflection and the ripples — not developer labels. Bold plays can win spectacularly or fail catastrophically. Consistent investment compounds realistically (family, skills, health, reputation). The world and NPCs live autonomously.

Inspired by the best of BitLife (addictive "one more year"), Crusader Kings 3 + Dwarf Fortress (systemic emergence), Stanford generative-agents memory research, and the Tamagotchi / Animal Crossing offline-progress school — with a player-owned simulation and explicit verification goals. No whole-system formal verification is claimed.

---

## SSOT — structured state is the single source of truth

Every narrator, every agent, every prose surface speaks from the same structured world. A `LifeContext` derived from `WorldState` (status: free / incarcerated / hospitalized / retired / unemployed / deceased, driving cause, remaining sentence, allowed event categories, suppressed agents, forced-zero income, growth factor) gates every per-tick decision in the Director. The classifier, finances, location, sentence ledger, narrator, and achievement notifier all read it.

This means:
- The Director's tick filters agent output by `allowed_event_categories` — an incarcerated protagonist cannot get marriage events or skill milestones.
- `get_canonical(life_id)` returns the SSOT prose every client (Grok, Claude, the TUI) sees. There is no "free drug lord" / "incarcerated arsonist" drift between universes.
- Every `Event` carries an `origin=` provenance string (`agent:coherence`, `authored`, `rule:engine`, etc.) — invariant 7 enforces zero `legacy` origins in 66 property cases.
- Achievement ribbons are idempotent on the persisted `earned_ribbons` set.
- Finance physics is explicit: 5%/yr passive growth above the $100K floor, 30% asset forfeiture on caught crimes (robbery, fraud, embezzlement, drug_kingpin, cartel, human_trafficking).
- Supported local writers coordinate with POSIX flock and an exact snapshot hash comparison; native hosted writers use revisioned commits. Neither is a guarantee for unsupported clients or old-version writers.

The 11 invariants under `tests/property/test_coherence_invariants.py`:
1. Incarcerated status silences freedom-coded agents
2. Deceased protagonist emits zero events
3. `earned_ribbons` set is unique
4. Prose faithfulness — structured state matches narration
5. `investment_growth_factor=0` produces no growth
6. Sentence ledger ticks consistently (`sentence_year_of_term ≤ sentence_total_years`)
7. Every event has a non-`legacy` origin
8. Same seed → bit-identical event-log across two runs
9. Age/clock coherence — the clock advances exactly 1/tick, every event carries its tick's year, derived age stays in human range
10. Lineage pointer integrity — every graph edge and FamilyTree pointer resolves; parents/children maps are exact inverses
11. Death-state gating — the fatal tick leaves `death_year` stamped, status `deceased`, occupation cleared, income zero

Invariants 9–11 are regression-derived: each pins a bug class observed in live diagnostic sessions (age drift, lineage indexing, death-screen desync) so the contract grows from evidence, not just design intent.

---

## Historical author-mode experiments (not a supported play authority)

The repository retains experimental rule-based author classifiers and an optional model fallback for compatibility and research. They contain 282 pattern matchers, and the optional model fallback has its own bounded output rules; those bounds are not a universal guarantee for every regex classification. Some experimental events are descriptive rather than full structured state transitions.

The unsafe old `author_event` endpoint is no longer registered as a normal MCP tool; the terminal's custom-input screen selects an exact offered label or category rather than interpreting arbitrary prose as a committed life event. Use `year_plan` and `play_planned_year` for canonical conversational play. Ordinary queries never advance years.

---

## What's shipped (v0.5.0)

**Core simulation**
- Pydantic v2 strict models (`Character`, `WorldState`, `HealthState`, `CareerState`, `RelationshipGraph`, `ReputationVector`, `FamilyTree`, `TraitVector`, `LifeContext`).
- Seeded, category-isolated RNG — same seed + same action sequence → bit-identical core `WorldState` (LLM prose excluded from equality).
- Pure rules under `simulation/rules/*` — career, health, mortality, finance growth, finance forfeiture, skills.
- Gompertz–Makeham-inspired mortality with multiplicative modifiers from vitality, stress, chronic conditions, a bounded net-worth proxy for adults, and lifestyle hazard ratios. This is fictional game calibration, not a validated actuarial model.
- Annual earnings come from the eligible occupation’s recorded wage, with explicit legacy-unit handling and bounded hospital/study adjustments; a Mincer-style helper does not independently conjure a second annual salary. Essential and discretionary costs, debt and savings use simplified fictional rules, not a validated economic model.
- 68 data-driven event templates + 282 author-mode pattern matchers (27 built-in + 255 across 10 domains) + cultural-event catalog.
- Consequence + ripple system with short / medium / long trackers and reputation vectors that bias future rolls.

**44 specialist agents (Director-orchestrated)**

Core: `world`, `biology`, `career`, `social`, `family`, `event_curator`, `memory`, `consequence`, `coherence`, `achievement_notifier`. The separate narrator and legacy evaluator are not annual registered specialists.

Life-stage + skill: `education`, `skill_ladder`, `aspirations`, `mentor`, `children_growth`.

Health + mental: `stress`, `therapy`, `grief`, `funeral`, `health_screening`, `substance`.

Social + relationships: `dating`, `wedding`, `religion`, `cultural_event`, `pets`, `volunteer`.

Career + finance: `finances`, `crime`, `travel`, `hobbies`, `career_catalog`, `fame`.

World shocks: `pandemic`, `news`.

Depth systems: `npc_background` (the world ages/marries/dies around you), `emotion` (7-axis Plutchik mood), `coping_cascade` (break → addiction/withdrawal/workaholism → real costs → recovery), `secrets` (CK3 kompromat: uncaught crimes resurface), `habituation` (deeds ledger — what you DID, never decays), `inner_voice` (the council in your head — traits/mood/bloodline/ghosts argue in the prose), `clock` (visible ticking countdowns), `fog_of_self` (subjective self-image), and `npc_cognition` (NPC perceptions).

The Director derives `LifeContext` at the top of every tick, attaches it to the world transient, and filters each agent's output through `allowed_event_categories`. Suppressed agents skip entirely. `coherence` always runs.

**Beyond the agents** — a Quality-Based Narrative storylet engine (Fallen London: events gate + grant named qualities, unlocking multi-year arcs), pre-simulated world history (named historical figures + three-generation ancestry whose traits blend into you), a checksummed tombstone (integrity diagnostic, not cryptographic proof of authenticity), aspiration milestone trees, and Total Recall (the LLM-player reaches back across decades into a memory store inspired by the recency, importance and relevance retrieval approach of Stanford generative-agent research. Reflections and subjective recall are separate from canonical event evidence; optional model-generated summaries are not verified facts).

**SSOT contract**
- `LifeContext` 6-tier priority: deceased > incarcerated (dominant conviction = longest-remaining caught crime) > hospitalized (chronic condition with severity ≥ 0.5) > retired (age ≥ 67) > unemployed > free.
- `canonical_summary(world)` — deterministic prose derived purely from structured fields.
- `invariants_ok` flag + violation list on every `get_canonical` call.
- 11 property invariants × 6 seeds = 66 cases enforce the contract.

**Family + legacy + god-view**
- Multi-generation parentage, marriage, children (`models/family.py`).
- `continue` CLI continues as a child; prior event_log, macro_events, characters, graph preserved.
- 70 data-driven legacy ribbons in `data/legacy_ribbons.yaml`. Unknown criteria fail closed.
- God-view lineage tree + per-character memoir affection bands.

**LLM (optional, sovereign, defensive)**
- `llm/client.py` — `NullLLM` primary. OpenAI-compat lazy client for Ollama / LM Studio / xAI Grok.
- `llm/intent.py` — natural-language action parsing → strict `ActionIntent`. Rules-first heuristic fallback so the LLM is never load-bearing.
- `simulation/llm_classifier.py` — author-mode prose fallback when patterns don't match. Hard clamps on karma + severity.
- NarrativeWeaver uses templates first, LLM as flavor seasoning only.

**UI (Textual, dark mythic theme)**
- Live dashboard, decision screen with menu + free-text custom actions + preview.
- Postmortem screen (vital arc + chapters + ribbons + reflection + lineage tree).
- God-view browser over every saved life (read-only).
- 8-template new-tie title pool with weaver-side dedup.

**Exports**
- Memoir (`exporters/memoir.py`) — 5 chapter narratives via `NarrativeWeaver.chapter_summary`, print-friendly Markdown.
- Viz (`exporters/viz.py`, gated on `viz` extra) — life curves, event timeline, ASCII + matplotlib family tree.

**Challenge modes**
- 7 starts in `data/challenges.yaml` (different trait baselines, era weights, career sectors).

**Auditor (internal balance subagent)**
- `aetherweave audit --seed N` runs the 20-life 4×5 strategy sweep and writes `reports/audit_<seed>.md` with descriptive cohort flags, explicit ribbon evaluation coverage and reproducible award witnesses. Missing awards are not proof of unreachability; an evaluator failure aborts the report. Older 20-ribbon audit files are historical snapshots, not today’s 70-ribbon coverage or population calibration.

**Local authority surface**
- The 34 registered full local MCP tools are stdio-only. Canonical reads do not write; a selected, current offered plan commits one year with explicit confirmation. A separate revision-bound, confirmed heir continuation preserves the deceased source world and refuses duplicate continuation. Internal compatibility helpers are not registered public authority.
- HTTP/OAuth and remote launchd installation are disabled; the legacy automatic ticker does not progress a world.
- A deliberate human selection in the terminal may use the separate five-year fast-forward control. It is not the Dot-native single-year contract.
- The full local MCP, private SQLite playtest and authenticated native Sites are separate storage/transport surfaces.
- Tombstone v2 and legacy v1 verification check content integrity only. There is no authenticated signature claim.

**Testing discipline**
- Tests across unit, integration, property (hypothesis), sim harness, UI snapshot, MCP, autoplay, SSOT invariants.
- 5 strategy bots (family_first, career_climber, risk_taker, hedonist, balanced). The harness records restricted-life recovery substitutions and measures committed state after each year.
- The balance audit compares eight descriptive fields on a repeated sample; exact-state regressions provide separate continuity evidence.
- Concurrency and fail-closed transaction tests for supported local and hosted paths.

---

## Architecture (high level)

```
Player (explicit offered action) <-> terminal / local MCP / hosted browser and compatible ChatGPT tools
          |
          v
Director (orchestrator, LifeContext gate, coherence, LLM budget)
  | rules (pure)          | 44 agents (registered specialists)
  v                       v
Core Simulation (seeded RNG, health/aging, career, graph, ripples, family, world)
  + LifeContext (status / driving cause / sentence / allowed categories / suppressed agents)
  + Consequence (short/med/long trackers + reputation vectors)
  + Persistence/Memory (hierarchical: context, episodic, semantic, reflection)
  + Narrative Weaver (templates + optional LLM + canonical_summary)
  + AchievementNotifier (idempotent on persisted earned_ribbons)
          |
          v
Optional LLM (lazy OpenAI-compat: Ollama primary, xAI/Grok, Null fallback)
          |
          v
Persistence: local POSIX lock + snapshot compare/atomic replace; private SQLite or hosted revisioned database
```

The default rule-driven path is deterministic for the tested inputs and ruleset. Agents enhance with proposals, autonomous evolution, and prose. Optional model-backed narration, classification, importance and reflection require separate qualification and can be nondeterministic. The SSOT is the contract that keeps every layer honest.

---

## Development & contributing

See `AGENTS.md` for the full extension contract — adding a new agent / event pack / ribbon / challenge mode / author-mode pattern domain, SSOT invariants, balance discipline, and the harness + auditor protocol.

**Local dev**:
```bash
uv sync
uv run aetherweave --help
uv run pytest -q
uv run aetherweave audit --seed 500
```

**Historical exploratory roadmap (post-0.5.0, not current commitments):**
- Historical exploratory ideas are not commitments; prioritize core-world coherence.
- Plugin loader for event packs + ribbons.
- Historical eras (medieval, industrial, near-future) as data-only swaps.
- Optional vector-cosine semantic memory.
- Native client experiments would require a qualified transport; legacy SSE hosting is retired.

**Testing mindset**: Test directed counterexamples and reachability alongside property tests, full-life harness with strategy bots, determinism + concurrency, no fabrication (every claim backed by run output + seed + choices).

---

## Ruleset and persistence compatibility

New lives use ruleset schema version 2. Explicit historical reproduction can
use `create_initial_world(..., ruleset_version=1)`; do not silently reinterpret
historical outputs. Hosted/private MCP upgrades only the staged copy on a
player-authorized next-year commit. Earlier committed records and paused lives
remain unchanged. The terminal likewise upgrades on a deliberately selected
offered plan or explicit step, not when inspecting a saved world; typed menu
input must match an offered category or label rather than free prose.
A separately selected five-year terminal fast-forward is a human control, not
a supported Dot action.

Local JSON persistence uses a stable POSIX advisory flock guard and exact
snapshot hash comparison before writing, a unique temporary file, fsync and
atomic replace. Authoritative world discovery reads the world directory rather
than trusting an older manifest index. Corrupt snapshots are reported, not
silently treated as absent. Never delete a lock guard to resolve contention.
Network filesystem semantics, Windows behavior and concurrent writers from
older application versions are not qualified. Hosted/private SQLite paths have
their separate ownership and revision gates.

## Data & privacy

Local CLI/TUI saves live under the platformdirs data directory (for example `~/Library/Application Support/AetherWeave/` on macOS); the private local MCP playtest uses a separately configured SQLite database. Native Sites store player-owned fictional records and request/admission counters in the hosted database, under platform access and retention policies. Portable exports are plaintext files, with checksums for accidental corruption rather than authenticity or encryption. The default local rules engine needs no remote LLM. Optional model/embedding providers may receive fictional context when explicitly configured. No dedicated analytics or tracking service is intentionally integrated into the simulation; this does not promise that ChatGPT, hosting, network, or external model services retain no operational logs, account data, messages, or memory. Erasing a game does not erase copies held elsewhere. See the [Sites guide](integrations/sites/native/README.md) and [Dot platform research](reports/dot_native_research_v0.10.0.md) for platform boundaries.

---

## License

MIT. Open for sovereign use and extension.

---

## Browser preview (textual serve)

For a release installation, download and verify the official GitHub wheel as described in the [player quickstart](docs/player-quickstart.md). The unrelated PyPI project named `aetherweave` is not this game.

Drive the TUI from a browser tab instead of a terminal. AetherWeave exposes a packaged `aetherweave-web` entrypoint that wires the right app target through [`textual-serve`](https://github.com/Textualize/textual-serve).

`textual-serve` is an optional dependency — pull it in via the `web` extra:

```bash
uv sync --extra web                    # if you're using uv
# Release users already have the web extra via the player quickstart.
pip install textual-serve              # direct install
```

Then launch:

```bash
aetherweave-web                        # packaged console script (pinned app target)
uv run textual serve aetherweave       # or invoke textual-serve directly
```

If the extra isn't installed, `aetherweave-web` fails closed with an install hint and exits 2 — it does not silently fall through to a missing binary.

Note: `textual serve` is single-player and server-side — one browser session per process, and the simulation runs on the host machine. Spin up another instance if a second pair of eyes wants to watch a different life.

---

## Conversational and local MCP

For phone or regular ChatGPT play, see the [Native Sites deployment guide](integrations/sites/native/README.md).
Its browser and compatible installed plugin use the same hosted save.
The [private local MCP playtest](integrations/chatgpt/README.md) uses its own SQLite save and the guided one-year interface.
These are different storage surfaces; transfer state using supported portable saves, rather than assuming that local TUI and hosted worlds are shared.

### Local rules-engine clients (stdio only)

Install the optional MCP dependencies from the official source checkout or [verified GitHub wheel](docs/player-quickstart.md); do not install by package name from PyPI:

```bash
uv sync --extra mcp
# Release users already have the MCP extra via the player quickstart.
```

Configure a local MCP-compatible client to launch `aetherweave-mcp` over stdio:

```json
{
  "mcpServers": {
    "aetherweave": { "command": "aetherweave-mcp" }
  }
}
```

This is a single-player local authority boundary, not a public multi-user service. Do not expose it by reverse proxy, remote HTTP, or a tunnel. Inspect the registered tool list and use canonical reads, the offered year plan and its explicit commit operation; do not use author-mode or autonomous background ticking as a conversational shortcut. The legacy implementation may contain internal compatibility helpers which are not part of the supported MCP authority surface.

The installed entrypoint is exercised with its self-test and regression suite; actual mobile or remote clients are qualified separately. See the [private and hosted playtest guides](integrations/chatgpt/README.md) for the voice-friendly tools.

---

## Notes on the `computer-use` MCP

The Anthropic `computer-use` MCP is a separate process spawned by your local client (Claude Desktop or Claude Code). It's not part of AetherWeave and AetherWeave does not need it.

If it disconnects:
1. Open **System Settings → Privacy & Security → Accessibility** and confirm your client is listed + toggled on.
2. Do the same under **Screen Recording**.
3. Restart your client.

AetherWeave uses structured tool calls, not pixel control. The local stdio server is distinct from the hosted playtest; general remote client compatibility is not claimed.

---

Welcome to the Weave. What will you make of your one life?

### Verifying Shared playtest changes locally

Use a disposable test home with the existing development environment.
Run `python -m pytest tests/test_shared_playtest_controls.py tests/test_shared_contact_topics.py tests/test_shared_year_summary.py tests/test_life_action_transport_v024.py` with `PYTHONPATH=src`.
The [Site and MCP checks](integrations/sites/native/README.md#shared-playtest-checks-without-a-hosted-account)
exercise stale plans, consent, cancellations, receipts and a restore into a separate synthetic player.
