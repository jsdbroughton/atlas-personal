---
name: speckle-discourse-admin
description: >-
  Read, reply, and administer speckle.community through the MCP server
  named speckle-discourse. Use when asked about a forum thread, a forum
  user, the moderation queue, a category or group, or suspending a user.
---

# Speckle Community forum

Use the MCP server named `speckle-discourse` when that name is already
in the catalog. Claude atlas sessions load it from the
`speckle-discourse-admin` plugin. Grok loads it from
`~/.grok/config.toml`. Any other harness uses it only when the catalog
already has that name. Do not register a second server, and do not turn
a host MCP flag on to get one.

The process is `npx -y @discourse/mcp@latest`, site
`https://speckle.community`, with `--toolsets all`, `--allow_writes`,
and `--tools_mode discourse_api_only`. It posts as `jonathon`. The key
is the `DISCOURSE_API_KEY` environment variable, expanded into the
`--auth_pairs` argument. Do not copy the key into a file or a message.

Tool names are in `references/tools-reference.md`. If a name is not
there and not in the live tool list, say so.

Reads need no confirmation. A reply or a topic edit can go when the
ask was to post that text.

Confirm in chat before any of these. Name the target and what cannot
be undone, and wait for a yes:

- deleting or renaming a category or group
- suspending, silencing, or approving or rejecting a user
- `discourse_perform_reviewable_action`
- more than one user or post; list every target first

`discourse_perform_reviewable_action` takes the action id
`discourse_get_reviewable` returns, with `confirm: true`. An unknown
result gets checked. It is not retried.

There is no suspend tool. Suspension is a reviewable action when
Discourse offers one.

A reply is plain forum speech: no sign-off, and no "thanks for
reaching out". A changelog post is not this skill.

Category and group changes are sitewide. State the fields before
creating one. Core groups such as everyone and staff cannot be edited.

Writes run at about one a second. A batch is one call at a time.
