# Native Sites playtest

Run the original AetherWeave simulation directly inside a ChatGPT Site, without a continuously running Mac, Python server or external runner. The browser interface and Site-created MCP plugin use the same authenticated, Site-scoped player identity and revisioned D1 save. Each new player starts empty. The deployment does not contain any saved worlds, credentials or private account identities.

## Build from source

Requires Node 22+, Python 3, and Internet access for pinned Pyodide dependencies.

1. In this directory, run `npm ci --ignore-scripts`.
2. Run `python3 build.py`. It checks every upstream input against SHA-256 pins, generates static WASM assets and packages only enumerated source files from this repository. It refuses to overwrite an existing build.
3. Run `node test.mjs` and `node test-ambient.mjs`. This performs exact synthetic-game checkpoint comparisons, independent player isolation, duplicate/concurrent decisions, and browser/API interoperability using Miniflare.
4. Create a fresh ChatGPT Site with Worker hosting, then run `node configure.mjs <your-fresh-site-project-id>` here. The generated `dist` is the deployment artifact; it contains the Worker, schema, and hosting manifest. Use the official Sites publishing workflow to publish the new Site. Never reuse another player's project ID.
5. Open the Site, sign in with ChatGPT, and start a new life. If the Site-generated MCP plugin is available in your ChatGPT account, install/connect it and use it in conversation rather than creating a second save.

The release template does not require a runner key, tunnel or extra paid server. ChatGPT Sites access, sharing, availability, quotas and plugin installation are governed by the platform. A Site-created plugin is initially private to its owner; installation by arbitrary other accounts is **not yet qualified**. A separately deployed owner-only shared playtest exists, and the self-deploy recipe remains a fallback. Do not promise unlimited free hosting. As of December 22, 2026, [official Sites usage and cost documentation](https://learn.chatgpt.com/docs/sites/usage-and-cost) describes a free hosting window through January 31, 2027, followed by planned charges above account-specific monthly allowances. Database-backed Sites have a base cost plus storage and traffic; app request limits are not platform billing limits. Recheck current account usage and terms before broadening a hosted playtest.

### Boundaries
The v0.13 release uses exact cent balances and checked fictional financial operations. Historical active/paused archives remain raw on read or unchanged restore; staged financial mutation migrates only its active world. See [migration and authority evidence](../../../reports/financial_authority_v0.13.0.md).
The game engine is the source of truth. No action is executed without an explicit decision. A successful turn commits exactly one next revision. If interrupted, `retry_pending` can retry the same current pending job without creating another. Unsupported guest identities, stale revisions, cross-player job IDs and anonymous/cross-origin browser writes are refused. This playtest has finite revision and checkpoint limits; it is not an unlimited-scale production service. The web page offers a guided first session and returning-player review, not the full terminal UI.

### Dependencies and licenses
The build downloads upstream Pyodide 0.27.7 (MPL-2.0, with bundled CPython and third-party components under their respective licenses), official wheel artifacts, and Miniflare test dependencies using the pinned npm lock. The build script modifies loader behavior locally to use static Worker modules; no upstream binaries or patched loader source are checked into this repository. Retain upstream license notices and comply with their terms if redistributing a built runtime. See [Pyodide repository and license](https://github.com/pyodide/pyodide/tree/0.27.7) and [CPython license](https://docs.python.org/3/license.html). AetherWeave's own source remains MIT.

## Living Relationships

Use Relationships in the browser or `relationship_contacts`, `relationship_scene`, and `relationship_interact` in ChatGPT. Read a contact’s available decisions, then explicitly authorize one using the exact current revision and evidence ID. A conversation read never changes the save. A committed relationship decision does not advance time.

## Dot-native play and opt-in recaps

The plugin exposes a standard MCP Apps dashboard with optional ChatGPT sidebar/thread entrypoints. It uses the same tools as the conversation and browser. Availability depends on the ChatGPT client and account. Ask your Dot to show your family tree or read a contact’s scene. Ask for a periodic recap only if desired: read `life_recap` with explicit opt-in and remember the last confirmed next_cursor for the same life; do not advance time or duplicate notices. Hosted MCP Events webhook delivery is not advertised until callback verification and connection-time address validation can be safely qualified on this host.

## Player-owned worlds and planned years

The browser's checkpoint panel supports an authenticated JSON download and empty-account restore. See [portable saves](PORTABLE-SAVES.md). To erase the active playtest game, export a copy first if desired, type ERASE MY WORLD and confirm while the current revision is still current; pending decisions are refused. This removes the active records, jobs and pilot counters in a single database batch; it does not make promises about service-side retention/backups.

Ask for `year_plan` or choose Plan the year to see actual scenario-specific options with reasons and tradeoffs. Only an explicitly chosen offered plan ID and exact revision may be executed by `play_planned_year`. One year advances; receipts distinguish initial effects from observed whole-year changes. Old menu choices remain available. The guide presents at most three recommended eligible plans by default, with a local expand control for the full list. Returning players can see the last measured outcome and follow a recorded relationship lead, when one exists. Opening a guide or memory is read-only. A pending decision offers only recovery; the guide cannot create a competing turn. Run `node test-guided-restart.mjs` to reproduce two explicit years across a fresh Worker process and durable local D1 save.

The limited shared pilot uses 100 account admissions and 360 expensive/mutating requests per owner per server-clock hour. Direct personal Site-hosted plugin sharing is not supported by current personal-account policy; see [official guidance](https://help.openai.com/en/articles/20001547-hosting-a-plugin-with-chatgpt-sites). Public plugin directory review is a separate process.

Real browser qualification: after building, install the pinned browser-test dependency (`python3 -m pip install playwright==1.62.0`; `python3 -m playwright install chromium`) and run `bash tests/run-mobile.sh`. You may set `AETHERWEAVE_TEST_CHROMIUM=/path/to/chromium` for an existing compatible executable. CI requires the real Chromium mobile and sandboxed MCP Apps resource test. The loopback fixture applies all current migrations, passes exact epoch headers, uses two fixed disposable synthetic identities, and is never a deployed authentication path. It does not prove actual ChatGPT iframe rendering or physical-device voice support.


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

Voice-first means the tool output can be read aloud without a dashboard; transport tests exercise MCP and browser with synthetic worlds. They do not prove every device supports the same tools, actual speech recognition, external account installation, or public retention. See the [official capability research](../../../reports/dot_native_research_v0.10.0.md) for the platform boundaries.

## While you were away (v0.11.0)

The optional hosted ambient journal records small moments on return, using the host clock. It never advances the annual simulation or changes major decisions. Use the browser panel, or the revision-bound `ambient_status`, `configure_ambient` and `collect_ambient` tools from Dot or ChatGPT. See the [ambient guide](AMBIENT-LIFE.md) for caps, pause and restore. No automatic schedule is enabled.


### Shared world-generation guard

Apply the generated migration `drizzle/0002_owner_incarnations.sql` before serving the upgraded Worker. The authenticated read result carries `epoch`; every shared write must use the token actually offered with the decision, along with the required revision or job ID. Browser save routes carry it as `X-AetherWeave-Epoch`; this does not alter the portable file format. Old clients fail closed rather than silently reattaching a stale decision. Refresh and ask the player to choose again. Erasure rotates the generation in the same D1 batch and retains only a minimal owner-to-marker row. Run `node test-epoch.mjs` to reproduce migration, exact backup restore, stale cross-channel requests, owner isolation and conflicting operations in Workerd. Private owner-only signed wrappers have a separate recovery contract and no shared erase route; qualify that overlay separately.


### Shared fictional home-readiness ambition (v0.14 playtest)

`shared_ambition_status` reads a recorded agreement; `preview_shared_ambition` takes an actual adult contact ID, positive individual integer-cent savings targets, separate reserves, review and deadline. Record only the exact offered proposal with explicit player confirmation and `shared_ambition_propose`; `shared_ambition_decide` confirms an exact counteroffer or withdraws. Both writes require current revision (and owner epoch for shared hosted Site) and destructive annotations. No real money, transfer, home purchase, automatic aging or forced romance. The bounded participant budget settles only during an ordinary committed annual turn. Reports/qualification distinguish current readiness from historical achievements and device/hosting limitations.


### v0.15 Living Relationships (playtest)
Use `relationship_journey_status` to read the recorded fictional arc; `preview_relationship_journey(target_id, step)` for a known adult non-kin and offered `invite_date`, `commit_relationship` or `withdraw`; and explicitly confirm `relationship_journey_decide(revision,target_id,step,offer_digest)` only after displaying the exact independent engine response. Shared Sites additionally require the current owner incarnation token on writes. Preview and status are read-only; explicit choices never advance the year or change money. One bounded tracked arc, terminal history retained; no marriage, children or automatic romance established by these actions. No real-person claim, universal client qualification or public plugin admission.


### Their own lives and grounding (v0.16 playtest)
Read `npc_agency_status` and explicitly confirm `npc_agency_enable` for one same-year bounded cohort. Actual annual initiative evidence is available through the status and `recorded_event_evidence` query (hosted queries also bind epoch). No implied advances or invented facts. Optional `AETHERWEAVE_MCP_READ_ONLY=1` deployment configuration blocks MCP writes; browser review is a distinct authenticated request, not proof of human presence. In trusted local stdio, a read-only process does not imply browser access to its local file. The ordinary default still requires explicit exact choices. Physical devices, public plugin admission and independent retention remain unqualified.

## v0.17 Enduring Generations

See [published release](https://github.com/AnubisQuantumCipher/aetherweave-open/releases/tag/v0.17.0) and [qualification and limits](../../../reports/enduring_generations.md). Lossless compressed pages and locally tested explicit exhausted-revision renewal apply to the shared native browser; compatible readers preserve exact original event indexes. Independent players, devices and public admission remain unqualified.

## v0.18.0 — A Life Worth Returning To

Install the supported MCP 1.x transport using the declared extras or lockfile. The revised guide and voice response supply a short, grounded next moment: a named contact, actual recent initiative, or a recorded promise due before the next year. Read exact-year memories with the recorded actor and participant roles; use `inspect_contact` to distinguish source-linked trust changes from unrecorded causes. Read `relationship_journey_status` for actual eligible invitation contacts; eligibility never guarantees consent. Every mutation still requires an explicitly selected current offer. [Independent synthetic player evidence](https://github.com/AnubisQuantumCipher/aetherweave-open/blob/master/reports/independent_player_v0.18.0.md). Human player and device evidence is separate.

## v0.19.0 — Real-World Playtest Readiness

Use the [player quickstart](../../../docs/player-quickstart.md). The contact scene includes the exact invitation blocker and shared-goal participant prerequisite; the latter is not a full preview or consent. The UI requires explicit eligibility data, not assumptions. A standalone dashboard entry offers a read-only load; if a host cannot render it, ask the same connected plugin for plain text or open the same signed-in Site. A refused read never queues a decision. Actual browser and iframe emulation qualify the software only; independent real accounts and physical speech clients remain separate.

## v0.22.0 — Intent & Consequence

Use voice_plan with objective and optional constraint to compare actual
eligible plans across categories, retrieve prior measured annual results,
and resolve named contacts without substituting a namesake.
The browser offers the same comparison. For dating or shared-home terms
use the existing exact preview and confirmation workflow. Discussions do
not save new goals or change any world record.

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

### Shared playtest checks without a hosted account

From this directory, with Node 22.15+ or Node 24 and an existing project
Python environment on PATH, run the following from a clean test home.

```sh
node test-onboarding.mjs
node tests/shared-ui.mjs
node tests/shared-surfaces.mjs
python tests/ui-correction/run.py
```

The UI checks run the Site script against a synthetic DOM. The surface check
runs the Worker routes and migrations against in-memory SQLite and invokes
the checkout's Python reference engine in local subprocesses. The deliberate
interruption before simulation emits a warning. The test requires a pending
job, refusal of the wrong cancellation, successful exact cancellation and an
unchanged save after a late retry. It never targets an external account.
Keep the separate Miniflare, Pyodide, WASM, D1 and browser checks above.

A confirmed revision mismatch produces HTTP 409 on the Site and an MCP tool
error with `REVISION_CONFLICT`, `offered_revision` and `current_revision`.
Refresh and review the current offers. Never replay a write on refresh.
Other refusals and uncertain outcomes still require independent handling.
Successful revision-bound decisions can include `before_revision` and
`after_revision`. Timing fields are diagnostic, outside the checkpoint.
`worker_elapsed_ms` measures the inner tool handler. `plan_check_ms` and
`engine_ms` measure the plan validation and execution calls within that
handler when available. Clock resolution depends on the runtime. These
measurements exclude chat generation, network transit and browser rendering.

Annual cards include `year_summary`. Use its event indices and year labels
for recorded facts. A turn may contain unrelated events. Use the same
revision and world generation to check `recorded_event_evidence` or fetch
`life_journal` with the continuation cursor after the first 12 events.
Display simulated contact replies separately from journal, family and shared
records. Only an explicit confirmation of an offered decision can commit.
