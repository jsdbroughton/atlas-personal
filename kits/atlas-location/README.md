# Atlas location

All Speckle work sits inside the atlas folder: a repository at `<atlas>/<repo>`,
its worktrees at `<atlas>/<repo>/.worktrees/<name>`. Setup scripts, skills and
`ATLAS_ROOT` depend on it. This checks it at every session start, and by hand:

```
atlas-location --dry-run    # list what is misplaced, change nothing
atlas-location              # the same, and give Orca projects their location
```

It moves and deletes nothing. For each misplaced checkout it prints the steps
for a person. Exit 0: all is well. 1: something is misplaced. 2: nothing found,
but not everything could be checked.

The session check is off until you turn it on:

```
atlas-location enable /path/to/speckle-atlas
```

It adds a `SessionStart` hook to `~/.claude/settings.json`, backs that file up
first, and keeps the atlas path in `~/.config/atlas-location/atlas`. While that
file is there, each `install.sh` puts a lost hook back. `disable` removes both,
and install then leaves it off. Without the file, a run by hand uses `ATLAS_ROOT`.

## What a session hears

- **It started in a misplaced Speckle checkout**: where it is, where it
  belongs, and the command that makes a worktree there.
- **Its checkout has no `.claude/skills`**, in a repository that ignores that
  folder and so takes atlas config: the sync command. The check does not sync.
- **Something else is misplaced, was repaired or could not be checked**: a short
  line for each.
- **All is well**: nothing.

The agent and the person get the same text.

## What it looks at

- **The cause.** Orca puts new worktrees in `~/orca/workspaces` unless the
  project has a location. A Speckle project in the atlas without one gets
  `.worktrees`, after git ignores that folder; the line goes in the local
  `info/exclude` when needed. The setting is read back. One that somebody set to
  another folder is reported and kept.
- **The result, whatever made it.** The worktrees git lists for each repository
  in the atlas, Orca's projects, and clones in the places they land:
  `~/orca/workspaces` and `~/orca/projects` (Orca's own) and the folder the
  atlas is in (a clone made by hand).

A repository is Speckle when one of its remotes belongs to `specklesystems`.
That is the only rule for exceptions: this repository and folders without git
are not Speckle, so they are never a fault. Links count by where they lead.

The hook gives itself 3 seconds and took 0.3 to 0.4 with 36 repositories and
100 worktrees. When the time is up it says what it had not finished. It always
exits 0. A missing kit or Python is said too.

## Limits

- A clone in any other folder is not found until a session starts in it. The
  home folder is not searched.
- A clone whose only remote is a local path does not count as Speckle.
- Orca projects on another host are not checked.
- **Grok** reads the hooks in Claude's settings, but at session start it takes
  only the message for the person (its guide, `10-hooks.md`). Its agent is not
  told. Not tried in a live session.
- **Codex** is not covered. Its documentation describes a `SessionStart` hook
  that could carry this, but a person has to trust each new hook with `/hooks`,
  and it has not been tried here.
- Cursor is not covered.

`python3 tests/atlas_location_test.py` runs the checks.
