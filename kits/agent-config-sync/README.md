# Agent config sync

After a pull request merges here, a Claude session that is already running
gets the new config in its worktree at its next wake, and never in the middle
of a turn. New sessions already sync when they start.

Off until you turn it on:

```
kits/agent-config-sync/agent-config-sync enable /path/to/speckle-atlas
```

Run it in the clone, on `main`. The argument is the atlas main checkout, as for
`install.sh`: only that checkout's `sync-agents.py` ever runs, and only for the
atlas root, the repos in it and their worktrees. It adds a `UserPromptSubmit` and a `Stop` hook
to `~/.claude/settings.json` and backs that file up first. This is every Claude
session on the machine; Claude Code reloads settings, so running ones pick the
hooks up too. `disable` takes the two hooks out again. `install.sh` does not
turn it on.

Codex, Grok and Cursor sessions are not covered by the hooks. The command below
reaches their worktrees too.

## Every idle worktree, by hand

```
kits/agent-config-sync/agent-config-sync worktrees /path/to/speckle-atlas --dry-run
kits/agent-config-sync/agent-config-sync worktrees /path/to/speckle-atlas
```

This syncs the worktrees of the repos in the atlas, with or without a session,
hooks on or off. It prints a line for each one it changed, skipped or failed,
then totals, and exits 1 when one failed. The dry run writes nothing. It lists
what it would sync, not whether files would change: `sync-agents.py` cannot
tell without writing.

It leaves these alone:

- **In use**: a process of yours has its working folder in the worktree. That
  can be an agent, a shell or a dev server. It asks right before each sync, and
  when the answer does not hold its own process it syncs nothing.
- **Worked on in the last 30 minutes**: a file that git does not ignore was
  written, or `HEAD` moved. What a sync writes in `AGENTS.md` does not count.
  When this cannot be read, the worktree counts as in use.
- **Would lose an MCP server**: the worktree has one that the main checkout of
  its repo has not opted in to.
- **A worktree of the atlas itself**: the main checkout's script would give it
  the skills of a repo. It syncs when a session starts in it.

A worktree may hold a branch nobody has read, so nothing in it runs. The sync is
the main checkout's script, started outside the worktree with only the variables
it needs. `ATLAS_MCP_SERVERS` comes from the main checkout of the repo, and git
runs without its hooks and file monitor.

It needs `lsof`, and Python 3.11 or newer as `python3`.

### Once an hour, by itself

```
kits/agent-config-sync/agent-config-sync worktrees /path/to/speckle-atlas --hourly on
kits/agent-config-sync/agent-config-sync worktrees /path/to/speckle-atlas --hourly off
```

`on` loads a LaunchAgent that does the same with low priority, now and then every
hour. `off` unloads it and removes its file. `install.sh` does neither. Run `on`
again after a move of the clone or the atlas, or a change of `ATLAS_PERSONAL_DIR`:
the job keeps the values of the shell that switched it on.

- **Log**: `~/Library/Logs/agent-config-sync-worktrees.log`, one line per run and
  one for each worktree that changed or failed. A failure has no reason there,
  as that can be another tool's words. Run the command by hand to see it. The
  log is cut to its last 50 KB when it is over 100 KB.
- **When it fails**: with the hooks on, a new session says so when no run has
  succeeded for a day, then once a day. A single failed run is only in the log.
  A run succeeds when no worktree failed.
- A run ends itself after 10 minutes. Two at once, or one beside a session
  start, are safe: `sync-agents.py` locks each worktree.
- It syncs nothing while the clone is not on `main`, as the hooks do.

## What happens

1. The merge reaches the machine when the clone is pulled. The commit `main`
   is on in the clone is the marker.
2. `Stop` notes that the session is idle.
3. The next prompt after that is the wake. If `AGENTS.md` or `skills/` changed
   since this session was last synced, the hook runs atlas's `sync-agents.py`
   for this worktree before the agent starts.
4. The agent is told which skills changed. If `AGENTS.md` changed it gets the
   `git diff` command to read, because the session still holds the old text.

A failed sync is reported to the agent and tried again at the next wake.

## Why there is no post-merge hook

A git hook would fire on the same pull, and would have to be installed in the
clone. A marker it failed to write would be a merge nobody hears about. The
commit cannot be missed, and `git diff` from the last one says what changed. A
GitHub Action cannot reach the machine.

## What counts as a checkpoint

A prompt alone does not. Claude Code also runs the prompt hook for a message
queued into a turn that is still going (all 9 of 9 checked on 2.1.358). So a
wake is the first prompt after a `Stop`, and these are not wakes:

- a prompt after a `Stop` with a subagent, workflow or teammate still running
- a prompt that is the session's own background task reporting back
- a prompt after an interrupted turn, which fires no `Stop`; the wake after the
  next full turn does it
- any prompt while another agent works in the same worktree, as Orca reports it

A background shell or monitor does not hold it, or a dev server would hold it
for days. A worker woken by the answer to its own question does count: it had
stopped.

## Limits

- **The global links do not wait.** `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`,
  `~/.grok/AGENTS.md` and the global skill links point into the clone, so they
  change for every session at the pull, also mid-turn. This kit times only the
  copies in a worktree and the notice.
- A merge nobody pulls stays on GitHub. The pull request steps in `AGENTS.md`
  end with a pull, and `atlas-worktree-setup` pulls too.
- Hooks are for Claude only. Its `Stop` hook lists the background work still
  running. That is not established for Codex or Grok, so they could not tell
  finished from waiting.
- A worktree whose agents always overlap is held until one wakes alone, and
  nobody is told.
- A worktree of the atlas repo itself gets the notice but no sync.
- `worktrees` cannot see an agent that was started elsewhere and works in a
  worktree only by path, except while one of its commands runs there. The 30
  minutes narrow this and do not remove it: an agent that has only read, only
  deleted files, or paused for longer is missed.
- Outside Orca it cannot see other agents in the worktree.
- If another `Stop` hook sends the agent back to work, a message queued right
  then counts as a wake.
- What a session already missed is not announced: `AGENTS.md` changes pulled
  before its first prompt with the hooks on. Its files are still synced, at its
  first wake.
- Commits made straight on the clone's `main` count as merged.
- `sync-agents.py` also brings the shared atlas config up to date, as it does
  at session start. In a repo with the `atlas:shared` markers that can edit the
  tracked `AGENTS.md`.

State is one small file per session in `~/.local/state/agent-config-sync/`,
deleted after 30 days without use.

`python3 tests/agent_config_sync_test.py` runs the checks.
