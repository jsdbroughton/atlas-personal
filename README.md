# atlas-personal

Personal skills and standing instructions for a Speckle atlas checkout. Clone this repo, then run `./install.sh`.

Atlas loads skills from `<atlas-main>/personal/skills/` unless `ATLAS_PERSONAL_DIR` names another directory. An empty `ATLAS_PERSONAL_DIR` turns personal skills off. `install.sh` writes the variable into `~/.zshenv` and, given an atlas main checkout, points that checkout's `personal/` at this clone.

## Layout

- `skills/<name>/` — every repo (`momus`, `ariadne`, `grug`, `lacon`, `clone-project-files`, `worktree-named-host`)
- `skills/<repo>/<name>/` — that repo only (`speckle-server-internal/speckle-automate-api`)
- `skills/train-mode/` — a working mode for a poor connection. Say `train mode` before signal goes, `train-mode resume` after a drop, `train-mode send` to send what is queued, `train-mode off` to send it and finish. Trip notes live in `~/.local/state/train-mode/`
- `skills/merge-on-green/` — an autopilot mode for merging your own pull requests by approver color. Off by default: no pull request is merged without your say-so, green included. Type `/merge-on-green` to turn it on for the session and say `merge-on-green off` to end it. Only the typed command starts it: the skill is marked `disable-model-invocation`
- `skills/descope-connectors/` — switches off unused claude.ai connectors and plugins for the atlas checkout and its worktrees; `connectors-off.txt` and `plugins-off.txt` are the lists
- `skills/rhino/` — model in Rhino 9 or Grasshopper through the MCP server named `rhino`
- `skills/speckle-discourse-admin/` — read, reply, and administer speckle.community through the MCP server named `speckle-discourse`
- `skills/send-speckle-mesh/` — publish one triangle mesh to a Speckle project as a bundle version
- `skills/momus/scripts/review-engine.sh` — runner for `momus`, `ariadne`, `grug`, `lacon`, and `rag`
- `kits/<name>/` — a specialised kit: a skill that brings its own tooling, linked like a skill. `kits/product-vignettes/` makes short clips from real Speckle UI and places them in a deck, Figma Slides by preference. `kits/agent-config-sync/` brings a running Claude session's worktree up to date after a merge here, at its next wake, once you turn it on, and syncs every idle worktree when you run its `worktrees` command, or once an hour with `--hourly on`. `kits/atlas-location/` checks at session start that all Speckle work sits inside the atlas folder; also off until you turn it on
- `lib/hourly_job.py` — loads an hourly LaunchAgent, for `install.sh` and kits
- `agents/<name>.md` — Claude Code sub-agents, linked into `~/.claude/agents` (`code-review-reviewer`)
- `AGENTS.md` — standing instructions for every harness

## Harness wiring

`install.sh` points each harness at `AGENTS.md`. Those links stay on the machine.

- Claude reads `~/.claude/CLAUDE.md`, so that path is a symlink to `AGENTS.md`.
- Codex reads `~/.codex/AGENTS.md`, and Grok reads `~/.grok/AGENTS.md`. Both are symlinks to the same file.
- Cursor reads `~/.cursor/rules/*.mdc`. Install writes `atlas-personal.mdc`, which names `AGENTS.md` and tells the agent to read it.

Each directory that contains a `SKILL.md` directly under `skills/` or `kits/` is linked into `~/.agents/skills`, `~/.claude/skills`, `~/.grok/skills`, `~/.codex/skills`, and `~/.cursor/skills`. A `skills/<repo>/<name>/` skill stays in the tree for atlas sync and is not linked globally. Inside a Speckle repo, atlas sync still copies the `skills/` ones into `.agents/skills` and `.claude/skills`.

## Commands

`install.sh` puts `momus`, `critic` (same command as `momus`), `ariadne`, `grug`, `lacon`, `descope-connectors`, `devstack` (the `worktree-named-host` stack tool), `atlas-worktree-setup`, `atlas-location`, `rag`, and `budget-watch` on `~/.local/bin`. Those links stay on the machine.

`atlas-worktree-setup [task ...]` is the setup command for a new worktree of an atlas repo, such as an Orca project's setup script. It trusts the worktree's mise config, pulls this clone and re-runs `install.sh`, then runs `mise run agents-sync` and `mise install`. Last come the repo-specific mise tasks you name, in order (`post-checkout` for speckle-server-internal and speckle-next, `install` for speckle-docs-NEW).

`momus`, `ariadne` and `grug` stop arguing after three rounds on one subject in one session and worktree. The runner in `skills/momus/scripts` shows a critic its own earlier reviews from round two on, and sends the fourth call to an arbiter (`arbiter.md`). It rules `SETTLED`, or `ASK` with one question for the person. Later calls on that subject print the ruling and run no model, unless the work has changed since a ruling on the plan: the built result then gets three rounds of its own. A new session or worktree starts afresh. Rounds are kept under `~/.local/state/review-rounds/` and deleted after 14 days, when a later round is recorded. `python3 tests/review_rounds_test.py` checks the rounds and `python3 tests/critic_commands_test.py` checks the commands, both with a stand-in model.

`rag` is a quick red, amber or green on a branch of this repo before it is pushed. It is not the atlas `approver`: it looks only for what would hurt, such as a secret or private data going public, a delete with no guard, remote code run unpinned, or a rule that lets an agent skip an approval. `bin/rag-scan` first reads every commit locally for secrets, and what it finds red is never sent to a model. One pass of the calling provider's model, through the momus runner, then reads the rest. It exits 0 on green or amber, 1 on red, and 2 when it could not judge. Nothing on GitHub enforces it: `AGENTS.md` tells every agent to run it. `python3 tests/rag_test.py` runs its checks.

`budget-watch` reads the Claude, Codex and Grok quota pools, the same ones every session on the machine shares. Install adds a prompt hook to each harness: one entry in `~/.claude/settings.json` and `~/.codex/hooks.json`, and its own `~/.grok/hooks/budget-watch.json`. It backs each file up first, and the existing Orca, Herdr and Logi hooks stay. Codex runs the new hook only after you trust it once with `/hooks` in Codex. The hook warns at warn, writes a handoff file at handoff and switch, and blocks the prompt at 100%. A level needs two things: use past that window's line (weekly 75 / 88 / 95, 5-hour 75 / 85 / 92, each 5 lower per extra live session), and a burn rate that would run the pool dry before its reset. The rate is the average since the window began. The hours the pool would then sit empty before its reset cap the level: none means no notice, then warn, handoff and switch past 1 and 12 hours (weekly) or half an hour and 2 hours (5-hour). The last 5% always gets at least a warn. A reading with no reset time, or one already past, falls back to the lines alone. A session hears each level once per window and reset cycle; later prompts at that level only append to the handoff file. A blocked prompt in an Orca bot run that a Slack, GitHub or Linear thread woke also posts the notice in that thread with `orca bot reply`, so the person sees it and Orca does not re-nudge the turn with its empty-answer retry. Only the agent Orca runs in that session posts, not a nested run it started, and Orca's retry posts nothing more. A Home chat or scheduled run with no thread has nowhere to post; there Orca shows only its own hook status row. With a webhook URL in `~/.config/budget-watch/slack-webhook-url`, a pool that reaches switch or 100% is also posted there once per window and level, and `~/.local/state/budget-watch/dm-sent.json` keeps what was posted. Install loads a launchd job, `com.jonathonbroughton.budget-watch-recheck`, that runs `budget-watch recheck` every hour. Once a pool posted as blocked has passed its reset and is under switch again, it posts level `recovered` once. It reads no meter while nothing is blocked, and starts no agent itself. A Grok 402 or limit error counts as 100% until a later Grok turn succeeds or its weekly window ends. Handoff files land in `~/.local/state/budget-watch/handoffs/`. `budget-watch` alone prints the meters and the next agent by headroom. `budget-watch pick` gives a pool room for a pickup by the same burn rate: once a window is a day old (weekly) or an hour old (5-hour), it has room while the pool would sit empty before its reset for under 1 hour (weekly) or half an hour (5-hour), past its line or not. Earlier in a window, or with no reset time, room means use under the switch line. The last 5% is never room. Pools with room rank by points left under their line, so one that has room only by pace comes last. The reason line says which held: `line 80, past it, lasts to its reset at 0.5%/h, room` or `line 95, 55 left, runs out ~93h before its reset at 1.3%/h, no room`. When no pool has room, the wait is the reset of the window that has no room. A pool that sits idle can regain room by pace before that. `python3 tests/budget_watch_test.py` runs the fixture checks. Install also appends the report-only rule in `bots/budget-watch-rule.md` to the Poppins, Wassup and Replies you owe `SOUL.md`.

The runner lives inside the momus skill. Atlas sync copies one skill directory, so a script outside that directory would be missing from the synced tree. `ariadne` and `grug` load `../momus/scripts/review-engine.sh`. That path is the same in this repo and under a repo's `.agents/skills/`.

`ATLAS_PERSONAL_DIR` tells atlas where the skill tree is. Install records it in three places that see different processes:

- `<atlas>/personal` is a symlink to this clone. The session hook runs outside mise and reads that path when the variable is unset.
- `<atlas>/mise.local.toml` `[env]` is the personal mise file `mise run setup` creates. Install adds `ATLAS_PERSONAL_DIR` there and leaves every other key as it is. Mise then supplies the variable to tasks and to repos under the atlas checkout.
- `~/.zshenv` exports it for a shell that is not running under mise. Open a new shell after install. The same block sets `GROK_CLAUDE_SKILLS_ENABLED=false`, so Grok reads the skills from `~/.grok/skills` and does not import `~/.claude/skills` a second time. A skill that exists only in `~/.claude/skills` is then invisible to Grok.

A value that exists only in `mise.local.toml` does not reach the session hook. The `personal/` symlink covers that hook. An empty `ATLAS_PERSONAL_DIR` turns personal skills off; install will not replace a value you already set.

## Where install sits in atlas setup

Run it after `mise run setup`, which creates `mise.local.toml`, seeds `ATLAS_MCP_SERVERS`, caches credentials, and syncs agent config once. Install then adds this clone to that personal env. Setup's sync has already finished, so run `mise run agents-sync` afterwards.

```bash
git clone git@github.com:specklesystems/speckle-atlas.git
cd speckle-atlas
mise trust && mise install
mise run setup

git clone https://github.com/jsdbroughton/atlas-personal.git
cd atlas-personal
./install.sh /path/to/speckle-atlas

cd /path/to/speckle-atlas
mise run agents-sync
```

The argument is the directory that contains `atlas/scripts/sync-agents.py`. Omit it to skip the `personal/` link and the `mise.local.toml` edit. Re-run `./install.sh` after you change other keys in `mise.local.toml`; it rewrites only its own block.

The atlas checkout gitignores `personal/` (`/*` at the atlas root) and `mise.local.toml`. Both stay on the machine.

## Licence

All rights reserved. See `LICENSE`.
