window.__leaf = re => [...document.querySelectorAll('body *')].find(x => x.children.length === 0 && re.test(x.textContent))
window.__up = (e, n) => { for (let i = 0; i < n && e; i++) e = e.parentElement; return e }
window.__row = re => window.__up(window.__leaf(re), 3)
window.__wide = (re, w) => { let e = window.__leaf(re); while (e && e.getBoundingClientRect().width < w) e = e.parentElement; return e }
window.__bg = re => { let e = window.__leaf(re); while (e && getComputedStyle(e).backgroundColor === 'rgba(0, 0, 0, 0)') e = e.parentElement; return e }
window.__both = (a, b) => { let e = window.__leaf(a); while (e && !b.test(e.textContent)) e = e.parentElement; return e }
void 0
