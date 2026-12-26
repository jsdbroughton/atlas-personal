---
name: semantic-diff
description: Group local Git changes by purpose. Use for a semantic diff, a commit plan, or a request to commit or split changes by intent.
---

# Semantic diff

“Semantic diff” alone is a read-only preview. An explicit commit request
or a requested workflow that calls for a commit authorises that step
within its scope. Ask only when the scope is unclear or a split needs a
decision. Follow the repository's commit and review rules.

## Find the reason for each change

Read `git status --short` and the last five subjects for local style.
Exclude suspect secret files before reading patches and report their paths
only. Inspect staged and unstaged diffs separately and check relevant
untracked files. If the requested scope is clean, say so and stop.

Match each hunk to a goal, problem or decision in the conversation. Check
that the patch delivers it. If the reason is unknown, describe the observed
change. Leave private conversation details out of the message.

Keep one purpose per commit, including its tests and docs. A fix for a
duplicate invoice and a change to the invoice heading can share a file
and still deserve separate commits. Keep dependent edits together when
splitting them would break an intermediate commit. Honour a requested
single commit or a repository rule that requires one.

## Show the plan

For a bare “commit”, use the work requested in this conversation. Check
any existing staging against that scope. A staged-only request takes
the index as it stands in one commit. Resolve any ambiguity before staging.

Give the commit count and list each proposed message with its files or
hunks, marking staged, unstaged and untracked changes. Identify anything
left out. Follow the repo's message rules. By default use a Conventional
Commits subject of at most 70 characters, then a blank line and the reason
when known. End a preview here.

## Commit

Preserve unrelated staged and unstaged work. Stage only the selected
paths. For mixed files, stage only the intended hunks. If the index
contains work outside the next commit or you can't separate edits safely,
pause before changing the index and explain the choice. Never reset or
stash someone else's work to make a split.

Before each commit, compare the entire staged patch with the plan. Stop
on unexpected changes. After each commit read back its message and diff,
check attribution rules and inspect the remaining status. Report each
short hash and subject, any work left over and any failed check. On a
failure, stop and say which commits succeeded and what is staged.

Source: [trapple/skills commit](https://github.com/trapple/skills/tree/f6162b3ac0ef06b7e9f667f17cbe833e4941f552/commit).
