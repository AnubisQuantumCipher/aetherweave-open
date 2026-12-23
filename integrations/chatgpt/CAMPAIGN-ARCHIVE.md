# Bounded campaign archive and offline revision renewal

AetherWeave's live hosted playtest is intentionally finite: revisions 1–1000,
raw checkpoint at most 1,100,000 UTF-8 bytes, complete portable JSON envelope at
most 1,500,000 bytes, at most eight paused lives, and fictional year at most
5000. Each recorded same-year action consumes a revision. The checkpoint includes
active and paused characters, memories, events, graph histories, finances and
causal references. Removing old events or reassigning their indexes would break
existing provenance, promises, financial journals and relationship evidence.

This **source-checkout, player-owned local archive tool** stores exact portable
bytes in independent append-only, size-bounded SQLite segments. It does not
change the hosted database or existing saves. Archival disk usage grows with
the number and size of snapshots; it is outside the bounded hosted runtime.
Local verification streams segments (no all-world aggregate loaded in memory)
but takes time proportional to the number of stored snapshots and their
validation costs. The archive requires available disk space. It is not an
infinite storage promise or a compression format.

## Commands

From a source checkout with the project's locked dependencies available
and the game source on the Python path:

```sh
PYTHONPATH=src python integrations/chatgpt/campaign_archive.py journal.sqlite create
PYTHONPATH=src python integrations/chatgpt/campaign_archive.py journal.sqlite append \
  downloaded-save.json --head <previous-pinned-head>
PYTHONPATH=src python integrations/chatgpt/campaign_archive.py journal.sqlite verify \
  --head <independently-retained-head>
PYTHONPATH=src python integrations/chatgpt/campaign_archive.py journal.sqlite search \
  5 2050 --head <pinned-head>
PYTHONPATH=src python integrations/chatgpt/campaign_archive.py journal.sqlite events \
  2 5 --year 2050 --after -1 --head <pinned-head>
PYTHONPATH=src python integrations/chatgpt/campaign_archive.py journal.sqlite extract \
  2 restored.json --head <pinned-head>
```

Use the returned head exactly, and keep it independently of the archive
(for example, in a separate backup receipt). Only trusted portable saves you
own should be admitted. The actual engine validates each portable checkpoint.
Each segment binds the local chain identifier, sequence number, previous
receipt, transport revision, segment kind and SHA-256 of exact portable bytes.
Ordinary appends check increasing revisions and preserve previously observed
world seed/year/event prefixes. A duplicate exact byte snapshot is idempotent;
a stale/conflicting revision, invalid checkpoint, changed observed event
prefix or mismatched head is rejected. A concurrent writer using a stale head
cannot append. Segment updates/deletes through SQLite are refused by triggers;
the owner of the database can still replace it, and an attacker controlling
all bytes can forge a chain. The independent pin detects later substitution,
but **neither checksum nor pin authenticates the original fictional history,
proves intermediate actions, or signs human consent**.

Indexes are recomputed and checked during verification. Search returns candidate
snapshot sequences at or beyond the requested fictional year, not a claim that
every snapshot has an event in that year. Extract reproduces the exact original
portable bytes. Events retrieve up to twelve original records by segment, seed,
optional exact fictional year and original event index; the archive never
renumbers causal evidence. Output paths must not exist. Keep archive copies
separate from the live machine and protect them as unencrypted private game data.

## Explicit revision renewal

When the exact final archived portable revision reaches 1000, the following
offline command can create a **renewed portable file**:

```sh
PYTHONPATH=src python integrations/chatgpt/campaign_archive.py journal.sqlite renew \
  renewed.json --head <head-of-exhausted-checkpoint>
```

This operation does not advance fictional time. It archives a new segment
linked to the original exact exhausted save. It rebases **only** active
session/paused slot revision metadata: paused lives retain their ordered
association in compact slots 1..N; active revision is N+1 (or 1 without paused
lives). Original worlds, map iteration order, character records, finances,
family tree, event indexes, consent, goal and ambient state are not compacted.
The original exact bytes remain in the preceding segment. The renewed file is
validated again by actual hosted checkpoint admission, and both worlds are
checked for exact ordered state equality excluding only the transport revision.
Replaying an identical next annual choice on original low-revision fixture and
renewed version was compared in tests.

**Do not replace a live save with this file.** Restoration must be through an
existing authorized *fresh* import path with a new world incarnation, and old
revision-bound choices and cursors must be discarded. Shared hosted imports
require a fresh empty player/world generation; the owner may separately choose
to export/erase/restore, but should first independently verify the durable
archive and import into a disposable fresh owner. The private signed recovery
path separately requires an empty owner and verification; private live erase
is not offered. The tool performs none of these hosted actions automatically.
The file does not bypass mandatory Ada/SPARK profile, eligibility, ownership
or write authorization. No automatic hosted rollover is implemented.

Renewal does **not** fix a checkpoint already approaching the 1.1MB raw limit.
It does not raise a single hosted bound or discard history. The exact renewed
file must still fit the existing raw/envelope byte limits; otherwise it refuses.
If output write fails after the archive commits, the new segment remains
extractable via its verified head. The old exhausted segment remains
extractable. A real future cross-segment engine format needs durable event
identifiers, evidence queries across archived segments, staged authority
and portable authenticated deployment contracts before removing old state from
the live checkpoint. That architecture is not claimed here. This is a practical
revision-cap continuation and independently inspectable local archive, not a
complete solution to unlimited multigenerational simulation.

## v0.17 compatibility

The archive reader and offline renewal also admit bounded aw-pages-1
checkpoints. Keep separate archived heads across browser epoch changes.
See [hosted continuation and its limits](../../reports/enduring_generations.md).
