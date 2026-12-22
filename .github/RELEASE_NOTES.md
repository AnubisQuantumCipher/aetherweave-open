# AetherWeave v0.6.0 interoperability playtest

The first source-visible release introduces the private ChatGPT Sites adapter, the existing Python MCP playtest server, and a signed, revisioned transport with an isolated runner. The original simulation rules remain unchanged. Each player starts from their own empty save. No personal game data, credentials or private deployment identity are included.

* A fresh, isolated macOS ARM64 environment passed the 1,516 inherited game tests (one dependency deprecation warning). The new MCP and Sites-specific tests also passed.
* Tested local bridge with real Python simulation, one-year continuation, stale/duplicate requests, wrong signatures, separate owners, migration refusal and bounded history.
* Verified a real owner-private hosted D1 fixture started and resumed through a separate Python process. The hosted plugin can display the existing committed life. A queued turn is not a completed turn; a trusted runner must be available.
* See [Sites setup](../integrations/sites/README.md) and [local MCP](../integrations/chatgpt/README.md).

This is a private-Site deployment template, not a claim of fully autonomous or public multi-tenant hosted gameplay.
