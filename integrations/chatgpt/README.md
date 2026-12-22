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
event history. Read-only operations never advance time, and a stale revision
cannot advance it twice. To connect the endpoint remotely you must provide an
independently available, properly authenticated server or OpenAI Secure MCP
Tunnel; this source release includes no personal tunnel or credentials.
For a ChatGPT-hosted durable transport, see [Sites setup](../sites/README.md).
