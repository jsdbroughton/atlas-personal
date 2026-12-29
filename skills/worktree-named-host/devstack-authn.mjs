// Preloaded into a worktree's frontend dev server (NODE_OPTIONS=--import, written by
// `devstack signin`). A page load on the worktree's named host that arrives without an
// `authn` cookie, or with one the API no longer accepts, gets one holding the dev
// account's token, so every named host starts signed in. A numbered host recycles
// across worktrees, so a page can still carry a previous owner's cookie; that is the
// "no longer accepted" case, not just a missing one. Loopback requests only;
// `?devstack-signin=off` stops it for that host.
import http from 'node:http'
import { readFileSync, statSync } from 'node:fs'

const file = process.env.DEVSTACK_AUTHN_FILE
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

const wanted = (req, host) => {
  if (req.method !== 'GET' || req.headers.host !== host) return null
  if (!LOOPBACK.has(req.socket.remoteAddress)) return null
  if (!(req.headers.accept ?? '').includes('text/html')) return null
  const switchTo = new URL(req.url, 'http://x').searchParams.get('devstack-signin')
  const jar = cookies(req)
  return {
    switchTo,
    off: switchTo !== 'on' && jar[OFF] === 'off',
    existing: jar.authn ? decodeURIComponent(jar.authn) : null
  }
}

if (file && base && api) {
  const host = new URL(base).host
  const emit = http.Server.prototype.emit
  http.Server.prototype.emit = function (event, req, res) {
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
