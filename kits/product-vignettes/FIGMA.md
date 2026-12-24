# Place reels in a Figma Slides deck

The route shown to work: Claude, driving the deck's own tab in the person's browser with Claude in
Chrome, where the page exposes `figma`. Another agent can follow it with any browser tool that runs
JavaScript in that tab and puts files into a file input; the tool names below are Claude in Chrome's.
The Figma MCP's `use_figma` runs the same Plugin API, but it can't upload video and its call limit
can run out mid-deck.

1. `vk.py deck <name>` checks the sign-off and prints the upload parts (9 MB each, the browser
   tool takes 10 MB a call) and the payload.
2. Open the deck tab. Paste `deck.js` with `javascript_tool`, then `__deck.list()` and check
   the deck key and the slide you're about to touch with the person.
3. `__deck.upload()`, `find` "vignette video upload", `file_upload` every part.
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
