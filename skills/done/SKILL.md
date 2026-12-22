---
name: done
description: >-
  Finish a worktree, or sweep dead branches across a whole repo. Use when
  the user types /done, says they're done, finished, or ready to close this
  worktree out, or asks to clean up merged/dead branches in a repo.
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
**close down and clean up** mode: stop this worktree's processes, then
`git worktree remove` and `devstack prune`.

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
4. List local branches merged into the default branch
   (`git branch --merged <default>`), dropping the default branch itself
   and the branch currently checked out in the main checkout.
5. Cross-check `git worktree list`: skip any branch checked out by another
   worktree, merged or not — that worktree owns it, and removing it is that
   worktree's own close-down, not this sweep.
6. Delete what's left with `git branch -d` (not `-D`): merged-only, so a
   branch Git won't fast-forward-confirm as merged is left alone rather than
   forced.
7. Report what was deleted, and what was skipped and why (still checked out
   elsewhere, not merged, or is the default branch).

This never touches worktrees, running processes, or `devstack` state — it's
a branch-list cleanup only.
