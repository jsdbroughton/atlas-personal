---
name: train-mode
description: >-
  Working mode for a high-latency or dropping connection. Use when the user
  says train mode, says they are on a train or a patchy connection, says
  "train-mode resume", "train-mode send" or "train-mode off", or asks to
  continue the train task. The user starts it; one failed network call does
  not.
---

# Train mode

The connection can drop between any two actions. The **trip note** holds the
work, the conversation is disposable, and writes to other machines wait their
turn. Every model turn still needs signal.

The mode lasts until the user says **train-mode off**.

## Trip note

One file per task: `.local/state/train-mode/<task-slug>.md` under the user's
home directory, outside every repo. Use and show the full path. It holds:

- goal, worktree path, branch, and when it was last updated
- done, and the **next step** written so a fresh session can act on it
- **outbox**: each write waiting to leave, with its state (`queued` or
  `uncertain`) and, when the user already asked for it, the exact scope they
  asked for (commit SHA, or the full text)
- **owed**: review passes, checks and ticket claims not yet confirmed
- **running**: each background command, its process or task ID and the shell
  that issued it, log path and start time

Update it after each step and before each network call.

## Start

1. List the trip note directory. Notes already there: show each by goal
   and last update. Continue the one that matches the task; if that is not
   certain, ask which. Otherwise create one.
2. In one message: say the mode is on, give the note path, say "after a drop,
   say `train-mode resume`", say queued writes stay unsent until
   `train-mode send` or `train-mode off`, and ask every open question the task
   already raises.
3. While signal lasts, fetch only what this task needs: `git fetch`, the
   ticket and its comments copied into the note, dependencies confirmed
   installed. Then claim the ticket, once the answers settle which one.

A ticket claim is confirmed or owed. While owed, implementation waits unless
the user says to go ahead without it; someone else's claim still means stop.
A claim that timed out is `uncertain`. Before every retry, read the ticket:
claimed by this account is confirmed, by another is someone else's, by nobody
is free to claim.
List whatever could not be fetched in one line, with any decision it forces.

## While on

- **Local first.** Order the work so steps that need only this machine come
  first.
- **Small steps.** Finish one, write the note, start the next.
- **Light traffic.** Answer first and briefly. Search and read line ranges,
  cap command output, work inline. Browsers, screenshots, subagents and
  workflows wait for the user to ask; required review passes and checks still
  run.
- **Bounded commands.** Give every network command a timeout through the
  shell tool's own timeout setting. Retry once, then queue it or mark it owed.
  Run long commands in the background, record them under running as they
  start, and have each write its output to the log and end it with
  `train-mode-exit: <code>`.
- **Outbox.** Queue pushes, pull requests, comments, messages and ticket
  updates unless the user asks to send one now. The ticket claim above is the
  exception.
- **Uncertain writes.** A write that timed out may have landed. Mark it
  `uncertain` and read the remote state before any resend.
- **Gates hold.** Review passes and checks apply as usual. Try once with a
  timeout; a pass that is unreachable or cut off is owed and has no verdict.
  Say it in this shape: "<pass> unreachable, so <step> waits; doing <other
  step> meanwhile." When anything owed blocks the next step, name the user's
  choices, such as "say *go ahead* to start without the claim, or I retry when
  signal returns". With no local step left, say that work is stopped until
  then.

End every reply with the status line:

`train-mode · outbox N (U uncertain) · owed: <names, or none>`

## Resume

Pick the note as in Start step 1. Check `git status`, and report each running
command as finished or failed (the `train-mode-exit` line), running (no such
line, its ID alive in the shell that issued it) or unknown (neither). Say so
before restarting a running or unknown one. A check without that line is owed
and has no verdict. Read remote state for each `uncertain` write, update the
note, and carry on from the next step. One line says where you are.

## Send and off

`train-mode send` runs steps 1 to 4, reports as in step 5, and leaves the mode
as it was, so after `train-mode off` it retries the leftovers with the mode
still off. `train-mode off` runs all five.

1. Check each running command as in Resume; once reported, only those still
   running stay listed, and an unknown check is owed. Retry an owed ticket
   claim, and re-read a ticket that was someone else's, in case it is free now.
   Then run owed passes and checks before the steps they gate.
2. Verify each `uncertain` write against the remote.
3. Show the outbox. An item is **held** while a pass or check that gates it is
   unreachable or failed (show its findings) or its ticket claim is
   unconfirmed. Of the rest, an item whose scope still matches what the user
   asked for is ready to send. Anything else, including an item whose commits
   or text have since changed (show the difference), needs a go. Ask once for
   all of them. Items that still cannot be verified are listed apart and not
   resent.

   If the ticket claim turns out to be someone else's, say so first, name them,
   and hold every item for that ticket, even after an earlier *go ahead*. Offer,
   with these consequences, and list any pass or check still holding an item:
   - *send anyway*: overrides their claim only; passes and checks still hold.
   - *keep them*: they stay in the outbox, held, and so does the note.
   - *drop them*: they leave the outbox unsent.

   No choice deletes commits or files. Save a dropped item's text to
   `<task-slug>.dropped.md` beside the note and give its full path.
4. Send in order, reading each result back.
5. Report sent, failed, held (with what each waits on), still owed and still
   running. While the mode is on, keep the note. Once it is off, delete the
   note when outbox, owed and running are all clear; otherwise keep it, give
   its path, and end with "say `train-mode send` to retry what is left". The
   restrictions of the mode end either way.
