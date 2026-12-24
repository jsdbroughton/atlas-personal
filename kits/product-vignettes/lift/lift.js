// Serialise a live element with its computed styles inlined, diffed against a bare element of the same tag.
(() => {
  const box = document.createElement('iframe'); box.style.display = 'none'; document.body.appendChild(box)
  const cache = {}
  const base = tag => {
    if (cache[tag]) return cache[tag]
    const d = box.contentDocument, e = d.createElementNS(tag === 'svg' || box.contentWindow.SVGElement && false ? 'http://www.w3.org/2000/svg' : 'http://www.w3.org/1999/xhtml', tag)
    d.body.appendChild(e); const cs = box.contentWindow.getComputedStyle(e), o = {}
    for (const p of cs) o[p] = cs.getPropertyValue(p)
    e.remove(); return (cache[tag] = o)
  }
  const SKIP = /^(transition|animation|will-change|cursor|pointer-events|user-select|-webkit-user|caret|outline|inset-block|inset-inline|block-size|inline-size|min-block|min-inline|max-block|max-inline|perspective-origin|transform-origin|-webkit-locale|scrollbar)/
  const INH = /^(color|font|line-height|letter-spacing|text-(align|indent|transform|rendering|shadow)|white-space|word-|visibility|direction|-webkit-font-smoothing|-webkit-text-fill|list-style|tab-size|hyphens|quotes|font-feature|font-variation|text-wrap)/
  function copy(src, dst, root) {
    if (src.nodeType !== 1) return
    const cs = getComputedStyle(src), b = base(src.tagName.toLowerCase()), pc = root ? null : getComputedStyle(src.parentElement)
    let s = ''
    for (const p of cs) {
      if (p.startsWith('--') || SKIP.test(p)) continue
      const v = cs.getPropertyValue(p)
      if (pc && INH.test(p)) { if (v !== pc.getPropertyValue(p)) s += `${p}:${v};`; continue }
      if (v !== b[p] || /^(border-.*-(width|style)|box-sizing)$/.test(p)) s += `${p}:${v};`
    }
    if (root) s += 'margin:0;position:relative;inset:auto;'
    for (const a of [...dst.attributes]) if (a.name === 'id' || a.name === 'class' || a.name.startsWith('data-') || a.name.startsWith('aria-')) dst.removeAttribute(a.name)
    dst.setAttribute('style', s)
    if (src.tagName === 'INPUT' || src.tagName === 'TEXTAREA') dst.setAttribute('value', src.value)
    if (src.tagName === 'IMG') dst.setAttribute('src', src.currentSrc || src.src)
    const a = [...src.childNodes], c = [...dst.childNodes]
    for (let i = 0; i < a.length; i++) copy(a[i], c[i], false)
  }
  window.__lift = el => { const c = el.cloneNode(true); copy(el, c, true); return c.outerHTML }
})()
