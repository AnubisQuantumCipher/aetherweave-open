# Portable player backups (format 1)

## Staged audience profile · import withheld

This isolated experiment is disabled by default. Its Shared browser offers a
private download only. The file may contain original text hidden from game
views. It cannot restore a life in this profile. Do not upload or paste it
into chat. To resume, use the same signed-in account on the same Site.
Erasure cannot be undone here with a download.

The staged Worker denies even intact format-1 imports before reading the body
or accessing storage. A recomputed file digest cannot establish the issuer,
source profile or owner. Keep staged storage isolated from every import-capable
writer. Never downgrade an existing staged database to an unrestricted writer.
Server-side continuity and authorized operator recovery are separate from
portable player import.

## Default Shared profile

The default Shared browser UI can export the authenticated player's committed active and
paused fictional worlds as a portable JSON file, then restore that file into a
fresh, empty player. Export does not advance a turn, and restore preserves the
exact revision and checkpoint bytes. The engine reconstructs the displayed card
from the imported game state rather than trusting any client-supplied card.

Keep the file somewhere you control. It contains your fictional character and
world history, including the story and memories that form part of the simulated
state. It does not include ChatGPT/Dot conversation history, authentication
credentials, owner identifiers, server jobs, or other players' data. Files are
not encrypted; anyone given the file can read the fictional state. Only import
a file you own and intend to play. A SHA-256 checksum helps detect accidental
alterations; it does **not** prove the file came from this service or establish
that somebody did not edit the world and recompute its checksum.

The browser transport uses authenticated, same-origin JSON POST requests. All three routes additionally require the exact opaque generation token from the rendered current world in the `X-AetherWeave-Epoch` header, outside the portable envelope:
- `/save/export`: send exactly `{"revision": <current committed revision>}`.
  It returns `{"ok":true,"result":<portable envelope>}`. Pending decisions or
  stale revisions are rejected. Download the `result` object, not the response
  wrapper.
- `/save/import`: send exactly the portable envelope (no wrapper). It returns
  `{"ok":true,"result":{"status":"restored","revision":...,"card":...,"checkpoint_sha256":...}}`.
  An existing player, a queued decision, or any historical job prevents import.
  The database insertion condition is atomic even when start or restore
  requests compete. A second attempt cannot replace a living state.

The portable envelope has exactly five fields: `format:"aetherweave-save"`,
`version:1`, `revision` (integer 1–1000), `checkpoint` (the exact UTF-8
checkpoint string), and `checkpoint_sha256` (lowercase SHA-256 hex over
that string's UTF-8 bytes). The checkpoint itself includes active and paused
serialized engine state. Unknown versions, extra fields, duplicate JSON keys,
nonfinite numbers, invalid world/revision/paused-slot structures, malformed
checksums, and oversized inputs fail closed. The transport accepts at most
1,500,000 bytes; checkpoints at most 1,100,000 bytes. The current engine's
model compatibility applies; this is not a guarantee of arbitrary future
schema compatibility. Restore does not advance game time. Engine world ruleset 1 and 2 are
recognized, independently of the portable envelope's unchanged version 1.
The next explicitly selected annual action uses corrected ruleset 2 on
the staged active world. Earlier records remain semantically unchanged
(older JSON may acquire null/default fields on active-world serialization);
paused checkpoint bytes remain untouched except when intentionally switching
lives. Export immediately after restoring to verify exact original bytes.
Historical replay is a separate, explicitly selected library operation.

These routes are intentionally not exposed as MCP tools: backups should stay
with the owner rather than become large private model-context payloads.
The trusted Sites authentication boundary must strip or replace incoming
identity headers as normal. Local Miniflare tests exercise per-owner routing
and deliberately synthetic identities, not the external ChatGPT sign-in flow.

## Optional owner-only erase

The shared browser supports deliberate erasure of its own game records when a committed, current revision exists and no decision is pending. The user must type ERASE MY WORLD and confirm. A single database batch removes the player's active checkpoint (including paused worlds), jobs, and pilot admission/rate records. Stale, unauthenticated, and cross-origin requests are refused. Export before erasing to retain a copy. This removes the active records and does not claim to erase retained platform backups or previously downloaded player files. It cannot erase the separate owner-private game or another player's records through a supplied owner ID. A minimal owner-to-random-generation row persists after erasure to invalidate cached commands; it contains no fictional state, saved world or receipts. Erase does not claim account deletion.


## World-generation migration and mixed clients

Before starting this Worker, apply migration `0002_owner_incarnations.sql` once after the existing players and pilot tables. It creates a fresh opaque generation marker for existing players and pending genesis jobs without rewriting their checkpoint or receipt bytes. All writes, including cancellation, retry, start, import and erase, must carry the currently offered generation. An old client that sent only an integer revision is refused: refresh the actual life card, then explicitly choose again. Never silently attach a freshly fetched token to a cached decision. The special `initial` token is confined to a never-admitted world; a previously erased owner uses the newly rotated server-issued token instead.

The revision remains an integer inside the canonical archive. The epoch is a separate authenticated-transport concurrency guard, not a credential or signature; identity checks remain mandatory. No epoch is added to the portable envelope, so restoring an exact archive does not restore authority for old commands. An erased world can be restored at the same revision, but old action, erase and pending-job commands still fail. This guarantee is tested on a disposable Workerd database with the mandatory Ada/Wasm scalar authority.

## Enduring Generations

An envelope may now hold an aw-pages-1 checkpoint. Use a v0.17-compatible
reader and keep the exact checkpoint string. The authenticated same-origin
browser route POST /save/renew requires the displayed epoch and exactly
`{"revision":1000,"confirmation":"RENEW"}`. Export first. This rotates the
epoch and expires previous job receipts. It does not advance fictional time.
See [format, transfer and recovery limits](../../../reports/enduring_generations.md).
