---
name: done
description: >-
  Finish a worktree, or sweep dead branches and stale worktrees across a
  whole repo. Use when the user types /done, says they're done, finished, or
  ready to close this worktree out, or asks to clean up merged/dead branches
  or stale worktrees in a repo.
---

# done

Both modes are fixed shell work with no judgment in them. Run them on the
calling agent's cheapest model tier, not whatever model is carrying the
rest of the session — a subagent/task call set to its lowest tier (Claude
Code: a Task with `model: haiku`; Codex: minimal effort; Grok: its
fastest/smallest tier). Pick the mode from where the session is, not from
how it was asked.

## Worktree scope

The session is inside `<repo>/.worktrees/<name>`. Load the
`worktree-named-host` skill and run its "Two ways to stop" procedure in
**close down and clean up** mode: stop this worktree's processes,
follow "Before removing a worktree" below, then `git worktree remove` and
`devstack prune`.

Always close down and clean up here, never close down alone: the work is
done and nobody is resuming this worktree. If the tree is dirty or the
branch has commits not on its upstream, `worktree-named-host` already says
to stop and show the status rather than force anything.

## Repo scope

The session is at the repo root — the main checkout, not a path under
`.worktrees/`. Sweep local branches that are dead weight, repo-wide:

1. Check the main checkout's own tree before anything else. If it's dirty
   only inside AGENTS.md's `<!-- atlas:shared:begin -->` /
   `<!-- atlas:shared:end -->` block, that's the atlas sync script's own
   regenerated content, not work from this session — discard it
   (`git checkout -- AGENTS.md`) and continue. Any other uncommitted change
   anywhere in the checkout: stop and show the status, same as the worktree
   path does. Don't sweep on top of someone's in-progress edit.
2. `git fetch --prune` to drop remote-tracking refs for branches already
   deleted upstream.
3. Find the default branch (`origin/HEAD`, falling back to `main` or
   `master`). If the main checkout has it checked out, fast-forward it
   (`git pull --ff-only`) so "merged" is judged against what's actually on
   origin, not a stale local tip. If it won't fast-forward (diverged, or a
   different branch is checked out and dirty beyond step 1), stop and report
   rather than force or switch branches.
4. Sort every local branch except the default one into **landed** or not. A
   branch has landed when either holds:
   - Its tip is an ancestor of the default branch
     (`git branch --merged <default>`).
   - Its tip is exactly the head of a pull request merged into the default
     branch. This is how a squash merge shows, which Git alone cannot see:

     ```sh
     gh pr list -R <owner/repo of origin> --head <branch> --base <default> \
       --state merged --json number,headRefOid
     ```

     Always pass `-R`: with an `upstream` remote, `gh` can answer for that
     repo instead.

   Anything else has not landed, including a branch whose remote is gone or
   whose pull request was closed unmerged: the local copy may be the only one.
   If `gh` fails, only the ancestor test counts.
5. Only when the ask names worktrees (pass the ask on to the subagent),
   remove the stale ones under `.worktrees/`. A worktree is stale when all
   three hold:
   - Its branch tip matched a merged pull request. Look that up even for an
     ancestor tip, which is not enough alone: a worktree made a minute ago
     has one too.
   - `git status --porcelain` there is empty, or shows only the `AGENTS.md`
     block of step 1.
   - No process works in it. Run this from the main checkout, with the path
     as `git worktree list --porcelain` prints it:

     ```sh
     cwds=$(lsof -a -d cwd -Fn 2>/dev/null)
     if ! grep -qxF "n$(pwd -P)" <<<"$cwds"; then echo unknown
     elif grep -qF "n<absolute worktree path>" <<<"$cwds"; then echo busy
     else echo idle; fi
     ```

     Only `idle` passes. `unknown` means `lsof` did not even see this shell.

   Keep a worktree that fails any of these. For a stale one, discard the
   `AGENTS.md` block there (`git checkout -- AGENTS.md`), follow "Before
   removing a worktree", then `git worktree remove` it, never with `--force`.
   Run `devstack prune` once at the end.
6. Delete each landed branch that no remaining worktree has checked out:
   `git branch -d` for an ancestor, `git branch -D` for a tip that matched a
   merged pull request. Read the tip again just before a `-D` and skip the
   branch if it moved. `-D` is for that match only.
7. Report the worktrees removed, the branches deleted with each one's short
   hash so it can be restored, and what was kept and why: checked out in a
   worktree, not landed (with its count of commits not on the default
   branch), a worktree check that failed, or `gh` failed.

## Before removing a worktree

Both scopes. `git worktree remove` deletes git-ignored files without a
warning. If the worktree has a `.scratch/`, move it to
`.scratch/<worktree name>/` in the main checkout first, creating `.scratch/`
there if it is missing, and say so in the report. If that path exists already, or the main checkout does not ignore
`.scratch/`, keep that worktree and report it.
