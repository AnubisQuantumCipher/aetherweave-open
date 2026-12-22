# AetherWeave public pilot: open, play, resume

The primary pilot should be a browser link to the independently hosted shared playtest. First-time visitors sign in, start a randomly seeded fictional life in one tap, and can return to the same world on another device. Numeric seeds are optional, not an onboarding requirement. No source download or terminal setup is required for a browser visitor. Games advance only on explicit decisions.

## Evidence gates

| Gate | Evidence required |
|---|---|
| First visit | Actual pilot URL works signed out, presents sign-in, and does not create a life |
| New account | Actual second signed-in adult account sees no life; one tap creates revision 1 |
| Return | Reopening on another device using the same account returns the exact committed card |
| Explicit action | One offered yearly choice advances exactly one year, not twice on double-tap |
| Grounded relationships | Read contact or family details without advancing time; exact offered action commits |
| Interrupted decision | Pending action can be retried once; stale/unconfirmed results never count as success |
| Portable checkpoint | Download personal save to device; only restore to empty compatible account; verify content and subsequent turn |
| Isolation | Two accounts cannot read, mutate or retry one another's jobs or saves |
| Feedback | Ask whether starting and returning felt clear, one confusing point, and one character/choice worth revisiting; don't collect sensitive data |
| Rollback | Keep tested deployment artifact and checkpoint recovery path; do not use private owner saves as pilot fixtures |

Local browser-script contract tests exercise the UI on synthetic responses. Native integration tests exercise distinct synthetic identities and the authoritative engine. Neither constitutes a real cross-account hosting test. A real invited volunteer can run the browser pilot steps only after the owner explicitly approves exposure. Do not contact a volunteer, change Site access, publish, or submit a directory listing as part of this checklist.

## Three access modes

1. **Browser:** Use the shared Site link if and when the separate pilot is deliberately shared. No plugin required. The private game is not a pilot fixture.
2. **Own Site:** Eligible players following the native setup guide can publish their own Site and connect their own plugin. Account and platform eligibility apply.
3. **Shared ChatGPT plugin:** Not qualified for general public distribution. A personal/Pro Site owner cannot currently invite other users to install their Site plugin merely by sharing a URL. Directory submission requires a separate stable authenticated MCP integration and review. See [official Sites plugin guidance](https://help.openai.com/en/articles/20001547-hosting-a-plugin-with-chatgpt-sites), [plugin packaging](https://developers.openai.com/plugins/build/plugins) and [submission](https://developers.openai.com/plugins/deploy/submission). The [submission draft](../integrations/sites/native/submission-draft/README.md) separates known requirements and remaining blockers.

The pilot is voluntary adult entertainment. Its fictional events can include grief, illness, crime, and financial difficulty. Avoid collecting identifiable real-life information and screenshots containing account information, saved-world data, or credentials. There are no automatic yearly decisions, real financial transactions or promises of unlimited free hosting. Dot voice/chat access is client/account dependent, not a guarantee for everyone.

## Bounded admission

The shared Worker enforces up to 100 player admissions and 360 expensive/mutating requests per authenticated owner per server-clock hour. Real Miniflare D1 concurrency tests exercise the admission cap and atomic quota. Existing players remain eligible even when admission closes; a signed-in empty-card read does not reserve a seat. Live public admission depends on deployment and explicit owner approval. Exceeding the budget should not create a life, duplicate a turn, or expose another owner. Display admission and request-limit refusals plainly, without prompting users to bypass them.
