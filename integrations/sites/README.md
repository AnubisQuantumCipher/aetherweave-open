# AetherWeave on ChatGPT Sites — legacy signed runner bridge

**For new installations, use [the native Sites builder](native/README.md).** It executes the same game engine directly in Sites, offers relationship gameplay and a Dot-native dashboard, and does not require a separate runner for native turns. The instructions below apply specifically to the older v0.6.0 bridge; they are retained for owner-private fallback deployments.

AetherWeave keeps the original Python rules engine. ChatGPT Sites hosts the owner-private MCP
transport and revisioned D1 store. The linked plugin accepts explicit player decisions and reports
them as pending, not simulated. A trusted Python runner reads the queued input, runs the real
engine in an isolated SQLite copy and signs the resulting checkpoint. Only the signed, expected
next revision can commit. Each player starts from their own empty state; no developer save is
included. The code is reusable for individual, owner-only Sites, not a shared public multi-user
service. Do not share the Site, credentials or a runner key.

## Requirements and setup

- A ChatGPT account with Sites and creation of Site-hosted plugins available.
- Python 3.11+ with the AetherWeave dependencies, MCP optional extra and `cryptography`.
- Node 22+ (Node 24 recommended for the local SQLite adapter tests) and a shell.
- Your own private ChatGPT Site, its project ID, and an existing supported Site service-access
  credential available through its owner account. Do not paste a token into chat or Git.
- A trusted Linux/Mac runner, e.g. your Dot's cloud computer, for actual execution. The Site
  itself is a JavaScript Worker, not a Python simulation host.

From this directory, ask your Dot/Codex to create a new **private** ChatGPT Site and use its
returned project ID. Run:

```bash
node configure.mjs <your-project-id> <private-key-directory-outside-this-repository>
bash scripts/build.sh
node scripts/validate-artifact.mjs
node test-bridge.mjs ../.. <private-key-directory-outside-this-repository>/signing-key.pem
```

The generated `.openai/hosting.json` and `worker/index.js` contain your Site identity and public
verification key; never commit them to a general public template. Publish the built Site using
the standard ChatGPT Sites workflow (the dist folder includes the D1 migrations and Worker
module). Install the Site's generated MCP plugin from your own account. The first life is empty;
read the current card, then explicitly choose to start a life or advance a year. Do not share
this connection with other players. Each user deploys their own private Site.

## Process queued decisions

Run the actual engine on your trusted computer, not the Site Worker:

```bash
python3 -m pip install -e '.[mcp]' cryptography
cd integrations/sites
python3 runner/process_pending.py --site https://YOUR-SITE.chatgpt.site \
  --site-id YOUR-PROJECT-ID --game-root ../.. \
  --key /absolute/private/signing-key.pem
```

The service-token prompt is hidden. The runner processes at most one queued action by default;
it never invents a move or ages characters automatically. Repeat on demand or arrange a bounded
polling task with your Dot. A regular ChatGPT plugin can queue and poll; when no trusted runner
is available, it honestly remains pending. A true continuously available Python host is needed
for immediate standalone turns. Do not interpret a queued response as a completed move.
Use `--read-only` to inspect pending count; add `--checkpoint-out` to recover a private checkpoint
that is checksum-verified. Keep durable encrypted backup copies and never include game saves in
source. Migration requires a one-time owner-only import ticket and trusted signed checkpoint;
the normal fresh-start path does not require this.

## Assurance and limitations

Locally tested the original Python engine on synthetic fresh lives and real signed next-revision
commits, stale/duplicate rejection, invalid signature refusal, isolated owners, import refusal
when a life exists, and bounded event history. A private hosted D1 test reloaded a synthetic
checkpoint from a separate Python process and advanced exactly one year. Site endpoints require
the authenticated player identity; the service runner uses the owner's Site service access and
its private signing key, not fabricated visitor identity. No public multi-tenant runner,
arbitrary Python-in-Worker deployment or guaranteed 24/7 turn latency is claimed.
The existing simulation has a 1,000-revision cap; hosted checkpoint size is bounded (1.1 million
characters, with a stricter 1.5 MB overall request envelope). Oversize must refuse, never truncate.
