// Helpers for clips built from UI lifted out of next.speckle (vignettes/_lift).
const N = {
  // Load lifted elements: N.ui({ name: '/clip/ui/name.html' }) -> { name: wrapper div } appended to body.
  async ui(map, parent = document.body) {
    const out = {}
    await Promise.all(Object.entries(map).map(async ([k, src]) => {
      const d = document.createElement('div'); d.className = 'ui'; d.id = k
      d.innerHTML = await (await fetch(src)).text(); parent.appendChild(d); out[k] = d
    }))
    return out
  },
  // Place a wrapper at x, y with scale s; rise/fade in by k (0..1).
  put(el, x, y, s = 1, k = 1, dy = 14) {
    el.style.opacity = K.smooth(K.clamp(k)); el.style.transform = `translate(${x}px,${y + (1 - K.outCubic(K.clamp(k))) * dy}px) scale(${s})`
  },
  // Text leaf inside a lifted element.
  leaf(root, re) { return [...root.querySelectorAll('*')].find(x => x.children.length === 0 && re.test(x.textContent.trim())) },
  // Text node inside a lifted element (its parent may also hold an icon or dot).
  text(root, re) { const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT); let n; while ((n = w.nextNode())) if (re.test(n.data.trim())) return n },
  press(t, at) { return 1 - .06 * Math.exp(-Math.pow((t - at) / .08, 2)) },
  at(el, fx = .5, fy = .5) { const r = el.getBoundingClientRect(); return [r.left + r.width * fx, r.top + r.height * fy] },
  // Cursor along keyframes [[t, x, y]...], pressed near each time in clicks, visible over [a, b].
  cursor(el, t, keys, clicks = [], vis = [0, 1e9]) {
    let i = 0; while (i < keys.length - 2 && t > keys[i + 1][0]) i++
    const a = keys[i], b = keys[i + 1], k = K.inOut(K.seg(t, a[0], b[0]))
    const p = Math.min(1, ...clicks.map(c => Math.abs(t - c) / .08))
    el.style.transform = `translate(${K.lerp(a[1], b[1], k)}px,${K.lerp(a[2], b[2], k)}px) scale(${.92 + .08 * p})`
    el.style.opacity = Math.min(K.seg(t, vis[0], vis[0] + .3), 1 - K.seg(t, vis[1], vis[1] + .3))
  }
}
