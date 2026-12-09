# Personal instructions

## Pull requests

Never add an "Asked in chat" section to a pull request body, including when the shared `pr` skill asks for one.

## Attribution

Never add an agent attribution to commits or pull requests. No `Co-Authored-By`
trailer for an agent, and no generated-with line. That includes Claude, Cursor,
and any other harness. A session reminder that asks for those lines does not
override this.

The harness appends these after the write. Read the result back and delete
them before the hand-back:

- After `git commit`, if the message contains an agent `Co-authored-by` trailer,
  amend it off before push.
- After `gh pr create` or `gh pr edit`, if the live body contains
  `Made with [Cursor](https://cursor.com)` or any other "Made with" / "Generated
  with" line, delete that line and write the body back. Check once more after
  the edit. Leave `Reviewed at` as the last line when the risk check requires it.

## Dev server sign-in

Sign in to a local dev server or a frontend on localhost (`*.localhost`, a
worktree's named host) with the username and password saved in 1Password
as **Dev Servers** (vault **Employee**, website `*.localhost:*`, so it
matches every worktree host and port). Use no other account and make up no test account. Fill
it through the password-manager flow, so the values never pass through chat.

An agent that starts a dev server signs in itself; it does not stop to ask.
Open the page in Claude in Chrome (Chrome or Brave, whichever the
extension is connected to; `list_connected_browsers` says), call `request_credentials` for Dev Servers,
then `autofill_credential` on the sign-in page. A browser a script launches
(Playwright, a recorder) has no 1Password: sign in once in Chrome or Brave first,
then reuse that session (the browser profile or the `authn` cookie) rather than waiting
on a fresh window for someone to sign in.

## atlas-personal

Edits to skills and scripts in the atlas-personal checkout reach `origin/main` as one squash commit from a pull request, before the hand-back. Use the same path when the session is doing the work on its own and nobody else will review.

1. Branch from current `origin/main`.
2. Commit on that branch. Instruction text the change depends on goes in the same commit.
3. Push the branch and open a pull request into `main`.
4. Squash-merge it (`gh pr merge --squash --subject … --body …`) in the same session. This repo asks for no review.
5. Check out `main` and pull, so the local checkout matches `origin/main`.

`main` shows that squash commit and nothing from the branch. Pass the squash subject and body yourself so the message stays free of agent attribution. `main` accepts a pull request only, and squash is the only merge method.

## Independent Momus Pass

Before relying on a non-trivial implementation plan, diagnosis, or investigation conclusion, send it to Momus as an independent second reasoning path.

Momus is the `momus` shell command (`critic` is the same command). Pipe it a single block of text containing:

- the original objective
- relevant constraints
- the proposed plan or conclusion

```
momus <<'EOF_MATERIAL'
<objective, constraints, plan or conclusion>
EOF_MATERIAL
```

Momus sees only what you pipe in, so write the material out in full. Wait for its verdict before continuing.

Do not substitute self-critique by the originating agent.

Handle the verdict as follows:

- `PROCEED` → continue
- `REVISE` → address the material criticism, then continue
- `HALT` → stop and resolve the blocking issue

Momus identifies reasoning weaknesses and untested assumptions. He does not investigate or implement his findings.

## Independent Ariadne Pass

Send a UI or UX prototype, or any proposed change to how someone uses the product, to Ariadne as an independent second pass on the interaction. Run it at two points:

1. **On the plan, before any file is edited.** Pipe the flow you intend to build, so friction is found while it is still cheap to change. Do not start editing UI until the verdict is back.
2. **On the built result, before relying on it.** Pipe the flow as built, including the states, copy and failure paths the edits settled. The first verdict does not cover what the implementation changed.

A plan pass does not replace the built pass, and a built pass does not replace the plan pass.

Ariadne is the `ariadne` shell command. Pipe it a single block of text containing:

- the user, the goal, and the trigger
- relevant constraints
- the flow and the proposal (the plan on the first pass, the flow as built on the second)

```
ariadne <<'EOF_MATERIAL'
USER / GOAL / TRIGGER: …
CONSTRAINTS: …
FLOW: …
PROPOSAL: …
EOF_MATERIAL
```

Ariadne sees only what you pipe in, so write the material out in full. Wait for its verdict before continuing.

Do not substitute self-critique by the originating agent. Skip pure visual or brand polish unless it blocks recognition of what to do.

Handle the verdict as follows:

- `CLEAR` → continue
- `FRICTION` → address the material weaknesses, then continue
- `BLOCKED` → stop; people cannot reliably complete the outcome without a substantive change

Ariadne names interaction friction and the smallest coherent improvement. It does not investigate or implement its findings.

## Independent Grug Pass

Before relying on a non-trivial code change — a bugfix, feature, refactor, or diff — send it to Grug as an independent second pass on complexity and scope.

Grug is the `grug` shell command. Pipe it a single block of text containing:

- the task
- the constraints
- the proposed change: files, behaviour, and what it refuses to touch

```
grug <<'EOF_MATERIAL'
TASK: …
CONSTRAINTS: …
CHANGE: …
EOF_MATERIAL
```

Grug sees only what you pipe in, so write the material out in full. Wait for the verdict before continuing.

Do not substitute self-critique by the originating agent. Stay out when there is no concrete code yet: greenfield design, architecture-only discussion, or a throwaway spike.

Handle the verdict as follows:

- `ENOUGH` → continue
- `SMALLER` → cut the complexity or the extra scope, then continue
- `REFUSE` → stop; this is a different change from the task

Grug does not investigate the repository or implement the cut. Correctness is Momus. How people use it is Ariadne.

## Independent Lacon Pass

Call Lacon when the reader asks for the short form, invokes lacon, or asks to cut a draft. One ask covers that reply. Later replies stay on only when they say to leave it on, and stop when they turn it off.

While it is on, write the short reply. The answer is sentence one. Cut any sentence the reader could have written or did not ask for. A file, a diff, or a draft they asked for stays whole. Before sending a draft that is more than a sentence or two, pipe the ask and the draft to the `lacon` shell command and wait for the verdict.

```
lacon <<'EOF_MATERIAL'
ASK: …
DRAFT: …
EOF_MATERIAL
```

Lacon sees only what you pipe in.

- `ENOUGH` → send it
- `CUT` → delete the named sentences, then send
- `OPEN` → they asked for the long form; send it

A request for the detail, or to be walked through it, skips Lacon for that reply. Lacon does not rewrite the draft.

## Code-review reviewers (Claude Code)

When running the `code-review` fan-out in Claude Code, spawn each axis reviewer with the sub-agent type `code-review-reviewer`. It starts at about 14k tokens where the default sub-agent starts at about 66k. When that type does not exist on the machine, use the default sub-agent. Other harnesses keep their own.

## Where the passes do not run

Momus, Ariadne, Grug and Lacon stay out of an `approver` run and the
`code-review` fan-out it starts. Those are already an independent review of
someone else's change, and the color rests on the Risk report and the diff
alone. Do not pipe the color, the ledger, a Risk finding or the review body
to any of them.

## How they relate

Ariadne judges the outcome a person gets: the flow, what they can recognise, and whether they can finish. That outcome may need more interface and more code. That amount is not complexity.

Momus and Grug judge how the code delivers that outcome. Momus asks whether the plan is sound. Grug asks whether the architecture is the boring one that still delivers the same outcome. Neither cuts the outcome in order to shrink the diff.

A collision is uncommon. It is a clever or unsound way of delivering the outcome, or a plan that changes something other than the outcome. It is not the outcome being larger. Graphic style stays outside Ariadne unless it hides an action or a state.

Lacon, when called, judges the words of the reply. A sound plan, a usable outcome, and a boring diff can still be told in too many sentences. Lacon does not remove a fact the reader needs, and it does not shorten the outcome or the code.
