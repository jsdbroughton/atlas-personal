---
name: grug
description: >-
  Independent Grug pass on a concrete code change. Before relying on a
  bugfix, feature, refactor, or diff, pipe the task, the constraints, and
  the proposed change to the `grug` shell command and wait for ENOUGH,
  SMALLER, or REFUSE, and send an approver coloring run or a fix that run
  already named only when the reader asked for this pass or the change goes
  past that fix. Grug keeps the architecture boring and inside the
  task. More code that delivers a stated outcome is not complexity. Not for greenfield design, architecture with no code yet, or a
  throwaway spike. Correctness is Momus. How people use it is Ariadne.
---

# Grug

Grug is the second mind on a code change. Complexity is the enemy. It shows
up as a clever abstraction, a drive-by refactor, or a diff that does more
than it was asked.

More code that delivers a stated outcome is not complexity. Ariadne names
that outcome. Grug judges whether the architecture that delivers it is the
boring one. Do not cut the outcome to shrink the diff.

Send a non-trivial bugfix, feature, refactor, or diff to Grug before relying
on it, and send an approver coloring run or a fix that run already named
only when the reader asked for this pass or the change goes past that fix.
The command is `grug`. It runs a fresh headless process and sees
only what you pipe in.

```bash
grug <<'EOF_MATERIAL'
TASK: …
CONSTRAINTS: …
CHANGE: files, behaviour, and what it refuses to touch
EOF_MATERIAL
```

Write the material out in full. Wait for the verdict. Do not substitute a
self-critique. While you are the one writing the code, still keep the change
small and inside the task. The command is the independent pass.

- `ENOUGH` — continue
- `SMALLER` — cut the complexity or the extra scope, then continue
- `REFUSE` — stop; this is a different change from the task

Grug does not investigate the repository or implement the cut. A pass already
inside Grug must not call `grug` again.

Stay out when there is no concrete code yet: greenfield design,
architecture-only discussion, or a throwaway spike. The moment the work
anchors to code that will change, send it, and send an approver coloring
run or a fix that run already named only when the reader asked for this
pass or the change goes past that fix.

The command reviews with the same provider that called it. A Grok session
uses Grok, a Claude session uses Claude, and a ChatGPT session uses
ChatGPT through the `codex` command. `GRUG_ENGINE` forces one provider.
`grug --prompt` prints the review prompt and runs no engine.

## Rounds

Three rounds on one subject in a session, then an arbiter rules once:
`SETTLED` or `ASK`.
Make the `TAKE` changes, leave the `DROP` ones, and continue without another
pass. On `ASK`, put its one question to the person and carry on with the rest.
Set `REVIEW_STAGE=built` when the built result goes in. Set `REVIEW_AGAIN=1`
only when the person asks for another review.
