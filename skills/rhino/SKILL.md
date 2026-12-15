---
name: rhino
description: >-
  Model in Rhino 9 or Grasshopper through the MCP server named rhino.
  Use when the user asks to model, draw, or change something in Rhino,
  or to build a Grasshopper definition.
---

# Rhino

Model through the MCP server named `rhino`. One router. If the catalog
lists two entries that start the same router, call one and leave the
other idle. Do not start the binary yourself while a catalog entry is
already there.

The router is `~/Library/Application Support/McNeel/Rhinoceros/ai/bin/rhino-mcp-router`
with `--default-version 9`. Orca offers that command to the agents it
launches, as the host server `rhino` (every workspace, no agent
excluded). Grok's user config has a server of the same name and command.
A bot with `hostMcpServers` off does not receive the host list. It uses
`rhino` only when its own harness already has that server. It does not
turn the host flag on, and it does not register a second server.

The router launches Rhino 9 when none is running. Leave the router
process that spawned the window running; the window closes when that
process exits.

Tools include `run_command`, `run_python`, `run_csharp`, the `g1_*` and
`g2_*` Grasshopper tools, and document and viewport tools such as
`get_context`, `spawn_slot`, `list_objects`, and `get_viewport_image`.
Pass a slot id from `spawn_slot` or `get_context` when more than one
Rhino is open.
