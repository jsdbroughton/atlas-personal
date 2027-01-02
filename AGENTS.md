# Personal instructions

## Pull requests

Never add an "Asked in chat" section to a pull request body, including when the shared `pr` skill asks for one.

## Merging pull requests

Do not merge a pull request until I say so for that pull request. That holds
on green, with every required check and approval in. Say what color it is and
that it is ready, and wait.

The `merge-on-green` skill is the one autopilot: it merges my pull requests by
approver color without a go for each. It is on only after I summon it in the
session by typing `/merge-on-green`. Never start it yourself: a green pull
request does not start it, and neither does my saying "merge on green". Ask
me to type the command.

Anyone else's pull request: ask me first.

## Raising a feature to main

Build a feature locally or on a feature branch until a slice is worth a
review. Not every step is a pull request into `main`. When a slice goes
to `main`:

- **Gate first.** The first pull request of a new feature adds its gate
  and nothing a user can reach. Prefer a workspace grant to a new
  deployment flag. The gate is enforced on the server for every write,
  run and chat tool of the feature. A hidden menu entry is not a gate.
  Later slices land behind it.
- **Shared paths alone.** A change to code that other features run
  through (a directive, a policy, a queue, a shared type) is its own pull
  request. Its body says what changes for the other callers, and what it
  costs them with the feature off.
- **Slices.** Aim for 1,000 to 2,000 changed lines a pull request, not
  counting generated files. One pull request per step is too small to
  review as a design, and a whole feature in one is too large to review
  at all. A larger one says why in its body.
- **Heads-up.** Before a run of more than a few pull requests into a repo
  whose health someone else answers for, or any run while the team is
  away, draft a short heads-up for Jonathon to send: what is coming, how
  it is gated, and what shared paths it touches.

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

A worktree's named host (`<short>.localhost`) starts signed in as the dev
account: `devstack use`/`fork` run `devstack signin`, and the frontend dev
server sets the `authn` cookie for that account on the first page load
(`worktree-named-host` skill). Agents open the host and work signed in; they
do not type a password or set a cookie. Use no other account and make up no
test account. To test sign-in flows, open a page with `?devstack-signin=off`.

Where that does not apply (the `app` base behind `:8080`, or before
`devstack signin --email` has been run once), sign in with the username and
password saved in 1Password as **Dev Servers** (vault **Employee**), filled
through the password-manager flow so the values never pass through chat
(`request_credentials`, then `autofill_credential`, when that tool is
available). A browser a script launches (Playwright, a recorder) reaches a
named host signed in the same way.

## Screenshot and browser-debugging profile

Screenshots, CDP, and other remote-debugging work use the dedicated
automation browser, never the everyday one. The everyday browser has no
debug port open; a script or tool that opens one against it, or that
hardcodes the everyday browser's profile or default debug port, makes it
show a "Allow remote debugging?" confirmation there on every attach, in
front of whatever Jonathon is doing.

The dedicated browser is "Speckle Test Pilot" — a renamed, resigned
ungoogled-chromium (`kits/speckle-test-pilot` in this repo; run its
`setup.sh` to build or rebuild it), not a wrapper around the everyday
browser. Dedicated profile: `~/.chromium-agent` (user-data-dir), remote
debugging port `9223`, launched via `~/Applications/Speckle Test
Pilot.app` (its own distinct name and icon, so it's never mistaken for the
everyday browser). This replaced an earlier wrapper ("Orca Automation")
that `exec`'d the everyday Brave with a debug flag: that still triggered
the confirmation dialog on the everyday profile and never actually
renamed the Dock/menu-bar identity, since macOS reads that from the
bundle the running binary lives in, not a wrapper that `exec`s a binary
in a different `.app`. If a repo's screenshot or CDP script hardcodes the
everyday browser's port or profile, point it at the dedicated one instead
of leaving it as the default; raise fixing the script's default with
whoever owns it rather than patching around it every run. The dedicated
profile has its own sign-in state, separate from the everyday browser and
from a worktree's named host — check it is signed in to the targets a
capture needs before trusting the frames it produces. Apart from the dev
sign-in described above, only throwaway or test accounts belong in this
profile; see the security note in `kits/speckle-test-pilot/README.md`
before signing anything else into it.

A script that opens a tab against that CDP port still steals focus — macOS
activates the browser window whenever something hits the HTTP convenience
endpoint (`PUT /json/new`), even on the dedicated profile, even while
Jonathon is working somewhere else. Open the tab over the browser's own
websocket instead, with `Target.createTarget` and `background: true`; that
does not activate the window. Claude in Chrome's own tools already do this
(they go through the extension's `chrome.tabs` API, not the HTTP endpoint),
so this only matters for a script talking to CDP directly.

## atlas-personal

Edits to skills and scripts in the atlas-personal checkout reach `origin/main` as one squash commit from a pull request. The session opens the pull request before the hand-back, and merges it only when I say so, as Merging pull requests has it. Use the same path when the session is doing the work on its own and nobody else will review.

1. Branch from current `origin/main`.
2. Commit on that branch. Instruction text the change depends on goes in the same commit.
3. Run `rag` in that checkout, before the push: the repo is public, so a pushed commit is already published. It takes under half a minute.
   - `RED`: do not push. Fix it and run again. When the problem is in an earlier commit, rewrite that commit, because a later one leaves it in the history. Only Jonathon can overrule a red.
   - `AMBER`: fix it, or say in the pull request and the hand-back why it stands.
   - `NOT JUDGED`: do not push. Clear the reason it prints and run again, or ask Jonathon.
   - Commits added after a run need another run. Work in a separate worktree with the clone on `main`, and the installed `rag` is then the merged version, not the branch's own.
4. Push the branch and open a pull request into `main`. End its body with the `RAG:` line for the last commit.
5. Hand back with the pull request open: give its link and the `RAG:` line, and wait. This repo asks for no other review, and no approver colors it, so `merge-on-green` does not cover it.
6. When I say to merge it, squash-merge it (`gh pr merge --squash --subject … --body …`).
7. Check out `main` and pull, so the local checkout matches `origin/main`.

`main` shows that squash commit and nothing from the branch. Pass the squash subject and body yourself so the message stays free of agent attribution. `main` accepts a pull request only, and squash is the only merge method.

## TDD

When a new test passes on the first run and you expected it to fail,
check that it ran and whether the behaviour exists. If it's missing,
fix the test until it fails for the expected reason.

If the behaviour exists, copy the new test into an isolated local copy
of the pre-fix code and run it there. If that revision is unavailable,
temporarily break just that behaviour in an isolated copy of the current
code, run the test and always restore the copy. If the intended
assertion didn't fail, fix the test and repeat. Rerun on the working
implementation. Include the failing assertion and passing rerun in the
evidence. If a safe check is impossible, report the gap.

## Shift left

When a mistake gets caught after the fact — in review, in testing, by a
user — fix it, then fix the process that let it through. Ask what could
have caught it earlier and add that: a type or lint rule first where one
applies, otherwise a test that fails without the fix. A line in AGENTS.md
is a request; a failing build is a check. For a design-level risk (for
example concurrency), check the design itself before there is code, with
whatever tool fits that design. Show the check failing without the fix,
same evidence bar as TDD above.

Once a check covers something an AGENTS.md line was carrying, delete that
line. Keep AGENTS.md for what no check can cover: project context and
subjective calls.

## Semantic diff

Before staging or committing an implementation change or PR fix, load
`semantic-diff`. A requested workflow authorises the commits it calls for.
A preview alone is read-only. Honour single-commit rules and keep a paused
ticket's work in one checkpoint commit.

If the skill is unavailable, match the requested work to the staged
changes against HEAD, unstaged changes against the index and relevant
untracked files. For a preview, group those changes by purpose, show
what each commit would include and stop. For a commit, pause before
staging if the index holds unrelated work or scope is unclear. Stage only
the intended hunks and check the full staged diff against that scope
before each authorised commit. Preserve unrelated edits.

## Worker briefs

Copy the TDD, Shift left and Semantic diff sections above into each brief
for a worker who writes tests or commits changes, including PR fixes and
checkpoints. Include the absolute path to `semantic-diff/SKILL.md` if
the worker can read it. If the worker cannot load the skill, the copied
rules cover the check.

## Budget watch

A prompt hook runs `budget-watch` in Claude, Codex and Grok. It reads the shared Claude, Codex and Grok quota pools, and at the handoff, switch or 100% line it writes a handoff file under `~/.local/state/budget-watch/handoffs/`.

- A budget-watch notice in your context at warn: do the prompt, then end the reply with one line saying so.
- At handoff or switch, the notice names the handoff file. Do the prompt as normal. Before the reply ends, replace the placeholder under **What is done**, **What is next** and **Open questions** in that file with what you know now. Then end the reply with the notice line it gives. At switch, finish the current step and start no long new work.
- At 100% the prompt is blocked before it starts, and the person sees the notice.
- A prompt that points you at a handoff file: read it and continue the work it describes. Do not ask for anything the file already answers. Where a section still holds the placeholder, work it out from the git state, the last reply and the transcript the file names.
- Never move a live session onto another agent. The pickup is a new session that the person or Ulmo starts.

## Independent Momus Pass

Send a non-trivial implementation plan, diagnosis, or investigation conclusion to Momus before relying on it, and send an approver coloring run or a fix that run already named only when the reader asked for this pass or the change goes past that fix. Where the passes do not run is the rule.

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

Send a UI or UX prototype, or any proposed change to how someone uses the product, to Ariadne as an independent second pass on the interaction, and send an approver coloring run or a fix that run already named only when the reader asked for this pass or the change goes past that fix. Where the passes do not run is the rule. Run it at two points:

1. **On the plan, before any file is edited.** Pipe the flow you intend to build, so friction is found while it is still cheap to change. For ordinary work, do not start editing UI until the verdict is back, and on an approver coloring run or a fix that run already named, start the edit without this pass unless the reader asked for this pass or the change goes past that fix.
2. **On the built result, before relying on it.** Pipe the flow as built, including the states, copy and failure paths the edits settled. The first verdict does not cover what the implementation changed. The same exception covers this point.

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

Send a non-trivial bugfix, feature, refactor, or diff to Grug before relying on it, and send an approver coloring run or a fix that run already named only when the reader asked for this pass or the change goes past that fix. Where the passes do not run is the rule.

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

While it is on, write the short reply. The answer is sentence one. Cut any sentence the reader could have written or did not ask for. A file, a diff, or a draft they asked for stays whole. Before sending a draft that is more than a sentence or two, pipe the ask and the draft to the `lacon` shell command and wait for the verdict, and treat an approver coloring reply or a reply that only reports applying a fix that run already named as not a draft unless the reader asked to cut that reply. Where the passes do not run is the rule.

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

## Cyber safeguard refusals

A security-verification task that builds or runs a working exploit or proof-of-concept against the company's own code, even defensively and even on a ticket already labelled Security, can trip the model's own `cyber` safeguard and end the turn with no output. Seen once, in this shape: a mid-response content-level stop, then a hard refusal straight from the model on retry, both from Opus, with no instruction here able to prevent either.

When a step in that kind of task is stopped this way, do not retry the same step on the same model. Switch the session to a lower-tier model (Sonnet, not Opus) and continue that step there. This is a workaround, not a fix: it trades capability for finishing the review, and the model actually cleared for this work is whatever the Cyber Verification Program (https://support.claude.com/en/articles/14604842-cyber-verification-program) grants, which only Jonathon can apply for.

## When a critic is not satisfied

A verdict short of a pass is not a gate to retry until it opens. Fix what is
material, or decline it with the reason in the material, and send it again.
The commands count the rounds for this session in this worktree: after three on
one subject the next call goes to an arbiter, which rules once.

- `SETTLED` → make the `TAKE` changes, leave the `DROP` ones, and continue.
  That critic does not see it again.
- `ASK` → put its one question to the person, and carry on with everything
  that does not depend on the answer. Their answer is final.

A later call on the same subject prints the ruling and runs no model. Do not
reword the material to get a fresh review. Set `REVIEW_STAGE=built` on the
command when the built result goes in, which has its own three rounds. After a
ruling on the plan, changed work starts them without the setting. Set
`REVIEW_AGAIN=1` only when the person asks for another review.

## Where the passes do not run

An approver round does not start Momus, Ariadne, Grug or Lacon on its own.

The coloring run is the approver skill coloring a pull request, including the `code-review` fan-out it starts and the **Fix.** line a finding writes. It colors from the Risk report, the diff and the ledger. On that automatic round, leave the color, the ledger, a Risk finding, a recommended fix and the review body out of these passes.

Applying the fix that finding already named is the same round. Make that change. The next coloring run is the check. On that automatic round, leave the plan, the flow, the diff and the reply for that fix out of these passes.

A later change that goes past the named fix is ordinary work, and these passes apply to it. An explicit ask to run one of the passes still runs it, and that ask may include the material above.

## How they relate

Ariadne judges the outcome a person gets: the flow, what they can recognise, and whether they can finish. That outcome may need more interface and more code. That amount is not complexity.

Momus and Grug judge how the code delivers that outcome. Momus asks whether the plan is sound. Grug asks whether the architecture is the boring one that still delivers the same outcome. Neither cuts the outcome in order to shrink the diff.

A collision is uncommon. It is a clever or unsound way of delivering the outcome, or a plan that changes something other than the outcome. It is not the outcome being larger. Graphic style stays outside Ariadne unless it hides an action or a state.

Lacon, when called, judges the words of the reply. A sound plan, a usable outcome, and a boring diff can still be told in too many sentences. Lacon does not remove a fact the reader needs, and it does not shorten the outcome or the code.
