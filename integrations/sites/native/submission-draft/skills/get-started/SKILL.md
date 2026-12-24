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
