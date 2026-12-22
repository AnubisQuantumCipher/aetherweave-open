# Private local MCP playtest

This stdio MCP server uses the same Python rules engine. It maintains a separate
single-player SQLite save rather than regular TUI saves. Start the server only
with a new player-owned database, such as:

```sh
python3 -m pip install -e '.[mcp]'
AETHERWEAVE_ALPHA_DB="$HOME/.local/share/aetherweave-playtest/player.sqlite" \
  python3 integrations/chatgpt/server.py
```

Create the containing directory first with private permissions. The stdio
server provides a turn card, explicit start, year decisions, pause/resume,
heir continuation, inheritance and family-offer choices, recap and bounded
event history. v0.6.2 adds relationship contacts and evidence-grounded scenes,
explicit relationship decisions, a recorded family tree and a read-only recap feed. Read-only operations never advance time, and a stale revision
cannot advance it twice. To connect the endpoint remotely you must provide an
independently available, properly authenticated server or OpenAI Secure MCP
Tunnel; this source release includes no personal tunnel or credentials.
For the recommended immediate hosted experience, see [Native Sites](../sites/native/README.md). The older [signed runner bridge](../sites/README.md) is optional.

## Conversational play

Call `relationship_contacts` to choose a known character, then `relationship_scene` with the contact ID and optional memory topic. Only after the player explicitly selects an offered action, use `relationship_interact` with the current revision and exact evidence ID (or null when none applies). The decision commits once without advancing a year. The `family_tree` and `world_updates` tools are read-only; the latter returns a cursor for optional recaps. The dashboard renders actual tool results, including visible provenance, without inventing facts.

## Plan the year

`year_plan` reads grounded context and offered plans without advancing time. `play_planned_year` accepts only the current revision and an exact offered plan ID, and advances one year after explicit player authorization. Age and life-context restrictions apply; the yearly outcome is not guaranteed. Save import/export is browser-specific in the native shared runtime.

The guided view recommends up to three eligible plans and exposes the complete offer list. Its recent outcome and memory lead come only from committed world records. Ask for a guide or a relationship memory without advancing time; explicitly select a specific offered plan to commit a year. An uncertain dashboard action requires refreshing the saved world before offering another decision.
