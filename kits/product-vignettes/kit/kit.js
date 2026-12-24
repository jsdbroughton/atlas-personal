// Shared clip vocabulary. Every visual is a pure function of t so clips render frame-exact.
const K = {
  W: 1040, H: 840, BG: '#000000', BLUE: '#0d99ff', GRAY: '#8c9199', INK: '#f4f4f5', TILE: '#f6f6f7',
  clamp: (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)),
  lerp: (a, b, k) => a + (b - a) * k,
  seg: (t, a, b) => K.clamp((t - a) / (b - a)),
  smooth: x => x * x * (3 - 2 * x),
  outCubic: x => 1 - Math.pow(1 - x, 3),
  outQuint: x => 1 - Math.pow(1 - x, 5),
  inOut: x => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2),
  outBack: (x, s = 1.4) => 1 + (s + 1) * Math.pow(x - 1, 3) + s * Math.pow(x - 1, 2),
  rng(seed) { let s = seed >>> 0; return () => { s = (s + 0x6d2b79f5) >>> 0; let z = s; z = Math.imul(z ^ (z >>> 15), z | 1); z ^= z + Math.imul(z ^ (z >>> 7), z | 61); return ((z ^ (z >>> 14)) >>> 0) / 4294967296 } },
  // Ambient time: identical to t, then decelerates to rest so the last frame can hold on stage.
  warp(t, dur, stop = 2.2) {
    const s = dur - stop
    if (t <= s) return t
    const k = K.clamp((t - s) / stop)
    return s + stop * (k - k * k / 2)
  },
  hex(c) { const n = parseInt(c.slice(1), 16); return [(n >> 16) & 255, (n >> 8) & 255, n & 255] },
  mix(a, b, k) { const x = K.hex(a), y = K.hex(b); return x.map((v, i) => Math.round(K.lerp(v, y[i], k))) },
  rgba: (c, a) => `rgba(${c[0]},${c[1]},${c[2]},${a})`,
  async images(map) {
    const out = {}
    await Promise.all(Object.entries(map).map(([k, src]) => new Promise((res, rej) => {
      const i = new Image(); i.onload = () => { out[k] = i; res() }; i.onerror = () => rej(new Error('image ' + src)); i.src = src
    })))
    return out
  },
  async fonts() { await document.fonts.load('600 40px "Inter Variable"'); await document.fonts.ready },
  canvas(el) {
    const dsf = window.devicePixelRatio || 1
    el.width = K.W * dsf; el.height = K.H * dsf
    el.style.width = K.W + 'px'; el.style.height = K.H + 'px'
    const ctx = el.getContext('2d'); ctx.scale(dsf, dsf)
    return ctx
  },
  logo(ctx, img, x, y, s) {
    const a = (img.naturalWidth || 1) / (img.naturalHeight || 1)
    const w = a >= 1 ? s : s * a, h = a >= 1 ? s / a : s
    ctx.drawImage(img, x - w / 2, y - h / 2, w, h)
  },
  tile(ctx, img, x, y, size, { alpha = 1, fog = 0, inset = 0.62, glow = 0 } = {}) {
    if (alpha <= 0.002 || size <= 0) return
    const r = size * 0.235, l = x - size / 2, t = y - size / 2
    ctx.save(); ctx.globalAlpha = alpha
    ctx.shadowColor = 'rgba(0,0,0,0.55)'; ctx.shadowBlur = size * 0.32; ctx.shadowOffsetY = size * 0.12
    ctx.fillStyle = K.TILE; ctx.beginPath(); ctx.roundRect(l, t, size, size, r); ctx.fill()
    ctx.shadowColor = 'transparent'
    if (img) K.logo(ctx, img, x, y, size * inset)
    if (fog > 0) { ctx.fillStyle = `rgba(18,18,20,${fog})`; ctx.beginPath(); ctx.roundRect(l, t, size, size, r); ctx.fill() }
    if (glow > 0) { ctx.strokeStyle = `rgba(13,153,255,${glow})`; ctx.lineWidth = size * 0.05; ctx.beginPath(); ctx.roundRect(l - 3, t - 3, size + 6, size + 6, r + 3); ctx.stroke() }
    ctx.restore()
  },
  halo(ctx, x, y, r, c, a) {
    if (a <= 0) return
    const g = ctx.createRadialGradient(x, y, 0, x, y, r)
    g.addColorStop(0, K.rgba(c, a)); g.addColorStop(0.35, K.rgba(c, a * 0.32)); g.addColorStop(1, K.rgba(c, 0))
    ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.fillStyle = g
    ctx.fillRect(x - r, y - r, r * 2, r * 2); ctx.restore()
  },
  // Flat app icon: no shadow, no stroke. Marks that ship as a full square fill it edge to edge.
  icon(ctx, img, x, y, size, { alpha = 1, inset = 0.6, bleed = false } = {}) {
    if (alpha <= 0.002) return
    const r = size * 0.225, l = x - size / 2, t = y - size / 2
    ctx.save(); ctx.globalAlpha = alpha
    ctx.beginPath(); ctx.roundRect(l, t, size, size, r)
    if (bleed) { ctx.clip(); ctx.drawImage(img, l, t, size, size) }
    else { ctx.fillStyle = '#e9e9ec'; ctx.fill(); K.logo(ctx, img, x, y, size * inset) }
    ctx.restore()
  },
  // The chapter device: every clip opens and passes through this tile at the card centre.
  core(ctx, img, x, y, size, energy = 0) {
    K.halo(ctx, x, y, size * 2.3, [13, 153, 255], 0.3 + energy * 0.5)
    const r = size * 0.27, l = x - size / 2, t = y - size / 2
    ctx.save()
    ctx.shadowColor = 'rgba(13,153,255,0.55)'; ctx.shadowBlur = 34 + energy * 40
    ctx.fillStyle = '#0c0d10'; ctx.beginPath(); ctx.roundRect(l, t, size, size, r); ctx.fill()
    ctx.shadowColor = 'transparent'
    ctx.strokeStyle = `rgba(13,153,255,${0.6 + energy * 0.4})`; ctx.lineWidth = 2.5; ctx.stroke()
    K.logo(ctx, img, x, y, size * 0.56)
    ctx.restore()
  }
}
