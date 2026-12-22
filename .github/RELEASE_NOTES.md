# AetherWeave v0.6.1 native Sites playtest

Runs the original simulation directly in a hosted Worker using a pinned Python WebAssembly runtime, without an external runner. Browser and ChatGPT MCP controls use the same authenticated per-player state and atomic revision checks. A fresh deployment contains no personal saves or credentials.

* Build from source with SHA-256-pinned Pyodide inputs; private values and generated binaries are not checked in.
* Sixteen synthetic game transitions reproduced the native checkpoint fingerprints; separate-player, stale/competing decision, authentication and browser/API continuity controls passed.
* Fixed nondeterministic marriage metadata through the existing stable hash helper.
* Shared Site distribution to arbitrary external accounts and scale remain unqualified; the self-deploy path is documented.
* Follow the [native hosting guide](../integrations/sites/native/README.md).

This remains an interoperability playtest, not a stable production or public-scale claim.
