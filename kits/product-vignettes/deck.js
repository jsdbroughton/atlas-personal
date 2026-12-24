// Figma Slides helpers, run inside the deck's own browser tab (Claude in Chrome javascript_tool), where the
// page exposes the Plugin API as `figma`. Paste this whole file once per page load, then call window.__deck.*.
// Every write takes the deck's file key and refuses to run in any other file (a reel once went to the wrong deck).
// Speaker notes are not reachable from the page: type them in the notes pane (see SKILL.md).
(() => {
  const BLUE = { r: 20 / 255, g: 111 / 255, b: 1 }, WHITE = { r: 1, g: 1, b: 1 }
  const key = () => location.pathname.split('/')[2]
  const guard = file => { if (key() !== file) throw new Error(`this tab is deck ${key()}, not ${file}`) }
  const node = async id => { const n = await figma.getNodeByIdAsync(id); if (!n) throw new Error(`no node ${id}`); return n }
  const videoOf = s => s.findAll(n => 'fills' in n && Array.isArray(n.fills) && n.fills.some(f => f.type === 'VIDEO'))[0]
  const titleOf = s => s.findAll(n => n.type === 'TEXT').sort((a, b) => (b.fontSize || 0) - (a.fontSize || 0))[0]
  const flat = () => figma.getSlideGrid().flat()

  window.__deck = {
    key,

    // Every slide in order: index (1-based, skipped slides included), id, skipped, first 60 characters of its title.
    list: () => flat().map((s, i) => ({ i: i + 1, id: s.id, skip: s.isSkippedSlide, title: (titleOf(s)?.characters || '').replace(/\s+/g, ' ').slice(0, 60) })),

    // A hidden file input the browser tool's file_upload can target (find "claude video upload").
    // Each chosen file lands in window.__vid[name] as bytes.
    upload: () => {
      document.getElementById('__up')?.remove(); window.__vid = {}
      const i = document.createElement('input'); i.type = 'file'; i.multiple = true; i.id = '__up'
      i.setAttribute('aria-label', 'claude video upload')
      i.style.cssText = 'position:fixed;left:0;top:0;width:10px;height:10px;opacity:0.01;z-index:99999'
      i.addEventListener('change', async () => { for (const f of i.files) window.__vid[f.name] = new Uint8Array(await f.arrayBuffer()) })
      document.body.appendChild(i); return 'ready'
    },

    // Join <video>.part-00, -01 … into one buffer; returns its size so it can be checked against vk.py's "bytes".
    bytes: video => {
      const parts = Object.keys(window.__vid || {}).filter(k => k.startsWith(video + '.part-')).sort()
      if (!parts.length) throw new Error(`no parts for ${video} uploaded`)
      const all = new Uint8Array(parts.reduce((n, k) => n + window.__vid[k].length, 0)); let at = 0
      for (const k of parts) { all.set(window.__vid[k], at); at += window.__vid[k].length }
      return all
    },

    // White lines, then the last phrase in blue, vertically centred on the slide. Sets the whole string at once:
    // editing a range with insert/deleteCharacters miscounts around U+2028 line separators.
    setTitle: async (file, slideId, [white, blue], style = {}) => {
      guard(file)
      const s = await node(slideId), t = titleOf(s)
      const font = t.fontName === figma.mixed ? t.getRangeFontName(0, 1) : t.fontName
      await figma.loadFontAsync(font)
      t.characters = white + blue
      t.setRangeFills(0, white.length, [{ type: 'SOLID', color: WHITE }])
      t.setRangeFills(white.length, white.length + blue.length, [{ type: 'SOLID', color: style.blue || BLUE }])
      t.resize(style.width || 600, t.height); t.textAutoResize = 'HEIGHT'
      t.y = Math.round(s.height / 2 - t.height / 2); t.name = (white + blue).replace(/\s+/g, ' ').trim()
      return { title: t.name, h: t.height }
    },

    // Swap the video on the slide's video layer, keeping its fill settings and playback (autoplay, loop, muted).
    setVideo: async (file, slideId, video) => {
      guard(file)
      const s = await node(slideId), r = videoOf(s)
      if (!r) throw new Error(`slide ${slideId} has no video layer`)
      const v = await figma.createVideoAsync(window.__deck.bytes(video))
      const old = r.fills.find(f => f.type === 'VIDEO')
      if (old.videoHash === v.hash) return { slide: slideId, changed: false }
      r.fills = r.fills.map(f => f.type === 'VIDEO' ? { ...JSON.parse(JSON.stringify(f)), videoHash: v.hash } : f)
      r.name = video.replace(/\.mp4$/, '')
      return { slide: slideId, changed: true }
    },

    // vk.py deck <name> prints the payload. With no slide yet, clone the template next to it; the new id goes back
    // into reels.toml. Returns the slide id. Notes are typed by hand afterwards.
    place: async p => {
      guard(p.file)
      let id = p.slide
      if (!id) { const t = await node(p.template); const c = t.clone(); t.parent.insertChild(t.parent.children.indexOf(t) + 1, c); id = c.id }
      const title = p.title ? await window.__deck.setTitle(p.file, id, p.title, p.style) : null
      const video = await window.__deck.setVideo(p.file, id, p.video)
      const s = await node(id); figma.currentPage.selection = [s]; figma.viewport.scrollAndZoomIntoView([s])
      return { slide: id, created: !p.slide, title, video }
    },

    // What is in the deck now, for the slides you touched.
    readback: async ids => Promise.all(ids.map(async id => {
      const s = await node(id), r = videoOf(s), i = flat().indexOf(s)
      return { id, i: i + 1, skip: s.isSkippedSlide, title: titleOf(s)?.name, video: r?.name, hash: (r?.fills.find(f => f.type === 'VIDEO')?.videoHash || '').slice(0, 8), play: r?.playbackSettings }
    })),

    cleanup: () => { document.getElementById('__up')?.remove(); delete window.__vid; return 'clean' },
  }
  return 'deck helpers ready in ' + key()
})()
