# AetherWeave — Word Is Bond

**Your voice starts the conversation. Your confirmation makes a choice part of the world.**

AetherWeave is Dot-first. The spoken word is the interface. You can ask Dot
to help plan a move, make a promise or talk through a difficult decision.
Dot checks what the simulation supports, resolves who and what you mean,
and brings you a proposal. You can ask questions, change the terms or decline.

The second meaning is commitment. Confirming a promise creates an obligation
someone can remember. Confirming an invitation records the other person's
answer, even when they decline. A choice carries consequences without
guaranteeing an outcome. The world remembers the recorded action. A narrator
cannot turn an unconfirmed idea into a fact.

## How to play

**“Can I buy a place in Ashford and move this summer?”** Dot looks up actual
location IDs and asks which activity day you mean. A studio costs $30,000
in fictional money and adds $28,500 to the aggregate property balance. The
separate move costs $400. If either step is unavailable, neither commits as
part of this plan. A generic starter-home asset never becomes a title by
itself. You may own a studio in each registered location, occupy one, and
retain individual title after a separation. No mortgages, sales, jointly
owned title, eviction, inheritance of deeds or real transactions are modeled.

**“I want to work in a kitchen. Can we fit a class around my job?”** A
vocational session takes at least an hour and costs $25 per session. Complete
exactly 480 minutes across sessions for a fictional certificate. Kitchen,
bookkeeping and digital design respectively help qualifying applicants for
chef, accountant and designer. The acceptance probability gains 12 percentage
points, capped at 98%. Education, skill and other prerequisites remain. No
license, salary or job is guaranteed. Mentoring and delivery assignments
require current employment and affect performance and stress. They pay no
extra salary. Each track allows three assignments per year.

**“Spend an hour helping my friend, then arrange counselling for me.”**
An adult reciprocal contact can accept or decline a practical visit. Accepted
visits can reduce their stress and cost you energy modeled as stress. A
decline consumes the offered activity slot but changes neither person's
stress. There are four offers per year per person. Counselling and physical
wellness each allow two $35 appointments per year, with bounded mental
stability or vitality effects. There is no diagnosis or treatment advice.

**“We got engaged. Are we both ready to marry and live together?”** The
wedding requires an accepted proposal in the current committed relationship.
A separate invitation to share an occupied studio may still be declined,
including for career or autonomy reasons. Consent is checked against the
recorded person and the current relationship. Sharing moves the spouse
without transferring title. The player can end the marriage unilaterally
through the relationship withdrawal preview marked as divorce. This ends
household membership without moving anyone to an invented address or
dividing money. A different eligible partner needs their own evidence and
answer. The prior record stays visible. Sixteen journeys fit in a world,
including the latest. A closed pair cannot reopen the same journey.

**“What does getting married change?”** Ask Dot who you married, where you
live and whether you share a home. A ceremony changes both partners’ status.
Moving in takes a separate yes. A decline leaves each address alone. Death
ends the current union and the surviving player can see their widowhood.
Legacy counts the longest continuous marriage, including a completed one.
An heir keeps the family history and the existing estate rules apply. The
heir receives no spouse, consent or individual deed through succession.

**“Can we try for a child?”** Family planning in this relationship is
unsupported. That says nothing about your partner’s wishes. A wedding or
shared home never authorizes a pregnancy or adds a child. Existing children
keep their own family links.

**“Keep everyday spending under $100 this year and pay $10.01 toward
utilities.”** Set a limit of 10,000 cents and a payment of 1,001 cents.
The adjustable limit includes earlier everyday spending this year. It cannot
be lowered below that spending. It excludes separate journeys, outings and
annual simulation expenses. Optional utilities and communications invoices
start each year at $120 and $45. Partial payment reduces the amount remaining.
There are no automatic debits, interest, penalties or carryover.

## Client contract

1. Read the current card and `life_action_catalog`. For everyday actions,
   inspect `kinds[0].availability.contracts` for prices, subjects, occupancy,
   progress, invoice balances and the last used activity day. The independent
   eligibility and resource checks run on the actual ordered preview.
2. Translate intent without replacing missing mechanics. A missing kind
   means unsupported. An unaffordable move is blocked. An eligible person
   saying no is an independent simulated decision. A preview alone records
   none of them. Clarify material terms before committing.
3. Call `preview_life_action` with the exact structured terms, for example

```json
{"kind":"everyday","parameters":{"actions":[
  {"kind":"set_limit","subject":"","minutes":15,"amount_cents":10000,"day":50},
  {"kind":"pay_bill","subject":"utilities","minutes":15,"amount_cents":1001}
],"budget_cents":1001}}
```

4. Present the day, time, people, terms, measured effects, quote and responses.
   Use an explicit player confirmation. Re-preview edits. Submit identical
   kind and parameters with the returned digest and revision to
   `life_action_decide`. Hosted mutations also require the current epoch.
   Read the committed receipt. A changed save or invalid step requires a
   fresh preview. A declined offer can be recorded without its proposed effect.
5. One plan occupies one activity day and contains one to four steps totaling
   at most eight hours. The optional first-step day is 1–365, strictly after
   the days already used. Otherwise the next day is chosen. Completed trips
   consume consecutive days. Skipping days earns nothing. This calendar does
   not schedule clock times, age the player, or reserve every other legacy
   interaction. The annual clock moves through separate annual actions.
   The existing caps of 24 plans and 9,600 activity minutes still apply.

All prices and effects are fictional. The existing bounded scalar and cent
authority remains in use. Consent, evidence, histories, transport and storage
are application logic tested separately. No claim of whole-application proof
or unrestricted natural language understanding is made.

