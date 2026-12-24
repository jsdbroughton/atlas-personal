# Vignette brief

Recut the event's screen recordings (or the live product) as product vignettes: short,
silent, beat-by-beat animations made of the product's **real UI elements**, isolated on
black, with no browser or app chrome. The style is [@didimitrie](https://github.com/didimitrie)'s
keynote clips. The arrangement and animation are synthetic. The UI pieces and the
model images are real.

Read `SOUL.md` beside this file first. It wins over everything here.

The reference clip is `_example/`, beside this file. Read its `clip.html` first and
match it: layout, timing, scale, how the lifted UI is loaded, changed and animated, and the
model pane. Render its stills to see it, from `_kit/`:
`FFMPEG=$(which ffmpeg) node render.mjs _example --stills 1,2.6,4,5.6,7.2,8.6,10,13.9 --dsf 1 --cols 4`.

## Rules

1. **One idea per clip.** 10–15 s. Cut everything the idea doesn't need.
2. **Real product, real models.** UI comes from the live app's DOM (lifted, see below).
   3D comes from real viewer renders (screenshots of the real viewer canvas). Never draw
   geometry, never invent a UI element. You may change text, state and values inside a
   lifted copy (show "Needs review" before "Accepted", move a slider, grow bars), as long
   as the change is a state the product really shows.
3. Tasteful, not motion: no particles, glow, pulse, decorative borders, music or "preview"
   labels. No " · " separators or AI-sounding copy. Add no text of your own: every word on
   screen comes from the product.
4. Black background (`#000`). 1040×840 CSS canvas. The last frame is a designed resting
   state. Ambient motion uses `K.warp(t, DUR)` so it slows to a stop.
5. Everything on screen is a pure function of `t` in `seek(t)`: no rAF, Date.now, CSS
   transitions or Math.random (`K.rng(seed)` if needed).
6. Don't put a number on clashes saved. Don't show Revit write-back. Logos only for names
   already cleared for the event.
7. Every feature shown is "Next roadmap, in progress", never "concept". Say "in the preview
   build" where it only runs there. Made-up data (a portfolio to compare against) is said to
   be made up in the slide notes.
8. Before a lifted piece is used, run `vk.py scan <clip>/ui` and clear every email, name or
   id from a real account that isn't meant to be on screen.

## The app is read-only for you

On next.speckle.systems and the local builds you may only navigate, open tabs, expand
rows, hover, scroll and click "Load 3D". **Never** click anything that writes: Publish,
Run, Run now, Accept, Accept sure ones, Apply what's answered, Save, Create alert,
Skip, Edit, delete, toggles, and never type or send in a chat (it creates conversations).
If a state you need only exists after a write, lift the nearest real state and change the
copy instead. Don't print or copy secrets or tokens. Token files are read only by the
driver.

## Tools

All paths are relative to `vignettes/`.

- `_kit/`: Dimitrie's kit (`kit.js` K helpers, `render.mjs`), plus `next.css`/`next.js`
  (N helpers for lifted UI: `N.ui`, `N.put`, `N.leaf`, `N.text`, `N.press`, `N.at`,
  `N.cursor`). **Don't edit shared files** (`_kit/*`, `_lift/*`). Put helpers you need
  inside your own `clip.html`. If a shared file really needs a fix, say so in your report.
- `_lift/recv.py <out dir> <page origin>`: lift from a browser that is already open and
  signed in. It serves the lift code to the page and writes what
  the page sends back. See its docstring.
- `_lift/drive.py <dir>`: a headless signed-in browser at 1440×1000, DSF 2, dark mode.
  Start it in the background, one per agent, each with its own `<dir>` under
  `$SCRATCH/`.
  - next.speckle.systems: `LIFT_STATE=$SCRATCH/next-state.json`
  - a local build: `LIFT_ORIGIN=http://<host>:<port> RECORD_TOKEN_FILE=<file>`
  - `HEADED=1` shows the window (not needed).
  ```
  (LIFT_STATE=... nohup uv run --with playwright python _lift/drive.py $D > $D/log.txt 2>&1 &)
  _lift/do $D 'page.goto("https://…"); page.wait_for_timeout(8000); r = "ok"'
  _lift/do $D 'page.screenshot(path="…/a.png"); r = "ok"'
  _lift/do $D "r = lift('__row(/some text/)', '<abs path>/ui/name.html')"
  _lift/do $D "c = page.locator('canvas').first; page.screenshot(path='<abs>/assets/x.png', clip=c.bounding_box()); r = 1"
  echo stop >> $D/cmd.txt
  ```
  Each `do` line is Python with `page` (Playwright) and `lift(selector_js, path)` in
  scope. Set `r` to return a value. Selector helpers in the page (`_lift/helpers.js`):
  `__leaf(re)` (first leaf whose text matches), `__up(el, n)`, `__row(re)` (= up 3 from a
  leaf), `__wide(re, minWidth)`, `__bg(re)` (nearest ancestor with a background),
  `__both(re1, re2)` (smallest ancestor holding both). In `page.evaluate` strings, leaf
  text can include a dot or icon sibling: use `N.text` in the clip for those.
  Lift each piece separately (a bubble, a row, a card, a header), not whole pages. Keep
  files small; re-lift if a piece looks wrong.
- Rendering, from `_kit/`, with `FFMPEG=$(which ffmpeg)`:
  - stills: `node render.mjs <clip> --stills 1,4,8,11.9 --dsf 1 --cols 4 --sheet 0.5`
    → `_out/<clip>/sheet.png`. Look at it every time.
  - final: `node render.mjs <clip> --workers 3` → `<clip>.mp4` (2080×1680, 60 fps).
  Page errors print as `pageerror`. Wrap init in try/catch while debugging.

## Look and layout

- UI at scale 0.9–1.2 so text reads like the example. Model pane: rounded 16 px,
  `1px solid rgba(255,255,255,.07)`, background `#0c0d11`, the real render inside with a
  slow push. UI left, model right, unless the idea is better served otherwise (e.g. no 3D).
- A cursor (the SVG in the example) only for real clicks in the story.
- Vertically balance each scene. Nothing clipped or overlapping. Check at full
  resolution once (a crop of a 2x frame) that text is sharp.

## References

- `SOUL.md` and `_example/`.
- What each recording shows, and its caveats: ask whoever gave you the recording.
- Make a contact sheet of your recording:
  `ffmpeg -i <recording>.mp4 -vf "fps=1/3,scale=480:-1,tile=6x4:padding=4" -frames:v 1 sheet.png`
  and grab full frames with `-ss <t> -frames:v 1`.

## Done means

- `vignettes/<name>/clip.html` with `ui/` and `assets/`, and `vignettes/<name>.mp4`
  rendered.
- Report: the one idea, the beats with times, every place you changed lifted copy (and
  why that state is real), anything you couldn't make real, and any shared-file fix you
  needed. Don't commit; the main session commits.
