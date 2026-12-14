---
name: devstack-signin
description: >-
  Sign a local dev frontend in as the dev account without a password. Use
  when a page on a worktree's named host (<short>.localhost) shows the
  sign-in page, before browsing one unattended, or after setting up a
  worktree whose host was never signed in.
---

# devstack sign-in

A worktree's named host opens signed in when `devstack signin` has run for
it and its frontend started after that. The mechanism, its opt-out and its
limits live in the `worktree-named-host` skill (section "Signed in from the
start"); this skill is the fix-up path.

1. **Check the wiring.** In the worktree, read the managed block of
   `packages/frontend-3/mise.local.toml`. Done when you know whether it has
   `DEVSTACK_AUTHN_FILE` and a `NODE_OPTIONS` that imports
   `devstack-authn.mjs`.
2. **Sign in.** When either is missing, or the page still lands on
   `/authn/login`, run `devstack signin` in the worktree. It needs the stack
   running (`devstack ls`) and the worktree's dependencies installed. Done
   when it prints `<host>: signed in as <email>`. A first run on a machine
   prints `no dev account yet`: the dev account is `jonathon@speckle.systems`,
   so run `devstack signin --email jonathon@speckle.systems`.
3. **Restart the frontend** when step 2 added the wiring: stop this
   worktree's `dev:frontend-3` (only its own pids) and start it again. A
   re-mint alone needs no restart.
4. **Reload the page.** Done when it lands past `/authn/login` on a
   signed-in page. If a `devstack_signin=off` cookie is set, open the page
   with `?devstack-signin=on`.

The `app` base behind `:8080` is the one host this cannot sign in: use the
1Password **Dev Servers** flow from the personal instructions there, and
report it when no password-manager tool is available.
