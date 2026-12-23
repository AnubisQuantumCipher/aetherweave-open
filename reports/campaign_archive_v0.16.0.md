# Local campaign archive development evidence

This candidate answers the finite-storage criticism with an explicit bounded
archive and offline revision renewal, not a claim of indefinite simulation or
automatic hosted rollover. Existing privacy and hosted limits remain unchanged.
Read [archive usage and limits](../integrations/chatgpt/CAMPAIGN-ARCHIVE.md).

**Tested:** four focused regression tests pass. Exact previously archived
portable bytes are retained, competing append at the same pinned head admits
one writer, stale pin and tampered index refuse, ordinary SQL segment delete
refuses, exact-year query preserves original event indexes, over-limit
envelope and non-exhausted renewal refuse. A deliberately synthetic transport
revision-1000 fixture containing an actual simulated active and paused world
renews to compact revision 2/slot 1. No fictional event, money or time is
invented. Original exact capped bytes remain in the previous segment. The
actual engine executes the next annual decision, and its world state equals
the same decision in the original low-revision life. The documented
source-checkout CLI created, appended, verified and extracted a synthetic
historical portable file byte-for-byte.

A bounded real-engine audit on the integrated v0.16 candidate (family-oriented annual choices, explicit heir,
legacy/favor choices, no manufactured children) archived snapshots and stopped
on a real terminal state or the existing hosted byte budget:
 
| Seed | Generations observed | Final year/revision | Segments | Final raw bytes | Stop |
|---|---:|---|---:|---:|---|
| 5 | 2 | 2105 / 108 | 14 | 741,279 | no surviving heir |
| 100 | 1 | 2070 / 71 | 8 | 527,299 | no surviving heir |
| 42 | 1 | 2063 / 64 | 8 | 501,643 | no surviving heir |

The updated exact-cent household receipts increase checkpoint growth; the earlier v0.15 seed-5 run ended with 636,278 raw bytes. Do not represent this change as storage efficiency. All 30 segments were admitted via actual hosted checkpoint validation, exact
archive heads verified, final portable bytes extracted identically. Seed 5
transitioned from its first protagonist to an actual heir at revision 66 in
2064. These observations do not establish universal long-horizon survival.
The chosen routes did not produce a third generation; a simulation may end
naturally, and the hosted raw capacity may be reached before revision 1000.

**Unproven/open:** cross-segment live historical evidence retrieval in
ordinary game turns, storage-backed active-world compaction, automatic hosted
renewal, verified restoration into the live owner's account, real iOS
experience, cryptographically authenticated original gameplay provenance and
indefinite campaign size. The offline renewal is only a revision cap reset
artifact for a fresh incarnation. A raw checkpoint at the byte ceiling still
requires a future verified archival-projection design; the current tool does
not remove any fictional history. User-owned archives are not encrypted or
automatically backed up. Local archive checks do not extend the SPARK proof
scope.
