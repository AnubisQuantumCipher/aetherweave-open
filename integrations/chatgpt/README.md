# AetherWeave — Word Is Bond

[Dot-first player guide and development action contracts](../../docs/word-is-bond.md)

## Private local MCP playtest

This stdio MCP server uses the same Python rules engine. It maintains a separate
single-player SQLite save rather than regular TUI saves. Start the server only
with a new player-owned database, such as:

```sh
python3 -m pip install -e '.[mcp]'
AETHERWEAVE_ALPHA_DB="$HOME/.local/share/aetherweave-playtest/player.sqlite" \
  python3 integrations/chatgpt/server.py
```

Create the containing directory first with private permissions. The stdio
server provides a turn card, explicit start, year decisions, pause/resume,
heir continuation, inheritance and family-offer choices, recap and bounded
event history. v0.6.2 adds relationship contacts and evidence-grounded scenes,
explicit relationship decisions, a recorded family tree and a read-only recap feed. Read-only operations never advance time, and a stale revision
cannot advance it twice. To connect the endpoint remotely you must provide an
independently available, properly authenticated server or OpenAI Secure MCP
Tunnel; this source release includes no personal tunnel or credentials.
For the recommended immediate hosted experience, see [Native Sites](../sites/native/README.md). The older [signed runner bridge](../sites/README.md) is optional.

## Conversational play

Call `relationship_contacts` to choose a known character, then `relationship_scene` with the contact ID and optional memory topic. Only after the player explicitly selects an offered action, use `relationship_interact` with the current revision and exact evidence ID (or null when none applies). The decision commits once without advancing a year. The `family_tree` and `world_updates` tools are read-only; the latter returns a cursor for optional recaps. The dashboard renders actual tool results, including visible provenance, without inventing facts.

## Plan the year

`year_plan` reads grounded context and offered plans without advancing time. `play_planned_year` accepts only the current revision and an exact offered plan ID, and advances one year after explicit player authorization. Age and life-context restrictions apply; the yearly outcome is not guaranteed. Save import/export is browser-specific in the native shared runtime.

The guided view recommends up to three eligible plans and exposes the complete offer list. Its recent outcome and memory lead come only from committed world records. Ask for a guide or a relationship memory without advancing time; explicitly select a specific offered plan to commit a year. An uncertain dashboard action requires refreshing the saved world before offering another decision.


## Dot-native conversations (v0.10.0)

- Ask “What are my choices this year?” Use `voice_plan` for at most three actual eligible choices. For follow-ups use its exact `plan_id` and optionally a known `target_id`; the result explains constraints and current recorded attitudes, not a guaranteed future reaction.
- Ask “What does this person remember from 2038?” Use `relationship_contacts` to identify the person, then `inspect_contact` with that contact ID and `memory_year`; omit the year for ranked recent shared records. No evidence means no recorded qualifying event, not proof nothing happened.
- When the player explicitly chooses a plan, call `play_planned_year` once using its exact current revision and offered plan ID. Do not turn a question into a decision, or describe a pending turn as committed.
- Ask for a life briefing only on request: `life_recap(opt_in=true)`. Keep the returned `next_cursor` and page through `has_more`; on a life/generation switch refresh intentionally. A recurring Dot recap requires separate user opt-in. It should read committed state, remain quiet if no meaningful new event or changed commitment, and never advance time. No scheduled task is created by the game.
- Ask for a life journal: `life_journal` returns a bounded JSON page with evidence indexes and family context. Follow `next_cursor` only at the same committed revision. If stale, start a fresh journal. The browser can download each page. This is fictional history, not a complete restore archive or authenticated record. The checksummed portable save remains the transfer/recovery mechanism.

New lives use simulation ruleset 2. A loaded historical ruleset-1 save
remains readable without rewriting committed events. Read-only plan
previews describe the eligible future corrected rules; the authorized
next-year commit upgrades only the staged copy. Historical records and
paused worlds are preserved. No automatic life advancement is performed.
A save checksum protects integrity against accidental corruption, not
authenticity; prior conversation memories are not the save.

Voice-first means the tool output can be read aloud without a dashboard; transport tests exercise MCP and browser with synthetic worlds. They do not prove every device supports the same tools, actual speech recognition, external account installation, or public retention. See the [official capability research](../../reports/dot_native_research_v0.10.0.md) for the platform boundaries.


### Shared fictional home-readiness ambition (v0.14 playtest)

`shared_ambition_status` reads a recorded agreement; `preview_shared_ambition` takes an actual adult contact ID, positive individual integer-cent savings targets, separate reserves, review and deadline. Record only the exact offered proposal with explicit player confirmation and `shared_ambition_propose`; `shared_ambition_decide` confirms an exact counteroffer or withdraws. Both writes require current revision (and owner epoch for shared hosted Site) and destructive annotations. No real money, transfer, home purchase, automatic aging or forced romance. The bounded participant budget settles only during an ordinary committed annual turn. Reports/qualification distinguish current readiness from historical achievements and device/hosting limitations.


### v0.15 Living Relationships (playtest)
Use `relationship_journey_status` to read the recorded fictional arc; `preview_relationship_journey(target_id, step)` for a known adult non-kin and offered `invite_date`, `commit_relationship` or `withdraw`; and explicitly confirm `relationship_journey_decide(revision,target_id,step,offer_digest)` only after displaying the exact independent engine response. Shared Sites additionally require the current owner incarnation token on writes. Preview and status are read-only; explicit choices never advance the year or change money. One bounded tracked arc, terminal history retained; no marriage, children or automatic romance established by these actions. No real-person claim, universal client qualification or public plugin admission.


### Their own lives and grounding (v0.16 playtest)
Read `npc_agency_status` and explicitly confirm `npc_agency_enable` for one same-year bounded cohort. Actual annual initiative evidence is available through the status and `recorded_event_evidence` query (hosted queries also bind epoch). No implied advances or invented facts. Optional `AETHERWEAVE_MCP_READ_ONLY=1` deployment configuration blocks MCP writes; browser review is a distinct authenticated request, not proof of human presence. In trusted local stdio, a read-only process does not imply browser access to its local file. The ordinary default still requires explicit exact choices. Physical devices, public plugin admission and independent retention remain unqualified.

## v0.17 Enduring Generations

The [published release](https://github.com/AnubisQuantumCipher/aetherweave-open/releases/tag/v0.17.0) qualifies bounded compressed checkpoints and revision renewal in the shared native browser, not the older private stdio save transport. See [qualification and limits](../../reports/enduring_generations.md). In v0.17 the local stdio history query was bounded to the most recent 256 events; in v0.18 an explicit year searches the bounded full log. use the offline campaign archive for explicit older evidence.

## v0.18.0 — A Life Worth Returning To

Install the supported MCP 1.x transport using the declared extras or lockfile. The revised guide and voice response supply a short, grounded next moment: a named contact, actual recent initiative, or a recorded promise due before the next year. Read exact-year memories with the recorded actor and participant roles; use `inspect_contact` to distinguish source-linked trust changes from unrecorded causes. Read `relationship_journey_status` for actual eligible invitation contacts; eligibility never guarantees consent. Every mutation still requires an explicitly selected current offer. [Independent synthetic player evidence](https://github.com/AnubisQuantumCipher/aetherweave-open/blob/master/reports/independent_player_v0.18.0.md). Human player and device evidence is separate.

## v0.19.0 real-world playtest readiness

Use the [player quickstart](../../docs/player-quickstart.md) and official GitHub wheel; bare package-name installation resolves a different PyPI project. If the dashboard is missing or unsupported, ask the same plugin for the committed card in plain text. A standalone dashboard can explicitly load a saved life after host initialization; no year advances. Do not retry a potentially committed action without reading the current revision. Contact eligibility is drawn from actual engine prerequisites. The local fixture and browser emulation do not prove phone voice or another account installation.

## v0.21.0 — Living Choices

Normal MCP status, recap and returned playing cards hide the old generic
year-choice menu. Use `voice_plan` for up to three actual offers, optionally
filtered by focus or contact, and `year_plan` for all offers. Confirm the
exact plan via `play_planned_year`. No read advances the simulation.
Contact eligibility includes recorded ages and specific reasons. The stored
classic cards and old explicitly selected compatibility actions remain
unchanged. This is a presentation change, not a new financial/family schema.

## v0.20.0 — The Living Chronicle

show_life_card, family_tree, relationship_contacts and
relationship_scene are ordinary structured reads without UI attachment.
chronicle_summary(view) supports **life**, **family**, **threads** and
**finances** in text/voice; render_chronicle(view) returns identical committed
facts with an optional read-only MCP Apps resource. open_dashboard explicitly
opens the previous full dashboard. Each Chronicle view is a separate inline card requested in conversation.
Its sole refresh control reads the displayed view. The Chronicle never calls a mutation tool,
and the browser/stdio/hosted authority and recovery contracts are unchanged.
Legacy money is labeled as rounded display values; current canonical money
uses exact cents. Family edges are the existing bounded authoritative kinship
projection, not inferred marriages. Threads record past and open obligations,
not predicted outcomes. No new schedule or notification policy is introduced.
Physical device rendering remains a separate qualification gate.

### Intent & Consequence (v0.22.0)

When the player expresses a compound objective, use the read-only
`voice_plan` objective and constraint arguments (for example
`objective="home_savings", constraint="protect_stress"`), compare the
actual offers, and distinguish the prior measured result from a forecast.
A named relationship objective may use `contact_name` or an exact
`target_id`; do not guess when multiple names match. Dating or shared
home-readiness uses the existing independent preview tools after
eligibility. A discussion does not enroll, commit, purchase, or advance
the world. Only an explicitly confirmed exact offered plan and current
revision can commit the next fictional year.


### Living Moments (v0.23.0)

For an outing such as “go to the gym, eat a healthy dinner, then see a movie,”
resolve the exact known contact with relationship_contacts/inspect_contact.
Read living_moment_status for the bounded activity catalog and existing
records. Call preview_living_moment with target_id, ordered activities
(gym, healthy_dinner, movie, walk, coffee, museum, cook_together, study, park),
mode (social or date), and budget_cents (the maximum fictional cents; player
pays for both). Present the precise price, duration, independent response
and any suggested alternative. A preview is not consent or an event. Only
after explicit confirmation use living_moment_decide with the same exact
arguments, current revision, offer_digest, and the hosted epoch where required.
A refusal or alternate suggestion does not spend money or complete the outing.
A new alternate agenda requires its own preview and confirmation. No age/year
advances; never invent a venue, meal, activity, feeling, or relationship
status. Read the committed receipt and living_moment_status for actual results.


### Living Intentions (v0.24.0)

Say what you want to accomplish naturally. The client should call
`life_action_catalog` to discover real mechanics and context, then use
`preview_life_action(kind, parameters)` to preview a supported structured
request. For example:

- Everyday: `{"kind":"everyday","parameters":{"actions":[{"kind":"exercise","subject":"","minutes":45,"amount_cents":0},{"kind":"rest","subject":"","minutes":60,"amount_cents":0}],"budget_cents":0}}`.
  Catalog subjects apply to practice, hobbies, asset purchases, job
  applications and exact gifts. For `gift_support`, subject is the known
  adult contact ID and amount_cents is the exact fictional amount (max $10,000);
  both balances post to the identity-linked journal. A gift does not buy affection.
  For `recreation`, use a plain activity label such as tennis or knitting in
  subject, 15–480 minutes and amount_cents=0; the engine records a generic
  recreational session with bounded stress effects, not specialist skill,
  equipment access, achievements or interpersonal results. The engine records actual measured effects, not a new degree,
  an extra year's salary, a legal property title or automatic relocation.
- Journey: first ask `travel_preferences(target_id, scope)` for the contact's
  current model-derived choice, then preview kind `journey` with
  `target_id`, `days` (1–30), `scope` (local/domestic/international),
  `mode` (solo/social/date), and exact `budget_cents`. Solo uses your own ID.
  Work leave, study, health, finances and consent can affect the result.
- Proposal: preview kind `proposal` with the known adult `target_id`. The
  NPC can decline; acceptance establishes engagement evidence, not marriage
  or joint ownership.

Present actual conditions, quotes and tradeoffs. Only after explicit
confirmation call `life_action_decide` with the exact kind, parameters, offer
digest, revision and hosted epoch where required. Read the receipt after
commitment; never assume a preview is a completed event. A new or alternative
plan requires a fresh preview. For other requests, use existing offered
annual plans, relationship interactions, outings and shared-goal tools.
Do not silently substitute a different action or invent unsupported facts.
