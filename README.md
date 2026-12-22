# AetherWeave: Sovereign Life Simulator

**A deeply emergent, local-first life simulation game.** One life (birth → death) with compounding consequences, a Gompertz–Makeham mortality model, 44 specialist agents, multi-generation family tree, data-driven legacy ribbons, full postmortem with god-view lineage, Markdown memoir + matplotlib viz exports, an internal Auditor that runs a 20-life strategy sweep, and a structured-state SSOT (single source of truth) contract that keeps every narrator faithful to the same world.

Local-first and private by default. Runs beautifully on Apple Silicon (M-series) or any decent PC. Optional hybrid with local Ollama or xAI/Grok for prose and natural-language action parsing — never authoritative for stat truth. Beautiful dark-themed Textual TUI; full MCP server so you can play from Claude Desktop, Claude iOS, Grok mobile, or any MCP-aware client — same life resumable from supported connected clients while a trusted engine runner is available.

---

## v0.6.1 — Native Sites playtest

Run the original engine directly in ChatGPT Sites with a browser client and MCP tools sharing one authenticated save. See the [native hosting guide](integrations/sites/native/README.md).

## v0.6.0 — ChatGPT and Dot interoperability playtest

AetherWeave is now open source with a reusable, owner-private ChatGPT Sites bridge. Start your own fictional life from a clean seed, then use its generated plugin from ChatGPT or Dot. The game stores its world separately from chat history. An authenticated, revisioned Site database holds committed saves and queued choices; the original Python engine alone generates the events, choices, and consequences.

| Surface | What works |
|---|---|
| Local terminal / standard MCP | Existing full local-first Python simulation and player-owned saves |
| Private ChatGPT MCP app | Life card, start, year decisions, family and inheritance choices, pause/resume, recap and recorded history |
| ChatGPT Sites bridge | Authenticated player-owned save, revision protection, signed engine commits and queued turns |
| Dot | Runs the existing engine against queued decisions on its cloud computer, with backups external to that computer |
| Independently hosted Python runner | Process queued decisions without the player’s desktop being online |

[Set up ChatGPT Sites and the trusted engine runner](integrations/sites/README.md) · [Local MCP setup](integrations/chatgpt/README.md).

**Important:** the Site is a durable authenticated transport, not a port of the Python engine to JavaScript. A queued decision does not advance the world until a trusted runner processes it. Standalone immediate play requires an available runner; ordinary ChatGPT cannot wake an offline Mac. Each installation starts empty. No developer save, private credentials, or personal Site configuration is shipped. This is an interoperability playtest rather than production multi-tenant hosting.

## What's fixed in v0.5.3

- **Family changes stay in sync with the story.** During an active prison sentence, the game skips the family simulation before it can add unrecorded children or marriages. Normal family simulation resumes when the sentence ends. Family events already recorded before a conviction in the same turn still count.
- **Existing saves remain readable.** Historical records are not rewritten. A 61-turn MCP replay and four regression tests verified the fix, including a saved handoff to the next generation.

## What's fixed in v0.5.2

- **MCP choices do what the menu says.** Submit an exact menu label to use the listed category and intensity. For example, “Spend time with friends and family” stays Social when offered as Social, and “Tend to health” uses the offered strength. Other prose still goes through the intent parser.
- **The story cannot randomly announce a first child.** A birth now comes from the family simulation, which creates the child and links them to the family tree. A real birth can stop an MCP turn so the player can respond. Existing saves remain compatible; historical text is not rewritten.
- **Includes the v0.5.1 fixes.** Career focus shows the actual tradeoff, wedding entries refer to recorded marriages, and memoirs give life events priority over repeated choice labels.

**Playtest:** 64 years through the MCP interface, all nine exact menu selections checked, a server restart, a separate parent-to-child handoff, and 64 full simulated lives. See [release notes](.github/RELEASE_NOTES.md).

## Tested verification (fresh clone)

The v0.6.0 public snapshot passed all 1,516 inherited game tests in a fresh macOS ARM64 environment, and the separate ChatGPT/Sites tests passed; see [interoperability evidence](reports/sites_interop_v0.6.0.md).

Every command below passes on the current `master`. GitHub Actions
(`.github/workflows/ci.yml`) runs the test suite, the SSOT property
invariants, the deterministic sim smoke, the strategy harness, and an MCP
tool-registration self-check on every push and pull request; the rest are
verified manually before release.

```bash
cd /path/to/aetherweave
uv sync

# Full test suite — tests across unit, integration, property (hypothesis), sim, UI snapshot, MCP, autoplay, SSOT invariants.
uv run pytest -q

# Property invariants — 11 SSOT contracts × 6 seeds = 66 cases.
uv run pytest tests/property/test_coherence_invariants.py -v

# Headless smoke — 2 deterministic lives, 30 years each, fixed seed.
uv run aetherweave sim --lives 2 --years 30 --seed 1729

# 20-life strategy sweep + balance report under reports/audit_<seed>.md.
uv run aetherweave audit --seed 500

# Single-life harness (5 strategy bots, CSV + outliers).
uv run python -m scripts.sim_harness --lives 10 --seed 123 \
    --strategies family,career,risk,hedonist,balanced

# New life + interactive TUI.
uv run aetherweave new --seed 42
uv run aetherweave list
uv run aetherweave play <id>

# After death — continue as a child (carries world state + inheritance).
uv run aetherweave continue <deceased_id> --as-child <child_id>

# God-view browser over every saved life (read-only postmortems + lineage tree).
uv run aetherweave god

# Memoir + viz exports.
uv run aetherweave export <id> --memoir
uv sync --extra viz
uv run aetherweave export <id> --viz       # writes life curves, timeline, family tree
```

> "Good" and "bad" emerge from your reflection and the ripples — not developer labels. Bold plays can win spectacularly or fail catastrophically. Consistent investment compounds realistically (family, skills, health, reputation). The world and NPCs live autonomously.

Inspired by the best of BitLife (addictive "one more year"), Crusader Kings 3 + Dwarf Fortress (systemic emergence), Stanford generative-agents memory research, and the Tamagotchi / Animal Crossing offline-progress school — all wrapped in a sovereign, high-assurance package.

---

## SSOT — structured state is the single source of truth

Every narrator, every agent, every prose surface speaks from the same structured world. A `LifeContext` derived from `WorldState` (status: free / incarcerated / hospitalized / retired / unemployed / deceased, driving cause, remaining sentence, allowed event categories, suppressed agents, forced-zero income, growth factor) gates every per-tick decision in the Director. The classifier, finances, location, sentence ledger, narrator, and achievement notifier all read it.

This means:
- The Director's tick filters agent output by `allowed_event_categories` — an incarcerated protagonist cannot get marriage events or skill milestones.
- `get_canonical(life_id)` returns the SSOT prose every client (Grok, Claude, the TUI) sees. There is no "free drug lord" / "incarcerated arsonist" drift between universes.
- Every `Event` carries an `origin=` provenance string (`agent:coherence`, `authored`, `rule:engine`, etc.) — invariant 7 enforces zero `legacy` origins in 66 property cases.
- Achievement ribbons are idempotent on the persisted `earned_ribbons` set.
- Finance physics is explicit: 5%/yr passive growth above the $100K floor, 30% asset forfeiture on caught crimes (robbery, fraud, embezzlement, drug_kingpin, cartel, human_trafficking).
- The MCP server gates concurrent Grok + Claude + autoplay access on a non-blocking lifelock.

The 11 invariants under `tests/property/test_coherence_invariants.py`:
1. Incarcerated status silences freedom-coded agents
2. Deceased protagonist emits zero events
3. `earned_ribbons` set is unique
4. Prose faithfulness — structured state matches narration
5. `investment_growth_factor=0` produces no growth
6. Sentence ledger ticks consistently (`sentence_year_of_term ≤ sentence_total_years`)
7. Every event has a non-`legacy` origin
8. Same seed → bit-identical event-log across two runs
9. Age/clock coherence — the clock advances exactly 1/tick, every event carries its tick's year, derived age stays in human range
10. Lineage pointer integrity — every graph edge and FamilyTree pointer resolves; parents/children maps are exact inverses
11. Death-state gating — the fatal tick leaves `death_year` stamped, status `deceased`, occupation cleared, income zero

Invariants 9–11 are regression-derived: each pins a bug class observed in live diagnostic sessions (age drift, lineage indexing, death-screen desync) so the contract grows from evidence, not just design intent.

---

## Author mode — type what happens, the world manifests it

The `author_event` MCP tool (or "Custom..." in the TUI) takes free prose and produces a load-bearing world mutation:

1. **Rule-based classifier** runs first — 282 patterns (27 built-in + 255 across 10 BitLife-grade domains):
   - `dark_crime` (heist, fraud, arson, blackmail, drug trade, racketeering)
   - `career_path` (founded a startup, made partner, won a Nobel, got fired)
   - `civic_politics` (ran for office, won the senate, scandal, impeached)
   - `mafia_organised` (made man, capo, underboss, RICO indictment, witness protection)
   - `cult_religious` (founded a cult, mass apostasy, excommunication, ordination)
   - `relationships_adult` (affair, polycule, divorce, custody battle, second marriage)
   - `identity_body` (gender transition, plastic surgery, name change, body mods)
   - `paranormal_mythic` (cursed, possessed, exorcism, voodoo doll, contact with the dead)
   - `mental_chronic_health` (psychotic break, MS diagnosis, chronic fatigue, addiction recovery)
   - `lifestyle_extreme` (became a hermit, joined a circus, went to space, summited Everest)
2. **Magnitude parser** reads dollar amounts (`$2M`, `one billion`), durations (`ten years`, `a decade`, `life sentence` → 99 years), and prose overrides (`caught`, `sentenced`, `got away`).
3. **Karma + severity hard-clamped** (`karma ∈ [-30, +20]`, `severity ≤ MAJOR`).
4. **LLM fallback** (`AETHERWEAVE_LLM=...`) for prose with no pattern match — server-side reconciliation, never client-side.
5. **Mutations land in structured state** — crime records, finances, location, identity, mafia rank, cult followers, paranormal marks, lifestyle path. Caught crimes trigger asset forfeiture + sentencing + the `coherence` agent narrating "Year N of M behind bars" every tick until release.

Karma physics: good karma compounds (passive growth holds, opportunities ripen); bad karma forfeits assets, locks income, and seeds long-horizon consequences in the ripple system. **There is no "win" — only stories and vectors.**

---

## What's shipped (v0.5.0)

**Core simulation**
- Pydantic v2 strict models (`Character`, `WorldState`, `HealthState`, `CareerState`, `RelationshipGraph`, `ReputationVector`, `FamilyTree`, `TraitVector`, `LifeContext`).
- Seeded, category-isolated RNG — same seed + same action sequence → bit-identical core `WorldState` (LLM prose excluded from equality).
- Pure rules under `simulation/rules/*` — career, health, mortality, finance growth, finance forfeiture, skills.
- Gompertz–Makeham mortality with multiplicative modifiers from vitality, stress, chronic conditions, wealth proxy, and lifestyle hazard ratios.
- 66 data-driven event templates + 282 author-mode pattern matchers (27 built-in + 255 across 10 domains) + cultural-event catalog.
- Consequence + ripple system with short / medium / long trackers and reputation vectors that bias future rolls.

**44 specialist agents (Director-orchestrated)**

Core: `biology`, `career`, `social`, `family`, `world`, `legacy`, `event_curator`, `narrative_weaver`, `memory`, `consequence`, `coherence`, `achievement_notifier`.

Life-stage + skill: `education`, `skill_ladder`, `aspirations`, `mentor`, `children_growth`.

Health + mental: `stress`, `therapy`, `grief`, `funeral`, `health_screening`, `substance`.

Social + relationships: `dating`, `wedding`, `religion`, `cultural_event`, `pets`, `volunteer`.

Career + finance: `finances`, `crime`, `travel`, `hobby`.

World shocks: `pandemic`.

Depth systems: `npc_background` (the world ages/marries/dies around you), `emotion` (7-axis Plutchik mood), `stress`+`coping_cascade` (break → addiction/withdrawal/workaholism → real costs → recovery), `secrets` (CK3 kompromat: uncaught crimes resurface), `habituation` (deeds ledger — what you DID, never decays), `inner_voice` (the council in your head — traits/mood/bloodline/ghosts argue in the prose), `clock` (visible ticking countdowns).

The Director derives `LifeContext` at the top of every tick, attaches it to the world transient, and filters each agent's output through `allowed_event_categories`. Suppressed agents skip entirely. `coherence` always runs.

**Beyond the agents** — a Quality-Based Narrative storylet engine (Fallen London: events gate + grant named qualities, unlocking multi-year arcs), pre-simulated world history (named historical figures + three-generation ancestry whose traits blend into you), a signed, tamper-evident tombstone, aspiration milestone trees, and Total Recall (the LLM-player reaches back across decades into a Stanford-ranked memory store — real, consistent memories, never a hallucinated past).

**SSOT contract**
- `LifeContext` 6-tier priority: deceased > incarcerated (dominant conviction = longest-remaining caught crime) > hospitalized (chronic condition with severity ≥ 0.5) > retired (age ≥ 67) > unemployed > free.
- `canonical_summary(world)` — deterministic prose derived purely from structured fields.
- `invariants_ok` flag + violation list on every `get_canonical` call.
- 11 property invariants × 6 seeds = 66 cases enforce the contract.

**Family + legacy + god-view**
- Multi-generation parentage, marriage, children (`models/family.py`).
- `continue` CLI continues as a child; prior event_log, macro_events, characters, graph preserved.
- 65 data-driven legacy ribbons in `data/legacy_ribbons.yaml`. Unknown criteria fail closed.
- God-view lineage tree + per-character memoir affection bands.

**LLM (optional, sovereign, defensive)**
- `llm/client.py` — `NullLLM` primary. OpenAI-compat lazy client for Ollama / LM Studio / xAI Grok.
- `llm/intent.py` — natural-language action parsing → strict `ActionIntent`. Rules-first heuristic fallback so the LLM is never load-bearing.
- `simulation/llm_classifier.py` — author-mode prose fallback when patterns don't match. Hard clamps on karma + severity.
- NarrativeWeaver uses templates first, LLM as flavor seasoning only.

**UI (Textual, dark mythic theme)**
- Live dashboard, decision screen with menu + free-text custom actions + preview.
- Postmortem screen (vital arc + chapters + ribbons + reflection + lineage tree).
- God-view browser over every saved life (read-only).
- 8-template new-tie title pool with weaver-side dedup.

**Exports**
- Memoir (`exporters/memoir.py`) — 5 chapter narratives via `NarrativeWeaver.chapter_summary`, print-friendly Markdown.
- Viz (`exporters/viz.py`, gated on `viz` extra) — life curves, event timeline, ASCII + matplotlib family tree.

**Challenge modes**
- 7 starts in `data/challenges.yaml` (different trait baselines, era weights, career sectors).

**Auditor (internal balance subagent)**
- `aetherweave audit --seed N` runs the 20-life 4×5 strategy sweep and writes `reports/audit_<seed>.md` with six checks: degenerate loops, solved strategy, death-cause balance, ribbon distribution, determinism re-check, honest-null fallback.

**Autoplay (background life progression)**
- `set_autoplay(life_id, tick_minutes)` enables ticking-while-you're-away.
- `pause_life` / `resume_life` for explicit control.
- `get_recap(life_id, since_year=...)` — "what has she been up to?" summary.
- macOS LaunchAgent `com.aetherweave.autoplay` keeps it running across reboots.
- Non-blocking lifelock prevents Grok / Claude / autoplay from stomping each other.

**MCP server (42 tools, OAuth 2.1 + PKCE)**
- Claude Desktop / Claude iOS / Grok mobile / Claude Code / any MCP client.
- `play_turn` — the one-call play loop: act in prose, live forward to the next meaningful decision point, get situation + stakes + choices back.
- Same life resumable from any client — server is stateless across tool calls.
- 4-digest attestation on tool invocations; full provenance via `Event.origin` + `Event.cause_id`.

**Testing discipline**
- Tests across unit, integration, property (hypothesis), sim harness, UI snapshot, MCP, autoplay, SSOT invariants.
- 5 strategy bots (family_first, career_climber, risk_taker, hedonist, balanced).
- Determinism is enforced by the audit, not a one-off script.
- Concurrency-aware tests for the autoplay lifelock.

---

## Architecture (high level)

```
Player (menu + free text + author_event) <-> Textual UI / MCP tools / Claude iOS / Grok mobile
          |
          v
Director (orchestrator, LifeContext gate, coherence, LLM budget)
  | rules (pure)          | 44 agents (registered specialists)
  v                       v
Core Simulation (seeded RNG, health/aging, career, graph, ripples, family, world)
  + LifeContext (status / driving cause / sentence / allowed categories / suppressed agents)
  + Consequence (short/med/long trackers + reputation vectors)
  + Persistence/Memory (hierarchical: context, episodic, semantic, reflection)
  + Narrative Weaver (templates + optional LLM + canonical_summary)
  + AchievementNotifier (idempotent on persisted earned_ribbons)
          |
          v
Optional LLM (lazy OpenAI-compat: Ollama primary, xAI/Grok, Null fallback)
          |
          v
Persistence (atomic per-life JSON / JSONL + manifest.json + non-blocking lifelock)
```

Pure rules are always sufficient and deterministic. Agents enhance with proposals, autonomous evolution, and prose. LLM is strictly optional seasoning. The SSOT is the contract that keeps every layer honest.

---

## Development & contributing

See `AGENTS.md` for the full extension contract — adding a new agent / event pack / ribbon / challenge mode / author-mode pattern domain, SSOT invariants, balance discipline, and the harness + auditor protocol.

**Local dev**:
```bash
uv sync
uv run aetherweave --help
uv run pytest -q
uv run aetherweave audit --seed 500
```

**Roadmap from here** (post-0.5.0):
- More author-mode domains (sports, science, military, exploration).
- Plugin loader for event packs + ribbons.
- Historical eras (medieval, industrial, near-future) as data-only swaps.
- Optional vector-cosine semantic memory.
- iOS-native viewer that subscribes to live SSE from the MCP server.

**Testing mindset**: Property tests over scenario tests, full-life harness with strategy bots, determinism + concurrency, no fabrication (every claim backed by run output + seed + choices).

---

## Data & privacy

All state lives in your control (`~/Library/Application Support/AetherWeave/` on macOS or platformdirs equivalent). No telemetry. Witness-like ephemeral LLM context is not persisted beyond the turn. Exports are plain files you own. The MCP server's bearer token + OAuth client registry live in `0600` files alongside the per-life JSON store.

---

## License

MIT. Open for sovereign use and extension.

---

## Browser preview (textual serve)

Drive the TUI from a browser tab instead of a terminal. AetherWeave exposes a packaged `aetherweave-web` entrypoint that wires the right app target through [`textual-serve`](https://github.com/Textualize/textual-serve).

`textual-serve` is an optional dependency — pull it in via the `web` extra:

```bash
uv sync --extra web                    # if you're using uv
pip install 'aetherweave[web]'         # from a published wheel
pip install textual-serve              # direct install
```

Then launch:

```bash
aetherweave-web                        # packaged console script (pinned app target)
uv run textual serve aetherweave       # or invoke textual-serve directly
```

If the extra isn't installed, `aetherweave-web` fails closed with an install hint and exits 2 — it does not silently fall through to a missing binary.

Note: `textual serve` is single-player and server-side — one browser session per process, and the simulation runs on the host machine. Spin up another instance if a second pair of eyes wants to watch a different life.

---

## Play from your phone or laptop (MCP server)

AetherWeave ships an MCP server (`aetherweave-mcp`) that exposes the game as tools any [MCP](https://modelcontextprotocol.io)-aware client can call — Claude Desktop, Claude iOS, Claude Code, Grok mobile MCP connector, custom clients. You play by chat: "start a new life", "step a year", "I want to start a cult", "show my postmortem", "I just pulled off a $2M armored car heist", "set autoplay to a tick every 5 minutes".

### Install

```bash
uv sync --extra mcp                    # with uv
pip install 'aetherweave[mcp]'         # from a published wheel
```

### Tool surface (42 tools)

```text
Lifecycle:           start_new_life       list_lives          continue_as_child
                     eligible_children    pause_life          resume_life
Play:                play_turn            step_year           fast_forward
                     submit_action        author_event        available_actions
Read:                get_state            get_canonical       get_recap
                     get_diary            get_memoir          get_postmortem
                     get_tombstone        verify_tombstone    get_world_history
                     recall_memory        god_view            list_challenges
                     server_info
Status surfaces:     political_status     mafia_status        cult_status
                     identity_status      aspirations_status  secrets_status
                     inner_voices         self_knowledge      how_they_see_me
                     list_clocks          list_qualities      habituation_status
Autoplay:            set_autoplay
Internals:           run_balance_audit    run_headless_sim    run_strategy_harness
                     export_visuals
```

`play_turn` is the one-call play loop built for LLM players: pass what you do
as free prose (or nothing, to drift) and it advances time until the next
*meaningful decision point* — death, arrest or release, a clock going
critical, an aspiration milestone, a new ribbon, fresh blackmail leverage, an
exposed secret, or a high-signal event — then returns the stop reason, the
turn's headline events, the current stakes (clocks, warnings, aspirations,
leverage), and the choice menu for the next call. One tool call per dramatic
beat instead of a step_year / get_state / available_actions round-trip.

The server also ships an MCP **prompt** (`inhabit_life`) that boots any
client into first-person play: want things, recall real memories before big
decisions, play the gap between self-image and truth.

Every tool returns structured JSON; the wire format includes `Event.origin` + `Event.cause_id` provenance.

### Local clients (stdio)

For Claude Desktop / Claude Code / any local MCP client, configure with the stdio transport (default):

```jsonc
// ~/Library/Application Support/Claude/claude_desktop_config.json
{
  "mcpServers": {
    "aetherweave": {
      "command": "aetherweave-mcp"
    }
  }
}
```

Restart the client. The 42-tool surface appears in the tool picker.

### Remote clients (Claude iOS, Grok mobile, web)

Claude iOS and Grok mobile speak OAuth 2.1 + PKCE to remote MCP servers. The server ships a built-in authorization server (PKCE-required, client_secret_post, dynamic client registration disabled by default with `grok` + `claude` pre-registered):

```bash
# 1. Set a long bearer token. Remote transports refuse to start without one.
export AETHERWEAVE_MCP_TOKEN="$(openssl rand -hex 32)"

# 2. Run the server.
aetherweave-mcp --transport streamable-http --host 127.0.0.1 --port 8000
#   streamable-http endpoint:   http://127.0.0.1:8000/mcp
#   OAuth authorization server: http://127.0.0.1:8000/.well-known/oauth-authorization-server

# 3. Expose it via a tunnel (a named tunnel keeps the URL stable):
cloudflared tunnel --url http://127.0.0.1:8000
# or:
ngrok http 8000
```

In Claude iOS / Claude Desktop "Custom Connector" or Grok's MCP connector:
- URL: your tunnel's `/mcp` endpoint
- Auth: OAuth (the client redirects through the server's `/oauth/authorize` flow)
- Pre-registered client IDs: `claude`, `grok`

The server is stateless across tool calls — every tool loads from disk, mutates, and saves atomically — so the same life is resumable from any MCP client. Persistence lives in the same `~/Library/Application Support/AetherWeave/lives/` directory as the CLI; `aetherweave list` / `aetherweave play <life_id>` will see what you played from your phone.

### Keep it running on macOS

For a durable local server, install the LaunchAgent. It writes a `0600` bearer-token file, starts the streamable-http server at login, and `launchd` restarts it after crashes or wake-from-sleep:

```bash
uv sync --extra mcp
aetherweave-mcp-launchd install --transport streamable-http --host 127.0.0.1 --port 8000
aetherweave-mcp-launchd status

# Use this token in remote clients as Authorization: Bearer <token> (or via OAuth flow)
cat "$HOME/Library/Application Support/AetherWeave/mcp_token"
```

The local endpoint is `http://127.0.0.1:8000/mcp`. For mobile, put a stable tunnel in front of it. A quick `cloudflared tunnel --url ...` is fine for testing, but its public URL is temporary. For a connector you expect to keep using, use a named Cloudflare Tunnel / ngrok reserved domain / your own reverse proxy so the public URL remains stable.

For ngrok, allow the exact public host so FastMCP's DNS-rebinding protection accepts tunneled requests:

```bash
aetherweave-mcp-launchd install \
  --transport streamable-http \
  --host 127.0.0.1 \
  --port 8000 \
  --allowed-host your-domain.ngrok-free.dev \
  --allowed-origin https://your-domain.ngrok-free.dev

ngrok http 8000
```

For autoplay on the same machine, install the autoplay LaunchAgent too:

```bash
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.aetherweave.autoplay.plist
launchctl list | grep aetherweave
# com.aetherweave.mcp      — MCP server (Grok + Claude entry point)
# com.aetherweave.autoplay — background per-life ticking
# com.aetherweave.ngrok    — tunnel
```

Important laptop boundary: a sleeping Mac cannot serve network requests. The LaunchAgent restores the MCP server when the Mac wakes or you log back in; it does not keep the hardware awake. If you need phone access while the lid is closed, keep the Mac awake on power or run the MCP server on an always-on host.

Useful maintenance commands:

```bash
aetherweave-mcp-launchd status
aetherweave-mcp-launchd uninstall
tail -f "$HOME/Library/Logs/AetherWeave/aetherweave-mcp.err.log"
```

---

## Notes on the `computer-use` MCP

The Anthropic `computer-use` MCP is a separate process spawned by your local client (Claude Desktop or Claude Code). It's not part of AetherWeave and AetherWeave does not need it.

If it disconnects:
1. Open **System Settings → Privacy & Security → Accessibility** and confirm your client is listed + toggled on.
2. Do the same under **Screen Recording**.
3. Restart your client.

AetherWeave's MCP server (`aetherweave-mcp` above) is independent — you don't need `computer-use` to play from Grok mobile or any other remote client. The whole game runs through tool calls, not pixel control.

---

Welcome to the Weave. What will you make of your one life?

### Hosted native playtest (ChatGPT Sites)

The [native Sites builder](integrations/sites/native/README.md) runs the original simulation directly in the hosted Worker with persistent per-player saves. It provides a simple browser game and Site-created MCP tools backed by the same save, without a separate game runner. Follow the pinned build, test and fresh Site deployment steps; no private world is included. Distribution of a single shared plugin to arbitrary ChatGPT accounts is not yet qualified.
