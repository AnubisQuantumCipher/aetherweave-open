# One paid inventory count per working adult per year

## Why separate work

The employee's annual salary is a quote. Ordinary work sessions use time and can improve job performance. The annual budget uses the occupation at settlement, including a possible zero wage, a 50% sick-pay factor and a 70% intensive attendance factor when applicable. Death or incarceration can suppress the posting entirely.

Let A be a salary installment already spent, W the final net wage and R the remaining nonnegative payment. A + R = W must hold. A reachable W = 0 implies A = 0 if borrowing and clawback are forbidden. A positive guaranteed advance therefore requires a new vested wage entitlement and a partial-year payroll policy. Neither exists here.

## Fictional contract

The game offers a separate fixed-fee inventory count. The modeled payer is external to the character economy, like salary income. This job consumes a real personal activity slot. It creates no employer relationship, occupational experience, skill reward, loan or NPC debit. The rates are game design choices.

* Require a living working-age adult, age 18 through 72, outside retired, incarcerated and hospitalized states. No salaried job is required. Recheck eligibility on confirmation.
* Use the existing current-money rules, cash cap, day, action and event limits. Require one standalone job for exactly 120 minutes, fixed subject inventory and zero requested amount. Spend nothing. Confirm a later purchase separately.
* Require a fresh revision, the exact offer digest and explicit player choice. Stage and replay the complete change before committing. Any failed prerequisite leaves the prior world intact.
* Gross 3,200 cents at a fictional $16 per hour. Withhold 640 cents once. Credit 2,560 cents through a single canonical liquid-savings posting. Test the cap before posting. Retain zero salary advances and zero unpaid inventory balance.
* Project a maximum of one confirmed inventory step for each actor and simulated year from the existing event log. Keep the actor, year, versioned job, time, amounts and step index in the receipt. The plan digest binds its original state. Reject altered or duplicated economic evidence. Restore requires a trusted checkpoint envelope. Structural validation alone cannot establish its provenance.
* This job ends on confirmation. A later career change, hospitalization, study, unemployment or death cannot reopen it. Existing budget expenses and inheritance can consume the money. An heir has a distinct actor identifier. No claim, remaining payment or obligation transfers.

## Accounting invariant

All amounts below are integer cents. For a year with this task and a recorded annual budget, let G and T be the actual annual gross and tax. Remaining annual net wage = G − T. Total net earnings before expenses = 2,560 + G − T = (3,200 + G) − (640 + T). This is an identity under the separate tax bases. It makes no assumption about the eventual wage amount. The annual budget receives G only. Its opening cash already reflects the inventory job and any subsequent spending. No budget means the annual net and combined figure are unknown. Never turn a missing posting into an inferred payment.

The annual decomposition is independent of whether the player prepaid rent or paid for a course. The established housing offset applies once. The prior vocational payment is evidence only. The annual income account continues to describe the annual salary calculation. The combined figure is a report, never another posting.

## Player entry point

Preview through preview_life_action with kind everyday and the following parameters. A confirmed life_action_decide needs the unchanged parameters, current revision, offer digest and applicable surface epoch.

```json
{"actions":[{"kind":"inventory_count_v1","subject":"inventory","minutes":120,"amount_cents":0}],"budget_cents":0}
```

Existing actions keep their economic effect and historical text. No migration assigns earnings to old sessions. Readers that predate inventory_count_v1 may reject a save containing the new activity. Preserve the pre-upgrade backup and qualify forward recovery before use. Never discard subsequent player progress to force a downgrade.
