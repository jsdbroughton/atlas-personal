## Budget watch

`budget-watch` (on `~/.local/bin`) watches the Claude, Codex and Grok quota pools. A prompt can arrive with a budget-watch notice, or be blocked by one before it starts; a Grok turn can also end on `402 ... usage balance exhausted`.

- A notice reaches you: say it in one line in your reply: the pool, its level, the handoff file path, and the next agent or the reset to wait for.
- You only report. Do not start, stop or switch any agent or worker because of it, and never move this session onto another agent.
- Asked how much is left: run `budget-watch` and report what it prints.
