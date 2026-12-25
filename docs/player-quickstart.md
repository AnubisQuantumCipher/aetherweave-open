# AetherWeave — Word Is Bond

Speak to Dot as you would to a person. Try “I want to buy a small place in
Ashford and move in. Can I afford both?” Dot checks your life and presents
the specific action, timing and cost. You can revise it or walk away.
Confirmation binds the choice to your world history. Confirmed promises
create obligations, actions have recorded consequences, and the world
remembers. Everyone else keeps their own say.

[Development mechanics and limits](word-is-bond.md)

## Start your own life

For a compound goal, say “Help me save for a home without making stress worse.”
Ask for the actual comparison and then explicitly choose one offered plan if
you accept its tradeoff. After a year, ask what actually changed. The game
records observed savings/stress differences; no plan guarantees next year's
result. If a name is ambiguous, select the recorded person before any preview.

AetherWeave is a fictional, player-controlled life simulation. You can ask
questions, recall memories and talk through choices without moving time.
Only an explicitly confirmed offered decision advances a fictional year.
Use the same save across compatible clients; a conversation transcript is
not a save file.

## Choose the path that matches your account

- **Browser on a phone or computer:** open a Site you've been granted access
  to, sign in with the authorized ChatGPT account, and choose Start my life.
  A personal Site's browser link does not install its plugin. You may play
  in the browser without the plugin.
- **ChatGPT or Dot:** as the Site owner, use Plugins > Personal > Created by
  you and connect the plugin for your exact Site. If available on your
  account and device, ask “Show my saved life without advancing time.”
  Confirm the character, year and revision before choosing a plan. Ordinary
  reads are text-first. Ask explicitly for a visual Living Chronicle or full
  dashboard when it helps. If the card is unavailable, ask for text instead, or use the
  same signed-in Site in a browser. Do not interpret a failed card as a lost
  save. Personal-account Site plugins cannot be shared directly with other
  accounts; each player can self-deploy their own supported Site or use an
  invited browser-only pilot if available. Public directory admission is
  a separate process.
- **Local computer:** download the verified release wheel below. This is a
  separate local save authority, not a connection to someone else's Site.

See OpenAI's [Site plugin hosting guide](https://help.openai.com/en/articles/20001547-hosting-a-plugin-with-chatgpt-sites),
[Site sharing guide](https://learn.chatgpt.com/docs/sites/publishing-and-sharing)
and [native build guide](../integrations/sites/native/README.md). Actual
platform access, speech support, mobile rendering and billing vary by client
and account. The public source is open, but no unrelated player's access to
an owner-only Site is implied.

## Install the official release wheel on macOS or Linux

**Do not run a bare pip or uv install by the name `aetherweave`.** An
unrelated project occupies that name on PyPI. Our life simulator is not
distributed there. The only supported release is the wheel from
[AnubisQuantumCipher/aetherweave-open GitHub releases](https://github.com/AnubisQuantumCipher/aetherweave-open/releases).
A checked-out source installation using an explicit local path is another
supported option.

Choose a published release in the official list. The example selects the exact
version for this guide. Change only `version` to select another verified release
with the same manifest format. Omit the leading v. If the matching release is
not published yet, wait. Never downgrade an existing life to follow this guide.

Use Python 3.11 or newer and curl. In an empty, private directory, run the
**whole block**. It stops on error and refuses to reuse an installation folder.

```sh
(
set -eu
version=0.36.3
python3 -I -c 'import re,sys; sys.exit(0 if re.fullmatch(r"(?:0|[1-9][0-9]*)(?:[.](?:0|[1-9][0-9]*)){2}",sys.argv[1]) else 1)' "$version"
mkdir -m 700 "aw-$version"
cd "aw-$version"
base="https://github.com/AnubisQuantumCipher/aetherweave-open/releases/download/v$version"
wheel="aetherweave-$version-py3-none-any.whl"
curl -q -fsSL --proto '=https' --max-time 120 --max-filesize 65536 -o qualification-manifest.json "$base/qualification-manifest.json"
curl -q -fsSL --proto '=https' --max-time 120 --max-filesize 16777216 -o "$wheel" "$base/$wheel"
python3 -I - "$version" <<'PY'
import hashlib, json, sys
from pathlib import Path

def unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Duplicate manifest field")
    return data

v = sys.argv[1]
wheel = Path(f"aetherweave-{v}-py3-none-any.whl")
manifest = Path("qualification-manifest.json")
size = wheel.stat().st_size
if not (0 < size <= 16777216 and 0 < manifest.stat().st_size <= 65536):
    raise SystemExit("Unexpected download size")
m = json.loads(manifest.read_text(encoding="utf-8"), object_pairs_hook=unique)
entry = m["artifacts"][wheel.name]
if (m["schema"] != "aetherweave.release-admission.v1"
        or m["repository"] != "AnubisQuantumCipher/aetherweave-open"
        or m["tag"] != "v" + v or m["version"] != v
        or m["ci"]["conclusion"] != "success"
        or type(entry["bytes"]) is not int or entry["bytes"] != size
        or entry["digest"] != "sha256:" + hashlib.sha256(wheel.read_bytes()).hexdigest()):
    raise SystemExit("Release verification failed. Do not install.")
print("Verified", wheel.name)
PY
python3 -I -m venv .venv
.venv/bin/python -I -m pip install "./${wheel}[mcp,web]"
.venv/bin/python -I - "$version" <<'PY'
from importlib.metadata import version
import sys
actual = version("aetherweave")
if actual != sys.argv[1]:
    raise SystemExit("Installed version mismatch. Do not play.")
print("Installed AetherWeave", actual)
PY
.venv/bin/aetherweave --help
printf 'To activate this environment, run: . ./aw-%s/.venv/bin/activate\n' "$version"
)
```

Activate only after the verified and installed versions agree and help succeeds.
On failure, stop and check the release and the error. Use a fresh directory
for another attempt. The size limits are 64 KiB for the manifest and 16 MiB
for the wheel. A larger release needs a reviewed update to these instructions.

The manifest detects a wrong/corrupt wheel and binds it to the GitHub CI
receipt. It is not an independent signature or protection against a
compromised GitHub account. Never fall back to installing an identically
named project from a package index. The wheel's dependencies are still
resolved through the ordinary Python package installer; choose a trusted
package source. For fully pinned source dependencies see the release
qualification instructions.

For terminal play run `aetherweave`, for a local browser preview
`aetherweave-web`, or use the trusted local stdio client configuration
and supported tools in the [README](../README.md#conversational-and-local-mcp).
The local console and hosted browser saves are separate; use only the
documented compatible transfer paths.

## The first five minutes

1. Ask “Show my saved life without changing anything.” Check the name,
   age, year and revision. If you expected a save but see none, check the
   account and Site first. Start a fresh life only when you intend to.
   Ask for your options without advancing.
2. Ask for contextual suggestions (or say “focus on finances”, “focus on relationships”, or “show every eligible plan”). Ask why a suggested choice matters, then select one actual offered plan,
   with its current revision and (in shared Sites) current generation.
3. Confirm the exact action once, read the resulting committed revision,
   and only then describe what occurred.
4. Reopen the same signed-in Site or connected plugin later. First ask for
   the last committed life and verify the revision. Do not start a second
   life to recover a missing dashboard.
5. If a decision is pending or a response is uncertain, read the committed
   state. Retry only the exact existing pending action if explicitly desired.
   No automatic retry or annual advancement is permitted. Download a
   player-owned portable save in the shared browser; test restoration only
   in a new empty account that owns the file. Do not erase a live world to
   test recovery.

### When something goes wrong

- **Read-only chat** can compare options. Make a decision on the same
  signed-in Site if available. A local save needs its own authorized client.
- **Unavailable or stale choice** — use **Refresh saved world**, then
  **Choose what to do today** or **Choose a plan for the next year**.
  Review the new terms. Never send the old confirmation again.
- **Missing or damaged backup** — a portable file contains private,
  unencrypted fictional history. Keep the original. Restore only an
  unmodified export into a compatible empty account. If a restore response
  is lost, refresh the life before trying anything else. See
  [portable backups and limits](../integrations/sites/native/PORTABLE-SAVES.md).
- **Privacy** — use fictional details. Never put real credentials, medical
  records or financial details into your story. The hosted pilot is for
  adults aged 18 and over. The character's age is part of the simulation.

## Independent acceptance checklist

On a disposable life, measure time to first meaningful choice, verify
read-only questions do not change revision, and try a confirmed turn, a
cancelled turn, reconnect, stale choice, and export/restore. Repeat from a
narrow viewport and with text-only interaction. Try an ineligible contact
and verify the displayed reason without offering a choice the engine
refuses. Record exact version, client/account type, device/OS, tool result
and observed revision, with no personal account details or save shared.

Automated browser emulation and independent model play qualify reproducible
software behaviors, not a physical phone, actual voice recognition, a
different real ChatGPT account, retention or enjoyment. An external pilot
must separately verify access, consent, account-specific isolation, and
feedback. No automatic collection or telemetry is required.

## Living Chronicle: physical device check

Use the same authorized life on your phone, not a new seed. Record the current
name, year and revision with a plain text request. Ask “Show my Living Chronicle
as a visual life card”; then ask separately for visual Family, Life threads and Finances cards. Compare
each against the text result. Switch to Dot voice and ask for the same saved
life without advancing time. Reopen the chat and verify the revision is
unchanged. If the card fails to render, ask for the same Chronicle in plain
text and record the failed client and approximate time. Do not replay any
decision. Synthetic browser and server tests cannot stand in for this check.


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
A confirmed ordinary refusal closes ordinary outings with that same contact for
the current fictional year; do not rephrase an invitation to bypass it.
Previewing and abandoning a choice is inert. A genuine independently offered
alternate agenda requires its own preview and confirmation. Do not automatically
invite someone else. No age/year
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
  A confirmed relationship-based companion travel refusal stays effective across
  rephrased destinations and terms that year. Leave, study and budget constraints
  are distinct; an independently offered shorter trip or solo travel may still
  be available. If a companion chooses Lisbon and cannot take thirty days off,
  ask for the actual shorter quote, time and willingness. Confirm it once only
  if the quote is acceptable. A separately previewed proposal remains its own
  independent decision; a trip does not establish engagement.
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


### Same-year earnings and ordinary choices

Ask what work is actually available at the current revision. For a qualified
adult with a supported inventory assignment, preview the bounded paid two-hour
inventory task and confirm its exact wage and time once. One synthetic adult
fixture earned exactly $25.60 net; that is a test example, not a promised wage
or eligibility. Ordinary shifts and annual wage settlement are separate. Read
the receipt before spending the credited balance. A course or prepaid room
must not be charged again in the annual settlement.

Ask to spend a quiet hour reading. If available, the free sixty-minute reading
hour allows a solo session and at most one independently willing adult contact.
Only actual attendance and discussion enter the shared record. A person may
decline or leave after the quiet half-hour; never claim a shared discussion
without its record. The action is bounded to once per eligible player per year and
64 records per world. It is not an invitation generator or a new relationship
score. Independent study remains available.

If a committed response is lost, read the current state and pending action,
not a guessed narrative. Retry an exact pending job only by explicit choice;
if a newer job has already committed, refresh the current life rather than
assign its card to the earlier decision. Do not spend again.

Recovery: v0.30 introduced inventory-bearing history. Reading-bearing worlds
require a compatible reading-aware reader and an exact verified writer.
Keep the combined compatible reading/inventory pause build; never downgrade
to older software or erase a live world to reopen it.


### Understand annual finances and inheritance

After a confirmed annual decision, ask “What exactly happened to my money?
Show the opening and closing balances, the settled wages and withholding,
any prepaid charges, and the actual ordered movements.” The receipt separates
income bookkeeping from cash postings. The ordinary household budget already
contains its posted savings/debt effects; never add or subtract those again.
A recorded outgoing transfer establishes direction and amount, not motive.
If death or incarceration clears the annual income record, that update does
not reclaim previously settled wages. A standalone restored older checkpoint
cannot reconstruct the transient posting evidence; the game honestly omits
the unsupported historical breakdown.

When a life ends and an eligible heir continues, ask for the exact pending
inheritance decision. The offer is bound to the recorded deceased parent, heir,
eligible sibling, memory reference and exact allowed sharing amount. The heir
can keep or explicitly share only the offered amount; sharing is a one-time
transfer. A contradictory record is refused, not silently rewritten. Resume
an archived life rather than starting over or retrying a completed decision.
