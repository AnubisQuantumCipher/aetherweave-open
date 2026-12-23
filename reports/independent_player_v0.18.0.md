# A Life Worth Returning To — v0.18.0 playability evidence

## Independent model player

A separate GPT-6.2 Sol medium-reasoning evaluator approached released v0.17.0
(80e0b16ef4c04c28df68434905f5358a9fbf5a05) as a player. It read ordinary play
documentation, installed the release source, and played before reviewing the
implementation. Its two disposable Linux x86-64 CPython 3.12.16 stdio MCP
sessions used seed 417; no owner save or live Site was accessed. Network
download/installation troubleshooting is separate from interaction timing.
The 132 chronological MCP results and reproduction report were preserved
privately. No human retention, account or device evidence is implied.

First life-card read to meaningful decision: 14.726 seconds after setup.
The two paths each committed 19 fictional years, reaching age 24 in 2019:

| Route | Recorded result |
| --- | --- |
| Family, work and budget | EMT, secondary education, $61,640.80 savings, no debt, stress 17% |
| Health, higher education, skill and career | EMT, bachelor’s degree, $28,030.32 savings, no debt, stress 25%; a career push raised occupational pay 1.9% |

The evaluator's strongest narrative moment was Yusuf's independent refusal
of a sibling home-readiness proposal: his trust in the player was 5.57
while the player trusted him 55.54, despite a kept childhood promise. The
evaluator expressed interest in returning once to repair the relationship,
but not in committing to a long campaign; this is a model's critique, not
user preference or market demand. Both lives had an ordinary EMT career
assigned; specific occupation selection remains outside this milestone.

## Reproduced failures and corrections

1. **Fresh installation.** MCP 2.4.1 no longer supports the imported
   FastMCP module. Both previously unbounded extras now require
   `mcp>=1.27.2,<2`. Locked MCP 1.27.2 remains unchanged. With a newly built
   wheel and independently created environment, ordinary unlocked extras
   resolved MCP 1.30.0 and passed a real stdio handshake and player turn.
   The full installed-wheel CLI/catalog/UI check also passed.
   An exact fresh unlocked wheel handshake is a named required release step.
2. **Inconsistent memories.** Seed 417, named Yusuf bonding choice, year
   2000 event 0: a guide lead was valid but the contact exact-year query failed
   because the actor was recorded separately from involved participants.
   Both recent and exact-year memories now use a common explicit participation
   predicate, and UI links request that recorded year. Local stdio history
   with a specific year searches the bounded full log, not the recent 256.
   Unrelated events remain absent; no inferred witnessing or private motives.
3. **Opening and return hook.** An evidence-linked read-only guide displays
   a named contact, pending commitment, actual recent NPC initiative, or
   significant recorded event. The first three-step childhood sequence can
   be a promise, next-year choice, and explicit fulfillment. No automatic
   promise, off-screen aging or relationship outcome.
4. **Romance eligibility.** The same conservative checks now determine which
   known contacts are genuinely offered and what blocks an invitation. Existing
   partnership markers identify named counterpart(s) when recorded; absent
   named evidence is reported as such. Eligibility is distinct from consent;
   preview and exact confirmed decision remain mandatory.
5. **Trust context.** Contact reads show bounded directed history entries,
   distinguish edge inputs from measured source-event changes, link older
   commitment history only on exact unique event matches, and explain that a
   complete per-year causal ledger is missing. The next step is an actual
   offered action, not a guaranteed repair or approval. No old history is
   rewritten.

## Independent model retest

The evaluator repeated the failing seed and the first route on sealed
gameplay candidate SHA-256
`4c0910192cfe2b478e01177125a0f27f053342328889ddcf8087997fb1ddb2e6`
before inspecting its code. The exact year-2000 guide event resolved through
contact inspection at unchanged revision 2. A pending promise survived the
process restart exactly at revision 4; explicit same-year fulfillment at
revision 5 increased observed trust from 65.67 to 73.67 and linked the original
promise. Adult negative eligibility correctly omitted invitations and gave
the same blocker on direct preview. A different seed (418) offered four
eligible adults; Iris's preview independently refused for lack of positive
recorded contact, with no mutation. At 24 Yusuf still declined the savings
goal; the model chose an actually offered appreciation, moving revision 23
to 24 without changing the year, trust 5.57 to 6.57, and recorded event 78.

A short adult voice check-in fell from 103 to 44 words; complete plan details
remain accessible. Annual story text remained typically 107 words and some
ordinary outcomes were repetitive. Independent fresh unlocked source install
resolved MCP 1.30.0 from a copied package cache and passed the real blank
life-card handshake. Cold-registry access timed out, so that specific network
path was not independently qualified. The root separately ran a fresh unlocked
wheel install and handshake. The evaluator's feedback about missing trust event
indexes and ambiguous existing-partner explanations prompted additional
root tests for exact unique promise matching and recorded partner markers.

## Reproduction and boundaries

Run `python -m pytest tests/test_independent_player_v018.py`,
`node integrations/chatgpt/test_card.mjs`, and the native browser/Worker
qualification tests from the pinned source. The release admission workflow
enforces the required CI jobs and tested artifact digests. Local tests are
not whole-system formal proof; the unchanged Ada/SPARK scalar kernel is
separately proved on the strict Linux CI gate.

Human onboarding on a distinct real account, actual voice/device behavior,
a natural ten-lifetime campaign, long-term retention, more varied ordinary
stories and selecting a particular career remain open. Do not count this
synthetic evaluation as 1 of 30 independently observed human participants.
The goal of this milestone is a more honest and usable conversation loop,
not a declaration of commercial readiness or superiority over other games.
