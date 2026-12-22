# AetherWeave v0.6.0 interoperability evidence

## Scope

The MIT game source is derived from the v0.5.3 engine; the new release preserves the
simulation rules and uses a separate signed, versioned transport. The public tree is a
fresh sanitized snapshot rather than exposing older private development history.

## Observed on the public source candidate

- Fresh macOS ARM64 environment: 1,516 inherited game tests passed. One dependency
  deprecation warning was reported; no test failed in the final run.
- Existing local MCP server: ten tools, 79 simulated years, a generational inheritance
  handoff, stale-revision refusal, and no duplicate inheritance decision.
- Separate local MCP continuity, race, restart, inheritance/family-offer, and life-switch
  tests passed, as did synthetic UI card tests.
- A new Site template generated a fresh Ed25519 signing key outside source and passed the
  local SQLite-backed transport adapter test: read-only empty state, pending not fabricated,
  duplicate idempotency, conflicting/stale decisions refused, cross-player job isolation,
  real Python fresh-life start and exactly-one-year continuation, invalid signatures
  rejected, import preservation with overwrite refusal, and bounded history.

## Observed in a private hosted interoperability lab

- Owner-private ChatGPT Site published a real MCP endpoint and a durable D1 database.
  An authenticated plugin read returned the committed player card.
- The hosted database refused an unsigned runner request. A signed fresh synthetic
  game result committed revision one; the same commit replay was idempotent.
  A separate Python process retrieved the persisted checkpoint, resumed the original
  simulation and advanced exactly one year to revision two. A separate fixture
  remained empty.
- The private owner checkpoint was read back byte-for-byte after migration using a
  recovered encrypted runner-key backup. Player data and private identities are not
  included in this report or in the source release.

## Nonclaims

The Worker is an authenticated durable bridge, not a Javascript rewrite or native
Python Worker. It intentionally never computes outcomes. An available trusted Python
runner is required to service the explicit turn queue. Automated Dot polling is subject
to the user's task limits, so immediate unattended latency is not guaranteed. This is a
single-owner private Site deployment template, not a publicly hosted multi-tenant
service. No claim of universal hosting, whole-system formal verification, or third-party
human certification is made.
