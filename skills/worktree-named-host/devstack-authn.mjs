// Preloaded into a worktree's frontend dev server (NODE_OPTIONS=--import, written by
// `devstack signin`). A page load on the worktree's named host that arrives without an
// `authn` cookie, or with one the API no longer accepts, gets one holding the dev
// account's token, so every named host starts signed in. A numbered host recycles
// across worktrees, so a page can still carry a previous owner's cookie; that is the
// "no longer accepted" case, not just a missing one. Loopback requests only;
// `?devstack-signin=off` stops it for that host.
//
// The same page loads get the worktree's label in front of the tab title and in a
// notch on the window's bottom edge. Both outlive the redirects and route changes that
// drop the `#label` devstack prints. They are the only things devstack puts in the page
// itself; keep it that way.
import http from 'node:http'
import { readFileSync, statSync } from 'node:fs'

const file = process.env.DEVSTACK_AUTHN_FILE
const label = process.env.DEVSTACK_HOST_LABEL
const base = process.env.NUXT_PUBLIC_BASE_URL
const api = process.env.NUXT_PUBLIC_API_ORIGIN
const OFF = 'devstack_signin'
const LOOPBACK = new Set(['127.0.0.1', '::1', '::ffff:127.0.0.1'])
// Only definite answers are kept, and not for long: a stack can be reset under a token.
const KEEP_MS = { ok: 5 * 60_000, rejected: 60_000 }

const verdicts = new Map()
let cached = { mtime: 0, token: null }

const readToken = () => {
  const { mtimeMs } = statSync(file, { throwIfNoEntry: false }) ?? {}
  if (!mtimeMs) return null
  if (mtimeMs !== cached.mtime) {
    let token = null
    try {
      token = JSON.parse(readFileSync(file, 'utf8')).token ?? null
    } catch {
      // Half-written by a re-mint: try again next load.
      return null
    }
    cached = { mtime: mtimeMs, token }
  }
  return cached.token
}

const accepted = async (token) => {
  const known = verdicts.get(token)
  if (known && Date.now() - known.at < KEEP_MS[known.verdict])
    return known.verdict === 'ok'
  let verdict
  try {
    const res = await fetch(`${api}/graphql`, {
      method: 'POST',
      headers: { 'content-type': 'application/json', authorization: `Bearer ${token}` },
      body: JSON.stringify({ query: '{ activeUser { id } }' }),
      signal: AbortSignal.timeout(5_000)
    })
    if (res.status === 401 || res.status === 403) verdict = 'rejected'
    else if (res.ok)
      verdict = (await res.json())?.data?.activeUser?.id ? 'ok' : 'rejected'
  } catch {
    // API not up yet: leave this page signed out, ask again on the next load.
  }
  if (verdict) verdicts.set(token, { verdict, at: Date.now() })
  return verdict === 'ok'
}

const cookies = (req) =>
  Object.fromEntries(
    (req.headers.cookie ?? '')
      .split(';')
      .map((c) => {
        const at = c.indexOf('=')
        return [c.slice(0, at).trim(), c.slice(at + 1).trim()]
      })
      .filter(([k]) => k)
  )

const appendCookie = (res, value) => {
  const prev = res.getHeader('set-cookie')
  res.setHeader('set-cookie', [...(prev ? [prev].flat() : []), value])
}

const pageLoad = (req, host) =>
  req.method === 'GET' &&
  req.headers.host === host &&
  (req.headers.accept ?? '').includes('text/html')

const wanted = (req, host) => {
  if (!pageLoad(req, host) || !LOOPBACK.has(req.socket.remoteAddress)) return null
  const switchTo = new URL(req.url, 'http://x').searchParams.get('devstack-signin')
  const jar = cookies(req)
  return {
    switchTo,
    off: switchTo !== 'on' && jar[OFF] === 'off',
    existing: jar.authn ? decodeURIComponent(jar.authn) : null
  }
}

// This and showNotch run in the page. It writes only when the label is missing, so its own write, which
// the observer also reports, ends there.
const keepLabel = (label) => {
  const fix = () => {
    const title = document.title
    if (title === label || title.startsWith(`${label} · `)) return
    document.title = title ? `${label} · ${title}` : label
  }
  new MutationObserver(fix).observe(document.head, {
    childList: true,
    characterData: true,
    subtree: true
  })
  fix()
}

// For the eye only: clicks and elementFromPoint pass through, and the closed shadow root
// keeps the text out of innerText and test locators. It starts right of centre because
// the Nuxt devtools pill, 58px each side when open, holds the middle.
const showNotch = (label) => {
  if (window !== top || navigator.webdriver) return
  const notch = document.createElement('div')
  notch.id = 'devstack-notch'
  notch.setAttribute('aria-hidden', 'true')
  notch.style.cssText = `all: initial; position: fixed; bottom: 0; left: calc(50% + 72px);
    z-index: 2147483644; pointer-events: none; padding: 0 8px; white-space: nowrap;
    font: 10px/14px ui-monospace, monospace; color: #e4e4e8;
    background: rgb(40 40 46 / 75%); border-radius: 6px 6px 0 0`
  const shadow = notch.attachShadow({ mode: 'closed' })
  shadow.innerHTML = '<style>@media print { :host { display: none !important } }</style>'
  shadow.append(label)
  addEventListener('DOMContentLoaded', () => document.documentElement.append(notch))
}

// `nuxt dev` pipes each page from an inner server to the port. Only the inner response
// ends with the whole page and its headers unsent; the outer one passes through.
const addLabel = (res) => {
  const script = `<script>for (const show of [${keepLabel}, ${showNotch}]) show(${JSON.stringify(label)})</script>`
  const end = res.end
  res.end = function (chunk, ...rest) {
    const html = String(res.getHeader('content-type')).startsWith('text/html')
    if (html && !res.headersSent && chunk?.includes?.('<head>')) {
      chunk = chunk.toString().replace('<head>', () => `<head>${script}`)
      if (res.hasHeader('content-length'))
        res.setHeader('content-length', Buffer.byteLength(chunk))
    }
    return end.call(this, chunk, ...rest)
  }
}

if (file && base && api) {
  const host = new URL(base).host
  const emit = http.Server.prototype.emit
  http.Server.prototype.emit = function (event, req, res) {
    // Before the loopback check: nuxt's inner server, on a unix socket, has no address.
    if (label && event === 'request' && pageLoad(req, host)) addLabel(res)
    const want = event === 'request' && wanted(req, host)
    if (!want) return emit.apply(this, arguments)
    const args = arguments
    void (async () => {
      try {
        await sign(want, res)
      } finally {
        emit.apply(this, args)
      }
    })()
    return true
  }
}

async function sign(want, res) {
  if (want.switchTo === 'off') appendCookie(res, `${OFF}=off; Path=/; SameSite=Lax`)
  if (want.switchTo === 'on') appendCookie(res, `${OFF}=; Path=/; Max-Age=0`)
  if (want.off || want.switchTo === 'off') return
  // A cookie a previous owner of this (recycled) host left behind fails here the
  // same as a missing or revoked one; both fall through to this worktree's token.
  if (want.existing && (await accepted(want.existing))) return
  const token = readToken()
  if (token && (await accepted(token))) {
    appendCookie(
      res,
      `authn=${encodeURIComponent(token)}; Path=/; SameSite=Lax; Max-Age=2592000`
    )
  }
}
