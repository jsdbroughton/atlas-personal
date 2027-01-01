---
name: worktree-named-host
description: >-
  Worktree + named *.localhost host + choose FE-only against prod/staging vs
  full local server stack. Use when starting ticket work, creating or entering
  a git worktree, implementing in any Speckle repo, spinning a dev server,
  running frontend-3 / mise run dev, sharing a dev server on the tailnet, or
  ending that session. Close down
  leaves the worktree to resume later. Close down and clean up removes it
  because the work is done. Do the setup before coding; do not wait to be
  asked.
---

# Worktree named host

Standing prelude for ticket work. Shared `implement` / `ways-of-working`
already require a worktree; this skill adds the named FE host so concurrent
worktrees do not share the `authn` cookie (host-scoped, not port-scoped), and
picks **FE-only → remote API** vs **full local stack**.

## Steps

1. **Worktree.** If the session is not already inside `<repo>/.worktrees/<name>`,
   create one per `atlas/ways-of-working.md` § Worktrees
   (`mkdir -p .worktrees`, self-ignore, `git worktree add --no-track -b <user>/<name>
   .worktrees/<name> origin/<base>`, `mise trust`, `mise run post-checkout` when
   the repo defines it). Done when cwd is that worktree on branch `<user>/<name>`
   and `git status -sb` does not show `...origin/<base>`.

2. **Named host (only when `packages/frontend-3` exists).** Default: `devstack
   host use` (run in the worktree) gives this worktree a numbered host from a
   fixed pool of `HOST_POOL_SIZE` (12 as shipped), printing
   `<N>.localhost#<label>` — e.g. `7.localhost#ENG-12550`. The host is the
   part before the `#`. Re-running it in the same worktree reuses the same
   number. This is deliberate: a small, stable set of hostnames means saved
   browser/password-manager logins stop piling up a new never-seen-before
   entry per ticket. `devstack use`/`fork` (step 4 below) call this
   automatically when no `--host` is given, so this step rarely needs its own
   command — it exists for FE-only mode, which doesn't call `devstack use`.

   `devstack` puts `#<label>` on every host it prints, so a person can tell
   the numbers apart: the ticket id from the worktree directory or branch
   name, else the directory name. It is a hint for the reader, not part of
   the address. Never put it in `HOST` or a `*_URL`. The one place it goes
   in config is `DEVSTACK_HOST_LABEL`, for the tab title and notch (step 4).

   A number recycles once its worktree is gone (`devstack prune`), unless
   pinned. Only user-initiated work gets a namespaced, ticket-slug host
   instead of a number: pass `devstack use --host <short>` / `devstack fork
   <name> --host <short>` (lowercase, no dots, e.g. `fea799`) when asked for
   one by name, or when something outside devstack's bookkeeping needs that
   exact label. Pin a number when a worktree must keep it across a gap in
   work — e.g. an OAuth app's registered callback URL depends on this exact
   host staying put: `devstack host pin <N> --reason '<why>'`, and
   `devstack host unpin <N>` once it no longer needs to. `devstack host ls`
   shows the pool: which numbers are live, pinned, or free. Write or merge
   `packages/frontend-3/mise.local.toml` (gitignored `*.local.toml`; seed may
   have copied secrets from the main checkout — keep those, only set the keys
   below).

3. **Choose backend mode (before ports).** Pick from the ticket scope; if
   unclear, ask once: “FE against staging/prod, or full local stack?”

   | Mode | When |
   | --- | --- |
   | **FE-only → remote** | Change is frontend-3 / viewer UI only; no server, GraphQL schema, migration, or worker work; need real projects/models/auth that local seed won't match cheaply. Prefer staging when prod risk or unreleased API; use prod (`https://app.speckle.systems`) when that is the house pattern for FE spikes. |
   | **FE-only → running local server** | Same scope, but local data or a local feature flag is needed, and a local server of the same era is already up. |
   | **Local server on the era base** | Server work with no new migration, and no other backend on that base. The default for backend work. |
   | **Local server on a fork** | The branch adds or edits migrations, rewrites data, or another backend already holds the base. |

   Never start a server for a frontend-only ticket.

   **Server era is the only thing that must match.** A frontend can share any
   server of its own era, never one of the other era:
   - **App era:** `speckle-server-internal`, app.speckle.systems and staging.
   - **Next era:** `speckle-next`, next.speckle.systems.

   To find a listener's era, `lsof -a -p <pid> -d cwd` shows which repo it
   runs from.

4. **Wire the mode.**

   **Local server (base or fork): use `devstack`, never hand-edit ports.**
   It writes this worktree's server, server-test and frontend-3 local mise
   files, keeping secrets, and backs up what it replaces
   (`~/.local/state/devstack/backups`).

   | Command (run in the worktree) | Does |
   | --- | --- |
   | `devstack ls` | stacks, ports, which backends are connected |
   | `devstack check` | which database this worktree points at, and whether it matches |
   | `devstack up app\|next` | start an era base |
   | `devstack use` | point this worktree at its era base |
   | `devstack fork <short>` | copy the base (database and bucket) into a new stack on its own ports and point this worktree at it |
   | `devstack stop <stack>` | stop containers, keep data |
   | `devstack drop <fork> --yes` | delete a fork and its data; ask the user first |
   | `devstack prune` | delete forks whose worktree is gone, revoke their sign-in tokens, free non-pinned host numbers |
   | `devstack signin [--email <dev account>]` | start this worktree's named host signed in (below) |
   | `devstack host use\|ls\|pin <N> --reason '…'\|unpin <N>` | the numbered host pool (step 2 above) |

   | Stack | Postgres | Valkey | Garage | API | FE | Browse |
   | --- | --- | --- | --- | --- | --- | --- |
   | `app` | 5432 | 6379 | 9000 | 3000 | 8081 | `<host>.localhost:8080` (ingress) |
   | `next` | 5433 | 6380 | 9001 | 3010 | 8091 | `<host>.localhost:8091` |
   | forks, slot N | 5500+N | 6500+N | 9100+N | 3100+N | 8200+N | `<host>.localhost:8200+N` |

   `<host>` is the number from step 2 unless `--host <short>` asked for a
   namespaced one; either way it's independent of the fork's own port slot N.

   `use` refuses a database holding migrations the checkout lacks, a base for
   a branch that adds migrations, and a stack another backend is connected
   to. Treat a refusal as the answer (usually: fork); `--force` needs the
   user's go-ahead.

   Secrets and tokens are shared by copying: the worktree keeps its seeded
   `mise.local.toml` keys, and a fork's database carries the base's users and
   access tokens.

   A fork copies the whole bucket. Check Docker disk space first, or pass
   `--no-blobs` when the work needs no existing files. Fill an empty base
   from another stack with `devstack seed <stack> --from <stack>`.

   Not isolated: maildev, telemetry, Authentik, the job cluster, the
   workflow-runner port, and server tests (the tracked test multi-region
   config names `speckle2_test` on `5432` for both eras).

   A new fork starts with the chat sandbox off (`WORKFLOWS_HARNESS_ENABLED`):
   its database copies the source's chats, and its server would delete their
   sandboxes from the shared cluster. To use the sandbox on a fork, turn it on
   and add a `JOB_SYSTEM_NAMESPACE` of its own, both inside the devstack block of
   `packages/server/mise.local.toml`. Using another stack turns it off again.

   Then `mise run dev:server` and `mise run dev:frontend-3`.

   **Signed in from the start.** `devstack use` and `fork` also run
   `devstack signin` once a dev account is set (`devstack signin --email
   <address>` the first time; it is remembered in
   `~/.local/state/devstack/config.json`). It mints a 30-day web-app token for
   that account through the worktree's own server code, in the worktree's
   stack database, stores it at `~/.local/state/devstack/tokens/<host>.json`
   (0600), and revokes the token it replaces. The frontend's `mise.local.toml`
   gets `NODE_OPTIONS=--import=…/devstack-authn.mjs`,
   `DEVSTACK_AUTHN_FILE` and `DEVSTACK_HOST_LABEL`. That preload gives a page load on the named host
   the token as `authn` whenever it has no `authn` cookie, or one the API no
   longer accepts — including a previous owner's cookie on a recycled
   numbered host — after checking with the API that this worktree's own
   token still works. Loopback requests only. No password is typed and no
   agent sets a cookie: an agent just opens the host. A re-mint needs no
   restart; adding the preload needs one restart of `dev:frontend-3`.

   - To test sign-in, sign-out or another user, open any page with
     `?devstack-signin=off` (it stays off on that host) and `?devstack-signin=on`
     to resume.
   - Not covered: the `app` base behind the `:8080` ingress (requests arrive
     from nginx, not loopback). Sign in there with 1Password.
   - A worktree branch whose server lacks `esmLoader.js` or
     `modules/auth/tests/helpers/tokens.ts` prints a warning and stays signed out.

   **Label in the page.** The same preload puts the label in front of the tab
   title, `ENG-12550 · Projects | Speckle`, and in a small notch on the
   window's bottom edge, right of the Nuxt devtools pill. Both stay through
   redirects and in-app navigation. These are the only exceptions to keeping
   the label out of the app; add no others.

   - No label, or the previous ticket's after a branch change: run `devstack
     signin` in that worktree, then restart its `dev:frontend-3`. Hosts the sign-in
     does not cover, and FE-only mode, have no label in the page; `devstack
     host ls` maps their numbers to tickets.
   - Leave the notch in review screenshots. For documentation or customer
     captures run `document.getElementById('devstack-notch')?.remove()` after
     each page load, before the capture. A browser launched from a Playwright
     script never shows it; `playwright-cli` and Speckle Test Pilot do.

   **FE-only:** get the host from `devstack host use` (step 2), then set
   `HOST = "<host>.localhost"` and a free `PORT` (`8300+`) in
   `packages/frontend-3/mise.local.toml`, `NUXT_PUBLIC_BASE_URL =
   "http://<host>.localhost:<PORT>"`, and `NUXT_PUBLIC_API_ORIGIN` to the
   remote of this era or the running local server. Don't restart or
   reconfigure a server another worktree owns. Its post-login redirect goes
   to its own `FRONTEND_ORIGIN`; sign in there once or use a token.

   Done when no other listener owns the FE port. Hand-back URL uses
   `<host>.localhost`, never bare `127.0.0.1`, and ends in the `#<label>`
   (step 6).

5. **Vite `allowedHosts`.** In `packages/frontend-3/nuxt.config.ts`, ensure
   the `NUXT_PUBLIC_BASE_URL` hostname is allowed. Prefer the `baseUrlHost`
   helper that appends `new URL(process.env.NUXT_PUBLIC_BASE_URL).hostname` to
   `vite.server.allowedHosts` alongside `zog.local` / `zog.localhost`. If that
   pattern is missing, add it (do not hardcode one ticket's host). Done when
   a `mise run` / Nuxt boot with the new `BASE_URL` does not reject the Host.
   Vite accepts `localhost` and every `*.localhost` subdomain by default, so a
   `<host>.localhost` host needs no change, numbered or namespaced. Boot
   first, and edit `nuxt.config.ts` only for a host outside `.localhost` or
   when the boot reports a blocked host.

6. **Hand-back.** Tell the human the browse URL, the API target (remote host
   or local stack), and for a local server the stack name and its ports.

   Keep the label `devstack` printed on the URL. frontend-3 drops it from the
   URL when `/` redirects and when the person navigates; the tab title keeps
   it. Where the work is on one page, link that page: `http://7.localhost:8207/projects/<id>#ENG-12550`. Leave
   it off a URL that already has a `#`, such as a viewer link: that one holds
   app state.

   The URL opens signed in (`devstack signin`); without a dev account set,
   sign in once on that host.

7. **Share on the tailnet (only when asked).** Do this only when the user
   asks for a tailnet, shareable or phone URL. Never by default: the URL
   opens for everyone on the tailnet while it is up. Never use `funnel`,
   which is public, unless the user asks for it by name.

   - CLI: `tailscale` when it is on `PATH`, else
     `/Applications/Tailscale.app/Contents/MacOS/Tailscale`.
   - `tailscale serve status` first. Another worktree may hold `:443`. Then
     take `8443` or `10000`, the other HTTPS ports Serve accepts. Never
     replace another worktree's mapping.
   - `tailscale serve --bg --https=<port> http://localhost:<FE port>`.
     The URL is `https://<machine>.<tailnet>.ts.net[:<port>]/`. Read it from
     `serve status`.
   - Vite answers a Host it does not allow with "Blocked request". Set
     `__VITE_ADDITIONAL_SERVER_ALLOWED_HOSTS = "<machine>.<tailnet>.ts.net"`
     in the package's gitignored `mise.local.toml` and restart the dev
     server. Do not add the host to a tracked config.
   - frontend-3 sign-in sends the browser back to `NUXT_PUBLIC_BASE_URL`,
     which is the `<host>.localhost` host, so a tailnet visitor cannot sign
     in through it. Say so when the shared page needs an account. Sandboxes
     and pages that need no sign-in work as they are.

   Done when `curl -sI <url>` returns 200. Hand back the URL, that it is
   tailnet only, and the off command:
   `tailscale serve --https=<port> off`.

## Two ways to stop

Both modes stop this worktree’s processes and leave every other worktree
alone, including every stack's containers and the `:8080`
ingress. They differ in what remains on disk.

Stopping processes and cleaning up are fixed shell steps with no judgment
in them: find pids, kill them, `git worktree remove`, `devstack prune`. Run
them on the cheapest model the calling agent has, not whatever model is
carrying the rest of the session — a subagent/task call set to its lowest
tier (Claude Code: a Task with `model: haiku`; Codex: minimal effort; Grok:
its fastest/smallest tier). Hand back the same report either way.

**Close down** — another session will pick this up. Stop processes only.
Keep the worktree, the branch, uncommitted work, and `mise.local.toml`. The
short host stays reserved for this worktree.

**Close down and clean up** — the work is done. Stop processes, then remove
the worktree. Do not do this when the user only asked to close down.

### Stop processes

1. Stop the background `mise run` and any monitor or loop attached to this
   worktree. A stopped wrapper is not a stopped server.
2. Find processes whose cwd is inside this worktree, including `ppid` 1:
   `nuxt dev`, `nodemon` / `run.ts`, and `graphql-codegen --watch`. Match the
   FE by the `PORT` in this worktree’s `packages/frontend-3/mise.local.toml`,
   and the API by the server port that `mise run dev:server` bound. Stop
   those pids. Do not kill a listener whose cwd is a different worktree.
3. If step 7 shared this worktree, run `tailscale serve --https=<port> off`
   for its mapping only, and confirm it is gone from `serve status`.
4. Confirm the FE port and the API port for this worktree are free. The
   `:8080` ingress and stack containers keep running.

For **close down**, hand back the worktree path, branch, named host, and
whether the tree is dirty. Do not remove anything else.

### Clean up

After the stop, and only in **close down and clean up**:

1. From the main checkout, `git worktree remove` that path. If it refuses
   because of uncommitted work, check the diff first: if the only change is
   inside AGENTS.md's `<!-- atlas:shared:begin -->` / `<!-- atlas:shared:end -->`
   block, that is the atlas sync script's own regenerated content, not work
   from this session — discard it (`git checkout -- AGENTS.md` in the
   worktree) and retry the remove. For any other uncommitted work, stop and
   show the status. Do not force it.
   Then, still in the main checkout, run `devstack prune`. It deletes the
   containers and volumes of forks whose worktree is gone, which is part of
   clean up and needs no further question. Base stacks, docker images, and
   forks another worktree points at stay. Report what it removed or kept.
2. Do not delete the branch if it has commits that are not on its upstream.
   Say that and leave the branch. The short host is free for another
   worktree once this one is gone.
3. Do not remove any other worktree. `mise.local.toml` goes away with the
   worktree directory.

## Notes

- frontend-3 is SPA (`ssr: false`); browser resolves `*.localhost` to loopback.
- Package-level `mise.local.toml` is per-worktree (not inherited from the parent
  path for package dirs); `post-checkout` seeds missing files only.
- Hoisted pnpm bins: `packages/frontend-3/mise.toml` `_.path` must include
  `../../node_modules/.bin` or `mise run dev` cannot find `nuxt`. If the
  committed file lacks it (the error is `nuxt: command not found`), add
  `_.path = ["../../node_modules/.bin"]` under `[env]` in that package's
  gitignored `mise.local.toml` instead of editing the tracked file.
- `post-checkout` can stop at its seed step. When the main checkout has no
  `packages/server/multiregion.json`, the repo's seed script still runs `cp` on
  that path, because `nullglob` drops only globs that match nothing, not literal
  paths. The task then fails before `mise install` and `pnpm install`. The
  upstream fix (PR #3837) was closed unmerged. Check whether the repo script has
  changed before working around it. If it still fails, do the seed step by hand:
  copy `packages/*/mise.local.toml` and `packages/*/mise.test.local.toml` from
  the main worktree to the same paths in the new worktree, only where the new
  worktree lacks the file, and copy `packages/server/multiregion.json` only when
  the main checkout has it. Then run the rest of `post-checkout` by hand:
  `mise install && pnpm install && pnpm build:public:libs && pnpm --filter @speckle/graphql-explorer build`.
  Running `mise run post-checkout` first is fine. When it stops at the seed
  step, the files it copied before failing stay in place. A fresh worktree also
  has no husky hooks until `pnpm install` has run.
- `graphql-codegen --watch` rewrites `packages/frontend-3/lib/common/generated/gql/*`
  from the local schema on boot. That diff is not part of the ticket. Leave
  it out of commits unless the ticket changed the schema.
- A worktree of the atlas root needs `descope-connectors <worktree path>` once, so its sessions start without the unused claude.ai connectors.
- A live worktree's numbered host is never handed to another worktree —
  `devstack host use` enforces that; a namespaced (`--host <short>`) one is on
  the honour system, same as before.
