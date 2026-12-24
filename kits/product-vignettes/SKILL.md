---
name: product-vignettes
description: Make short product vignettes from real Speckle UI (lifted from the live app, real model renders), splice clips that belong together into reels, and place them as video slides in a deck (Figma Slides preferred). Use when building webinar, keynote or customer-deck clips of Speckle Next features, recutting screen recordings into vignettes, joining clips into one slide video, or putting a video on a slide.
---

# Product vignettes

Read [SOUL.md](SOUL.md) first. It wins over everything below: curate, less is more; tasteful, not
motion; real product, real models; no music.

Silent, beat-by-beat clips of one product idea each, made of the product's real UI on black,
one video per slide. The toolkit is this folder (`atlas-personal/kits/product-vignettes`, in a
public repo: changes go in by pull request). Event folders stay in the Speckle atlas root's
`--code-experiments/`. The first one, `next-webinar-2026-12-08`, is the worked example: its
`PLAN.md` has the history, its `vignettes/` the clips.

Any agent with a shell and a browser it can drive can use this. Claude and Figma Slides are
preferred because they are shown to work; neither is required.

## Rules

These come from the people who own the decks and hold alongside SOUL.md.

- Every word and UI piece on screen comes from the product. 3D is real model geometry
  (viewer renders or meshes exported from a real model), never drawn.
- Features are "Next roadmap, in progress", never "concept". Say "in the preview build" where
  a feature only runs there. Data you made up is called made up in the slide notes.
- No number on clashes saved. No Revit write-back. Logos only for names cleared for the event.
- The product is read-only while you lift: navigate, expand, hover, scroll. Never Publish,
  Run, Accept, Save, Create alert, toggle, or type in a chat.
- Event folders stay local; the toolkit is public, so nothing from an event goes into it. Secrets and tokens are never printed or copied;
  token files are read only by the lift driver.

## 1. Start an event

```
python3 <toolkit>/vk.py init <event>/vignettes
```

Copies `kit/` to `_kit/` ([@didimitrie](https://github.com/didimitrie)'s keynote-clips kit plus the N helpers), `lift/` to
`_lift/`, `SOUL.md`, the brief and a `reels.toml` skeleton, writes `KIT` (the toolkit commit it came from)
and installs the renderer. Each event keeps its own kit snapshot, so an old event still renders
the same after the toolkit changes. Fix kit bugs in the toolkit, not in an event's `_kit/`.

## 2. Build vignettes

Follow `vignettes/BRIEF.md`: one idea per clip, 10–15 s, 1040×840 on black, every visual a
pure function of `t`, the last frame a designed resting state. To get the UI, pick one:

- `_lift/recv.py <clip>/ui <page origin>`: lift from a browser already open and signed in
  (any browser). In the page, `eval` the served `inject.js`, then
  `__send(__row(/text/), 'name.html')`. Stop the receiver when done.
- `_lift/drive.py <dir>`: a headless signed-in browser you drive line by line (see BRIEF).

Then `python3 <toolkit>/vk.py scan <clip>/ui` and clear real emails, names and ids that
aren't meant to be seen. Render from `_kit/`: stills first (`--stills … --sheet`), look, then
`FFMPEG=$(which ffmpeg) node render.mjs <clip> --workers 3`. Builder agents can run in
parallel, one clip each, each with its own lift dir; the main session commits.

## 3. Splice reels

One clip on its own is the default. Pair clips only when the second idea needs the first (a ranked
list, then a set made from it, then a question asked with it). Describe each reel in `vignettes/reels.toml`, then from `vignettes/`:

```
python3 <toolkit>/vk.py reels            # all, or name some
```

- **settle** is when a lead shot's last beat has come to rest. Judge it from frames: the slow
  3D push keeps the image moving, so a frame diff can't find it. The cut is
  settle + hold (1.8 s) + dip (0.5 s), so no join feels breathless.
- **start** on the first shot skips the black opening: Figma, for one, uses frame 0 as the thumbnail.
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

`vk.py ok` leaves a finished, silent `pairs/<name>.mp4` that any deck tool can hold. Confirm the
deck and the slide with the person before the first write.

- **Figma Slides** (preferred, and the route shown to work): follow [FIGMA.md](FIGMA.md).
- **Any other deck** (Keynote, PowerPoint, Google Slides): insert the mp4 with that tool's own
  video insert, at the size of the slide's video area, set to play on its own and loop. This
  route is untried with this kit, so say so, and check one slide fully before doing the rest.

Either way, finish by typing the notes, then play the deck in present mode and check that each
video is the right one and starts by itself.

## Done means

Each reel built, its sheet signed off, placed, read back, notes typed, played in present mode,
and the event's `reels.toml` and `PLAN.md` committed in the event repo.
