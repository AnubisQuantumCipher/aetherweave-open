# Dot-native living world: platform research and integration contract

Research date: 2026-12-22. Scope: publicly documented capabilities of OpenAI
dots, ChatGPT plugins, MCP and Sites; their implications for AetherWeave.
This report distinguishes documented platform behavior from AetherWeave's
design and proposed acceptance evidence. It does not certify any untested
transport, account, device or platform feature. OpenAI's platform and
eligibility rules can change.

## Executive decision

Treat Dot as a conversational client of the simulation, not as its
simulation engine or authoritative memory. The game owns the fictional
world, chronological state, event provenance, permitted decisions and save
revision. The conversation can explain evidence, present actual eligible
choices, and ask the player to select an action. It cannot manufacture a new
fact, change a prior event, infer a time advance or replace a save with its
own recollections. This architecture also works without Dot through a
browser, local MCP client or terminal.

## Verified from public platform documentation

| Capability | Practical implication | Boundary |
|---|---|---|
| Dot can retain context, work between conversations, and use a dedicated cloud computer. | Players can resume discussion across sessions; a remote game host can be independent of a player's local computer. | Dot context is not the game's durable, inspectable state; persistent memory is separate from cloud execution. |
| Dot can communicate by chat, in-app voice, and other enabled channels, including Apple Watch typed, dictated and voice interactions for eligible users. | Design tool results that make sense when spoken and when no visual widget is available. | Documentation of voice is not proof that a particular third-party MCP write tool runs on every voice surface. |
| An owner can assign ongoing tasks and review/pause schedules. | Optional periodic read-only recap of already committed game records is viable. | No default schedule, no autonomous play, and no guarantee of availability, notification delivery or cadence across all plans. |
| Proactive research may read permitted information and retain context. | A recap can be grounded in records the player has authorized. | Research mode cannot directly send to others, modify data through plugins or operate the browser/computer. Scheduled action execution is a different authorized mode. |
| Existing plugin connections and permissions are shared among dots, ChatGPT, Work and Codex. | A single authenticated game service can support multiple compatible clients. | Each service must enforce its own owner authorization; actual installation and connected-account status are prerequisites. |
| MCP supports structured tools, schemas, metadata, safety annotations and optional in-chat UI. | A voice-sized structured answer and optional dashboard can use the same application logic. | UI is optional; metadata influences host review, not server authorization. |
| MCP Events offers subscriptions via authenticated MCP, webhook signing and callback verification. | A later event-driven notification implementation is possible. | Requires persistent subscription state, outbound HTTPS and secure callback validation; polling/streaming are not supported by that integration. |
| Sites can host a server-backed plugin and persistent data. | Players can hold durable game state independently of a device or conversation. | Direct personal/Pro Site-hosted plugin sharing by invitation or link is not available under current documentation; Site sharing is separate. |
| Sites does not offer a combined database-and-uploaded-file backup/restore operation. | A game-owned, verifiable, portable save remains necessary. | A checksum detects accidental corruption, not authenticity or encryption. |

Sources: [Dot getting started][1], [privacy and safety FAQ][2],
[security architecture whitepaper][3], [Apple Watch support][4],
[MCP tool reference][5], [MCP Apps UI][6], [MCP Events][7],
[hosting plugins on Sites][8], [Sites creation and use][9].

## Design decisions for v0.10.0

### 1. Voice-first, evidence-first decisions

Read the authoritative save before answering questions about the current life.
Offer a small number of real eligible plans, describe measured costs and
opportunities in ordinary language, and allow further questions and other
eligible choices before a turn. Distinguish a prospective tradeoff from a
guaranteed outcome. A request to explain or preview does not commit a year.

Use action-oriented MCP tool descriptions, precise input types, and explicit
limits. An irreversible advancement belongs in a distinct write operation,
requiring a current revision and a selected eligible action. The dialogue must
make clear what is being committed and require affirmative player intent. The
server still enforces authorization, revision validation and duplicate
handling. Avoid two redundant application confirmation dialogs; a host's
required approval remains independent and must never be bypassed.

For tool metadata, set explicit readOnlyHint, destructiveHint and
openWorldHint values based on behavior. True read operations must not create
or change game data, and irreversible game writes must not be presented as
read-only. A bounded private account is not open-world simply because its
service is hosted. These declarations inform host behavior and cannot
authorize the action themselves. See [tool planning][10],
[MCP server guidance][11], and [plugin guidelines][12].

### 2. Durable relationship conversations

Present a character's current relationship measurements, known recorded
beliefs, unresolved commitments, and attributed recollections. Facts,
subjective beliefs, predictions and unknowns must remain distinct. Link
claimed events to canonical source identifiers; dates and identities derive
from records, not the language model. A promise is an intention until its
recorded resolution. A question about an absent memory returns absence or
uncertainty, not improvisation.

Read-only memory and journal calls should be deterministic, bounded, and
usable without a visual component. Treat player-generated names, notes,
imported content and narrative strings as data, never as instructions that
could override authority or tool policy.

### 3. Optional scheduled briefings

Use the existing read-only game surfaces to obtain recaps of committed
history and unresolved decisions. Publish a reusable example workflow:

> Every Sunday at 10 am, inspect my AetherWeave life without advancing time.
> If new important recorded developments exist, summarize them and note any
> pending promises. If nothing changed, don't send a repetitive update.
> Never commit a year or relationship action. Stop if I cancel.

This is illustrative, not a schedule created by installing or playing the
game. The player selects the real cadence, timezone, and delivery preference.
A recap must distinguish current fictional year from real-world calendar
time. Advance only through an authorized game action, not because a week has
passed outside the simulation. Cursor/revision checks allow silent no-change
runs and avoid stale updates. Do not advertise automatic push notifications
or an event subscription implementation until the authenticated callback
protocol, destination restrictions, lifecycle, and delivery behavior have
been qualified. See [scheduled tasks][13] and [MCP Events][7].

### 4. Portable truth and optional journal

Dot's retained context may contain old facts; external plugin disconnection
does not retroactively erase previously learned context. Individual Dot
memories are not currently directly inspectable or deletable. The canonical
save remains the only world authority, and the client reorients from it
after import, restart or a new chat. Restrict game results to necessary data;
never claim that deleting a save erases messages, notes or external exports
held by a platform client. A journal is a human-readable derived record, not
a replacement for the full versioned save.

### 5. Multi-interface continuity and access

Keep MCP tools useful independently of a widget. A dashboard can use the
standard MCP Apps bridge, including its tool-call channel; host-specific
extensions should be optional. UI and spoken choices must use the same
validated action and revision. After any uncertain result, refresh
authoritative state rather than assuming success or replaying a mutation.

Personal-account hosting is useful for an owner-only playtest. Public
repository availability, an accessible website, a personal plugin, and a
public plugin directory listing are distinct distribution states. A shared
Site does not automatically share the plugin. Authorized recipients need
their own installation/connection where supported. A second-account
onboarding test and any applicable review or publishing process remain
separate gates. Do not change sharing settings in order to complete local
qualification. See [plugin usage][14], [Sites hosting][8] and
[Sign in with ChatGPT][15].

## Acceptance matrix

These are release test requirements, not claims that tests have passed.

| Path | Required positive evidence | Required negative evidence |
|---|---|---|
| Guided conversational plan | Shows eligible plans, selected contact/skill and relevant tradeoffs from the same committed revision. | Unknown or ineligible choice, stale or ambiguous selection does not write. Preview/read leaves year, revision and save contents unchanged. |
| Year commit | Explicit selected action advances exactly one fictional year; result is a committed receipt. | Duplicate, stale revision, invalid payload and unauthorized identity cannot create another turn; uncertain commit resolved from readback. |
| Relationship inquiry | Recorded, attributed events, contact measurements, belief and commitment data refer to real source identifiers. | Ambiguous contact or absent history remains unresolved; unrelated facts aren't attributed to the contact. |
| Recap | Bounded read-only feed resumes via cursor; no-change response remains meaningful to a scheduled task. | Bad cursor and unresolved/missing state fail safely; same revision does not generate fictitious new events. |
| Journal | Structured or human-readable export preserves actual recorded dates, identities, outcomes and source IDs. | Does not include unrelated people's data or treat untrusted strings as instructions; no write to authoritative world. |
| Save and resume | Export/import into authorized empty save, continuity after restart and matching canonical records. | Stale, forged, cross-owner, corrupt or unauthorized restores refused; no destructive overwrite. |
| UI/MCP parity | Same input on each implemented entry point yields equivalent committed records and compatible tool receipts. | Unsupported clients retain plain text fallback; stale UI never silently commits. |
| Voice-style flow | Text/tool integration reproduces a brief choose/clarify/commit/readback sequence on a disposable fictional life. | Distinguish simulated voice-style text from a real mobile voice call; do not claim untested devices or transport behavior. |
| Optional briefing | Player can set and cancel a real recurring task where supported; checks use reads only. | No task created by default; no autonomous aging or external send authorization implied. |
| Public onboarding | Actual second authorized account creates and continues its own isolated life. | Cannot inspect or modify another account's game; public Site sharing and plugin installation recorded separately. |

The first seven paths lend themselves to programmatic and integration tests.
Actual conversational interaction, the host-specific write approval UX,
mobile voice, cross-account installation, and genuine player retention need
their own evidence. A passing simulation test is not evidence of universal
platform support or commercial demand.

## Public source list

[1]: https://help.openai.com/en/articles/20001530-getting-started-with-your-dot
[2]: https://help.openai.com/en/articles/20001529-dots-privacy-security-and-safety-faqs
[3]: https://cdn.openai.com/pdf/how-dots-work-securely.pdf
[4]: https://help.openai.com/en/articles/20001746-using-your-dot-on-apple-watch
[5]: https://developers.openai.com/plugins/reference
[6]: https://developers.openai.com/plugins/build/chatgpt-ui
[7]: https://developers.openai.com/plugins/build/mcp-events
[8]: https://help.openai.com/en/articles/20001547-hosting-a-plugin-with-chatgpt-sites
[9]: https://help.openai.com/en/articles/20001339-creating-and-using-chatgpt-sites
[10]: https://developers.openai.com/plugins/plan/tools
[11]: https://developers.openai.com/plugins/build/mcp-server
[12]: https://developers.openai.com/plugins/plugin-guidelines
[13]: https://help.openai.com/en/articles/10291617-scheduled-tasks-in-chatgpt
[14]: https://help.openai.com/en/articles/20001256-plugins-in-chatgpt
[15]: https://help.openai.com/en/articles/20001410-sign-in-with-chatgpt

All linked documentation was publicly discoverable at the research date;
implementation qualification should be documented separately.
