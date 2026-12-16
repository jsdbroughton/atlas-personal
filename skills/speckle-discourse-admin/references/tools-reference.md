# speckle-discourse tool names

Condensed from the `@discourse/mcp` README. This server is started with
`--toolsets all --allow_writes` and `--tools_mode discourse_api_only`,
so every built-in domain below is registered. If a name here disagrees
with the live tool list, the live list wins.

## Read / search

No confirmation.

- `discourse_search` — topic-level search.
- `discourse_filter_topics` — Discourse's filter query language
  (category, tag, status, dates, likes/posts/views thresholds, ordering).
- `discourse_read_topic` / `discourse_read_post` — full thread or one post.
- `discourse_get_user` / `discourse_list_user_posts` — profile and post
  history for a username.
- `discourse_list_categories` — category directory, including
  admin-visible fields when the key is an admin key.
- `discourse_list_groups` — group directory.

## Reply / post

Writes, attributed to jonathon.

- `discourse_create_post` — reply in an existing topic.
- `discourse_create_topic` — new topic, with `category_id` and `tags`.
- `discourse_update_topic` — retitle, recategorize, retag.
- `discourse_create_private_message` /
  `discourse_reply_private_message` /
  `discourse_invite_to_private_message` — private messages. Listing and
  reading cover jonathon's mailboxes unless a group mailbox is named.

## Categories

- `discourse_create_category` — name, color, text_color, emoji/icon,
  parent_category_id, description. This package has no update or delete
  tool for categories. Say so rather than inventing one.

## Groups

- Create, update, and permanently delete a custom group.
- Read members and owners. Add or remove members. Promote or demote
  owners by username, numeric id, or email.
- List pending join requests. Approve or deny them.
- Public join, leave, and request flows.
- Invite an address that has no account yet.
- Core groups (everyone, staff) cannot be created, deleted, or have
  their membership changed. Discourse refuses.

## Users / administration

- `discourse_list_users` — active, new, staff, suspended, silenced,
  pending, staged. Requires an admin key.
- `discourse_create_user` / `discourse_update_user`.
- Activation and approval state changes under `administration`.
- Admin-visible site settings are readable. A site-setting write is a
  separate confirm, whatever tool exposes it.

## Moderation queue

- `discourse_get_review_queue_count` — pending reviewable count.
- `discourse_list_reviewables` — send `status` and `offset`. Follow
  `next_offset` until `has_more` is false. Page size is 10.
- `discourse_list_reviewable_topics` — a convenience grouping, not the
  queue count.
- `discourse_get_reviewable` — one item, including `available_actions`.
  Call this before acting. Use the id it returns.
- `discourse_perform_reviewable_action` — one action, `confirm: true`.
  A failure after dispatch is an unknown outcome. Check it. Do not
  retry it.

## Not a separate tool

- Suspending or silencing a user, except as a reviewable action
  Discourse is already offering.
- Themes, webhooks, workflows, and AI administration are inside
  `--toolsets all`. Leave them alone unless the ask names that work.
