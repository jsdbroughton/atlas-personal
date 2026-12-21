---
name: done
description: >-
  Finish a worktree: stop it and remove it. Use when the user types /done,
  says they're done, finished, or ready to close this worktree out.
---

# done

Load the `worktree-named-host` skill and run its "Two ways to stop"
procedure in **close down and clean up** mode: stop this worktree's
processes, then `git worktree remove` and `devstack prune`, on the calling
agent's cheapest model tier — it's fixed shell work, not something that
needs this session's full model.

Always close down and clean up here, never close down alone: the work is
done and nobody is resuming this worktree. If the tree is dirty or the
branch has commits not on its upstream, `worktree-named-host` already says
to stop and show the status rather than force anything.
