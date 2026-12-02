---
name: descope-connectors
description: Switch off the claude.ai connectors that atlas sessions do not use, for the atlas checkout and its worktrees, so each model call starts lighter. Use when asked to descope, rescope or undo connectors, and after creating a git worktree of the atlas root. Claude Code only.
---

`descope-connectors <project-path>...` writes the connector names in
`connectors-off.txt` into `disabledMcpServers` for each path in `~/.claude.json`,
and sets each plugin id in `plugins-off.txt` to `false` under `enabledPlugins` in
`<path>/.claude/settings.local.json`, keeping the keys already there.
`descope-connectors --undo <project-path>...` removes those names and ids again.

The list switches off 12 connectors and the user-level `freckle` server, and
keeps Linear, Slack, Gmail, Intercom, PostHog, HubSpot, Google Drive and Notion. A
15-connector version of the list, measured in a headless run, cut the start of
a session from about 75.6k tokens to 54.4k. Edit `connectors-off.txt` to change
the set, then run the command again.

- Run it for the atlas checkout and each of its worktrees. `install.sh` does
  that when it is given the atlas checkout. A worktree made later needs the
  command once, with its path.
- It changes only the paths you give it. A running session keeps the tools it
  already loaded, so the change shows in the next session.
- Claude rewrites `~/.claude.json` as it runs. If the command reports that the
  change did not stick, run it again.
- `plugins-off.txt` is empty: the Discourse admin plugin (about 142 tools, 2.9k
  to 5.4k tokens) stays on in atlas sessions. Add a plugin id there to switch
  it off. Taking an id out of the file does not switch it back on in paths
  already written; delete its `false` entry from each `.claude/settings.local.json`.
