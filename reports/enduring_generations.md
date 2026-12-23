# Enduring Generations • v0.17.0 prerelease

## What a player can do

Use regular ChatGPT or Dot to ask for six recorded events from a particular year with
`read_life_history(year=…)`. The default search covers the most recent 256 events.
For a specific claim use `recorded_event_evidence` with current epoch, revision,
protagonist, original event index and year. Ask for the exact title or recorded
participant if relevant. An actor and a participant can differ. A story, inference
or absence of a match cannot establish that an event happened. Time advances only
through a confirmed annual action.

In the authenticated shared browser, open **My save**, download a copy, and at
revision 1000 choose **Renew exhausted revisions**. Review the warning first.
This expires old turn receipts, renumbers paused slots in order starting at 1,
and assigns the active life the next number in a fresh world epoch. Discard
old plans, cursors and confirmations. Read the card again. If the response was
interrupted, check that card and the epoch before doing anything else.
To recover a downloaded file, use a fresh empty account in a compatible build.
A restore preserves the checkpoint bytes. Renewal preserves fictional state
and changes transport metadata. Download before renewal to retain the exact
old representation. Private signed recovery stays separate. It has no shared
browser or in-place epoch renewal. A private operator must use the existing
offline renewal and a fresh incarnation.

## Storage and trust

The single D1 player row remains the transaction unit. The first explicit engine
write whose serialized checkpoint exceeds 900,000 bytes, or a confirmed renewal,
creates an aw-pages-1 manifest. Reads and legacy imports leave stored bytes alone.
Once packed, future commits stay packed. Inside the existing version-1 envelope,
ordered 128 KiB chunks of the exact UTF-8 checkpoint carry byte offsets, SHA-256
digests and independent zlib streams. The root pins expanded length, digest and
an active-world year-to-original-event-index map. Validation reconstructs the
map and compares it exactly. Duplicate, omitted, reordered, oversized and trailing
page data are rejected. No float goes through a JavaScript rewrite. Paused bytes
stay intact on ordinary turns. Python reconstructs the bounded original world
before every simulation. Its specialists can still access all episodic records,
causal positions and inherited history. These pages form one replaceable snapshot.
They are neither a permanent log of prior revisions nor lazy historical loading.
Keep offline pinned archives for previous exact snapshots. A hash detects damage
relative to a trusted digest. Anyone editing an exported file can recompute it.

The existing owner, epoch, checkpoint digest, job and revision checks still govern
commit. The same D1 batch writes the packed checkpoint and completes its job.
No detached upload can leave orphan pages. A failed simulation keeps the prior
checkpoint and pending job for explicit retry or cancellation. Renewal validates
both representations through mandatory hosted authority and rotates epoch only
at exactly 1000, with matching owner, old epoch, digest and last job, and no pending
work. The same batch removes expired transport jobs and installs the renewed row
conditional on that rotation. Renewal is an application-level transport operation.
Every simulation successor still uses the original scalar contract. No expansion
of Ada/SPARK scope, proof of intent, identity or database correctness is claimed.

## Capacity and external gates

The limits remain 1,100,000 stored bytes, 1,500,000 bytes per transfer, eight
paused lives, year 5000 and 1000 revisions per epoch. The additional expansion
ceiling is 24 pages or 3,145,728 bytes. JSON depth, node, event, runtime and
storage limits can stop a campaign earlier. The expanded limit does not bound
total process memory. Large worlds require multiple copies for Python staging,
validation and serialization. Storage or memory exhaustion can prevent the next
turn. Cancel unresolved work before exporting. No amount of renewal remedies
an exhausted fictional calendar or a world too large to compress.

[Cloudflare D1 limits](https://developers.cloudflare.com/d1/platform/limits/)
list 2,000,000 bytes per row, 500 MB per Free database and 10 GB per Paid database.
A full pilot of 100 capped checkpoints alone uses up to 110 MB before cards,
indexes, SQLite overhead, and up to 1000 jobs per account. Admission and rate
limits do not reserve disk. [Workers limits](https://developers.cloudflare.com/workers/platform/limits/)
list 128 MB per isolate and plan-dependent CPU budgets. A local workerd run
cannot qualify production peak memory or CPU. [Sites usage and cost](https://learn.chatgpt.com/docs/sites/usage-and-cost)
describes shared hosting allowances and metered traffic and storage. No live account capacity, charge or production quota was measured in this local campaign.

## Reproduce with disposable worlds

From the source root, with Node 24 and Python 3.12, use a clean checkout.
Keep credentials and personal game files out of the test environment.

```sh
uv sync --locked --extra sites --extra viz
export PATH="$PWD/.venv/bin:$PATH"
work=$(mktemp -d)
export HOME="$work" XDG_DATA_HOME="$work/data"
python -m pytest -q
python -m pytest -q tests/test_enduring.py tests/test_campaign_archive.py tests/test_release_admission.py
PYTHONPATH=src:integrations/chatgpt:integrations/sites/native/source python integrations/sites/native/tests/lineage.py > "$work/lineage.json"
(cd integrations/sites/native && npm ci --ignore-scripts && python3 build.py && node test-enduring.mjs "$work/lineage.json")
bash kernel/ci_linux.sh
```

The campaign is deliberately artificial. The scenario has 11 predefined people
in one chain with two-year birth gaps, an initial age of 120, 22 higher-salience
contacts per generation, supplied savings, 2,661 synthetic historical records
and initial transport revision 999. The high-salience contacts occupy the
bounded NPC selection, reducing exposure of the synthetic heirs to NPC death.
The first setup failed when its intended heir died. No mortality function is
patched and no child is injected after import. The hosted test requires every
successor to be offered, advances with drift, chooses each heir and keeps the
inheritance. This exercises ten handoffs in ten years. It cannot establish ten
natural generations, realistic parent ages, historical authenticity, natural
fertility, long-term retention or capacity for ten full lifetimes.

In local workerd with D1, the scenario grew from 1,072,480 bytes to 1,196,339
expanded bytes and 63,244 stored bytes after the tenth inheritance. The highly
repetitive fixture compresses unusually well. Competing renewals admitted one.
The restored copy matched the original export and made the same next decision
with identical checkpoint bytes. The separate legacy and fault tests exercise
recovery and mandatory hosted authority. The pinned Linux proof toolchain
downloaded and verified, but Why3 local socket creation was refused here.
Differential and integration tests cannot replace that mandatory proof gate.
At the local candidate stage the exact commit, CI admission and deployment had not yet run. The publication evidence below records their later results. Physical devices and independent real players remain open.

## Additional controls exercised locally

The final campaign harness restarts Miniflare against persistent local D1 and
compares the complete export before and after restart. It independently
inflates and hashes the pages, compares every fixture event with the preserved
prefix, checks the fixture count and checks the ten predecessor death years.
The engine timestamps a death in the year just simulated, then presents the
next calendar year on the card. The test originally expected the latter and
was corrected against the existing lifecycle contract. A second owner cannot
restore reordered pages even with an updated envelope hash. A subsequent
valid restore can inspect a first-turn engine event and a fixture record and
then replay the same next annual choice. The legacy capacity test also checks
a pending reservation, a foreign epoch, authentication, origin and stale
renewal. The simulated browser handler sends nothing on declined confirmation.

The separate private adapter was tested by applying a zero-context patch to
the verified v0.16 wrapper, using the candidate's common engine files and
throwaway synthetic test authority. All ten private processes passed, including
packed signed restore, goals, agency, journey, dashboard, capacity, older saves
and authority faults. The private signed request wraps a JSON payload a second
time. A 1,072,480-byte uncompressed synthetic checkpoint exceeded that request
budget. Its packed equivalent passed without increasing any transfer limit.
Private deployments must preserve their original owner policy and cannot
replace their wrapper with the public one. Neither wrapper was deployed during this local test; see publication evidence below.

The independent Linux run passed 172 native-profile integration tests plus
the boundary, CLI, local stdio and differential checks. An isolated wheel-only
environment ran the installed CLI, Textual turn and diagnostic entry points.
Proof, source tests, installed wheel, local workerd, actual Sites and human
pilot outcomes are separate gates. Reproduce the native checks with the
pinned tools and normal local IPC as required by the unchanged proof script.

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
