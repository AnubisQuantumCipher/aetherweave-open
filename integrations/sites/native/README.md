# Native Sites playtest

Run the original AetherWeave simulation directly inside a ChatGPT Site, without a continuously running Mac, Python server or external runner. The browser interface and Site-created MCP plugin use the same authenticated, Site-scoped player identity and revisioned D1 save. Each new player starts empty. The deployment does not contain any saved worlds, credentials or private account identities.

## Build from source

Requires Node 22+, Python 3, and Internet access for pinned Pyodide dependencies.

1. In this directory, run `npm ci --ignore-scripts`.
2. Run `python3 build.py`. It checks every upstream input against SHA-256 pins, generates static WASM assets and packages only enumerated source files from this repository. It refuses to overwrite an existing build.
3. Run `node test.mjs`. This performs exact synthetic-game checkpoint comparisons, independent player isolation, duplicate/concurrent decisions, and browser/API interoperability using Miniflare.
4. Create a fresh ChatGPT Site with Worker hosting, then run `node configure.mjs <your-fresh-site-project-id>` here. The generated `dist` is the deployment artifact; it contains the Worker, schema, and hosting manifest. Use the official Sites publishing workflow to publish the new Site. Never reuse another player's project ID.
5. Open the Site, sign in with ChatGPT, and start a new life. If the Site-generated MCP plugin is available in your ChatGPT account, install/connect it and use it in conversation rather than creating a second save.

The release template does not require a runner key, tunnel or extra paid server. ChatGPT Sites access, sharing, availability, quotas and plugin installation are governed by the platform. A Site-created plugin is initially private to its owner; installation by arbitrary other accounts is **not yet qualified**. A standalone shared playtest is staged separately, and the self-deploy recipe remains a fallback. Do not promise unlimited free hosting.

### Boundaries
The game engine is the source of truth. No action is executed without an explicit decision. A successful turn commits exactly one next revision. If interrupted, `retry_pending` can retry the same current pending job without creating another. Unsupported guest identities, stale revisions, cross-player job IDs and anonymous/cross-origin browser writes are refused. This playtest has finite revision and checkpoint limits; it is not an unlimited-scale production service. The web page is a basic playable client, not the full terminal UI.

### Dependencies and licenses
The build downloads upstream Pyodide 0.27.7 (MPL-2.0, with bundled CPython and third-party components under their respective licenses), official wheel artifacts, and Miniflare test dependencies using the pinned npm lock. The build script modifies loader behavior locally to use static Worker modules; no upstream binaries or patched loader source are checked into this repository. Retain upstream license notices and comply with their terms if redistributing a built runtime. See [Pyodide repository and license](https://github.com/pyodide/pyodide/tree/0.27.7) and [CPython license](https://docs.python.org/3/license.html). AetherWeave's own source remains MIT.
