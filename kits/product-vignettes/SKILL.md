---
name: product-vignettes
description: Make short product vignettes from real Speckle UI (lifted from the live app, real model renders), splice them into two- or three-shot reels, and place them as video slides in a Figma Slides deck. Use when building webinar, keynote or customer-deck clips of Speckle Next features, recutting screen recordings into vignettes, joining clips into one slide video, or putting a video on a Figma slide.
---

# Product vignettes

Silent, beat-by-beat clips of one product idea each, made of the product's real UI on black,
then spliced into one video per slide. The toolkit is this folder
(`atlas-personal/kits/product-vignettes`, in a public repo: changes go in by pull request).
Event folders stay in the Speckle atlas root's
`--code-experiments/`. The first event built with it is `--code-experiments/next-webinar-2026-12-08` (its `PLAN.md`
has the history; its `vignettes/` is the worked example).

## Rules

These come from the people who own the decks and win over anything else.

- Every word and UI piece on screen comes from the product. 3D is real model geometry
  (viewer renders or meshes exported from a real model), never drawn.
- Features are "Next roadmap, in progress", never "concept". Say "in the preview build" where
  a feature only runs there. Data you made up is called made up in the slide notes.
- No number on clashes saved. No Revit write-back. Logos only for names cleared for the event.
- The product is read-only while you lift: navigate, expand, hover, scroll. Never Publish,
  Run, Accept, Save, Create alert, toggle, or type in a chat.
- Event folders stay local; the toolkit is public, so nothing from an event goes into it. Secrets and tokens are never printed or copied;
  token files are read only by the lift driver.
- Confirm the deck URL with the person before the first write to it.

## 1. Start an event

```
python3 <toolkit>/vk.py init <event>/vignettes
```

Copies `kit/` to `_kit/` (Dimitrie's keynote-clips kit plus the N helpers), `lift/` to
`_lift/`, the brief and a `reels.toml` skeleton, writes `KIT` (the toolkit commit it came from)
and installs the renderer. Each event keeps its own kit snapshot, so an old event still renders
the same after the toolkit changes. Fix kit bugs in the toolkit, not in an event's `_kit/`.

## 2. Build vignettes

Follow `vignettes/BRIEF.md`: one idea per clip, 10–15 s, 1040×840 on black, every visual a
pure function of `t`, the last frame a designed resting state. To get the UI, pick one:

- `_lift/recv.py <clip>/ui <page origin>`: lift from a browser already open and signed in
  (the in-app pane or Chrome). In the page, `eval` the served `inject.js`, then
  `__send(__row(/text/), 'name.html')`. Stop the receiver when done.
- `_lift/drive.py <dir>`: a headless signed-in browser you drive line by line (see BRIEF).

Then `python3 <toolkit>/vk.py scan <clip>/ui` and clear real emails, names and ids that
aren't meant to be seen. Render from `_kit/`: stills first (`--stills … --sheet`), look, then
`FFMPEG=$(which ffmpeg) node render.mjs <clip> --workers 3`. Builder agents can run in
parallel, one clip each, each with its own lift dir; the main session commits.

## 3. Splice reels

Pair clips whose ideas follow on (a ranked list, then a set made from it, then a question
asked with it). Describe each reel in `vignettes/reels.toml`, then from `vignettes/`:

```
python3 <toolkit>/vk.py reels            # all, or name some
```

- **settle** is when a lead shot's last beat has come to rest. Judge it from frames: the slow
  3D push keeps the image moving, so a frame diff can't find it. The cut is
  settle + hold (1.8 s) + dip (0.5 s), so no join feels breathless.
- **start** on the first shot skips the black opening: Figma uses frame 0 as the thumbnail.
  The build fails a reel whose frame 0 is black.
- A lead shot that would click into the next shot's page during its hold gets a lead copy:
  copy it to `_pairs/<clip>-lead/`, hide its cursor, push its click beats to 99
  (`Object.assign(T, {click: 99, …})`), render it, and use `_pairs/<clip>-lead` as the shot.
- The build refuses a reel whose clip renders are older than their source.

Then look at every `pairs/qa/<name>.png`: row 1 is frame 0 (the thumbnail) and the last frame
(the loop seam); each further row is a join: settled, end of hold, mid-dip, next shot 0.9 s in.
The hold frames should show the same page, at rest. When they do: `vk.py ok <name>`.
`pairs/build.json` records each reel's cuts, its hash and the ffmpeg, Chrome and renderer versions.

## 4. Place in the deck

The Figma MCP's `use_figma` runs the same Plugin API, but it can't upload video and its call
limit can run out mid-deck. So placement runs in the deck's own tab in the person's browser
(Claude in Chrome), where the page exposes `figma`:

1. `vk.py deck <name>` checks the sign-off and prints the upload parts (9 MB each, the browser
   tool takes 10 MB a call) and the payload.
2. Open the deck tab. Paste `deck.js` with `javascript_tool`, then `__deck.list()` and check
   the deck key and the slide you're about to touch with the person.
3. `__deck.upload()`, `find` "claude video upload", `file_upload` every part.
4. `await __deck.place(payload)`. With no `slide` it clones the template next to itself and
   returns the new id: write it into `reels.toml`. A re-cut swaps only the video and reports
   `changed: false` if the bytes are the same.
5. `await __deck.readback([ids])`, then `__deck.cleanup()`.
6. Notes, by hand: `speakerNotes` isn't reachable from the page. Select the slide, click
   inside the notes text, take a zoomed screenshot to confirm the caret is in the notes, then
   cmd+a and type. Keystrokes that land on the canvas fire shortcuts.
7. Check playback: present menu → Presentation; in the audience tab read each `<video>`'s
   duration, size and paused state; close that tab.

Gotchas: select slides with `figma.currentPage.selection` and `figma.viewport`, not by
navigating (a "Leave site?" dialog blocks while uploads save). Return values that look like a
query string (`a=b&c`) are blocked by the browser tool; shape output as arrays or objects.
Write `String.fromCharCode(8232)` for a U+2028 line separator; the tool rejects `\u2028`.
To edit text, set the whole string, then style ranges.

If `javascript_tool` starts failing with "Cannot access a chrome-extension:// URL of different
extension" right after `file_upload` (seen 21 Dec, in a fresh tab too; the same steps worked
on 8 Dec), the tab's page is out of reach and the uploaded bytes with it. Don't retry in that
tab: close it, tell the person, and check whether another extension acts on figma.com. The deck
is unchanged until `place` or `setVideo` runs. A raw file key in a return value is blocked as
base64 by the browser tool; compare it in the page (`__deck.key() === '…'`) instead.

## Done means

Each reel built, its sheet signed off, placed, read back, notes typed, played in present mode,
and the event's `reels.toml` and `PLAN.md` committed in the event repo.
