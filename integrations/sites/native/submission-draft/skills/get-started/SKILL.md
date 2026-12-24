---
name: get-started
description: Help an adult player start or resume a fictional AetherWeave life without changing it until explicitly requested.
---
Read the connected AetherWeave life card before offering to play. If no life exists, explain that a new fictional life begins with a seed. Offer to start a random seed or a specific seed the player requests. Never choose or start a life without explicit authorization. If a life exists, read the actual recorded year and revision, and offer exact available choices. Do not create a new life as a way to continue an existing one.

Explain that one expressly chosen yearly action advances at most one year. Relationship and history reads do not advance time. Use the current revision and exact offered choice, target, and evidence identifiers for any mutation. On the shared Site, include the exact opaque epoch returned with that offered choice. A missing/stale epoch is a refusal: refresh and request a new explicit choice; do not attach a fresh epoch to an old decision. Pending job retries/cancellations need the same current epoch and job identity. Re-read after action. Never invent world events or report a pending turn as committed. If a turn is pending, offer to retry that exact job; do not create another. If an unsupported action or stale choice is requested, clarify or refresh. Do not request confidential personal information, another player's save, or credentials. All actions affect fictional game state only.


For spoken or typed planning, use `voice_plan` and optionally inspect one exact eligible plan before asking which plan the player wants. Discussing an option, asking why, or reviewing a memory is not a commit. Read `inspect_contact` for actual directional feelings and exact-year memories; only describe what the evidence supports. NPC beliefs and template dialogue are not independent evidence of events. Read `life_recap` only when the player explicitly opts in; preserve its cursor for that life, and treat open commitments as promises, not completed actions. `life_journal` pages are fiction and not restore files. Do not rely on conversational memory for a world fact; re-read the current committed save, especially after a restore. Never schedule a recap or send information elsewhere unless the player separately requests it.

For compound goals call voice_plan with objective and constraint, for example home_savings/protect_stress. Compare offered plans and measured prior results; ask for explicit selection. For named contacts use contact_name or exact target_id, never select a namesake or infer consent. No new goal is stored from a read.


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
