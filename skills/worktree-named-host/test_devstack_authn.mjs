// The tab title prefix and notch devstack-authn.mjs adds to pages on a worktree's named host.
// Standalone: `node --test test_devstack_authn.mjs`. Sign-in needs a live API and
// isn't covered here; an unreachable one leaves the page signed out.
import assert from 'node:assert/strict'
import http from 'node:http'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { after, before, test } from 'node:test'
import vm from 'node:vm'

const HOST = '4.localhost:8203'
const PAGE = '<!DOCTYPE html><html><head><meta charset="utf-8"></head><body>é</body></html>'

process.env.DEVSTACK_AUTHN_FILE = '/nonexistent/token.json'
process.env.DEVSTACK_HOST_LABEL = 'ENG-12550'
process.env.NUXT_PUBLIC_BASE_URL = `http://${HOST}`
process.env.NUXT_PUBLIC_API_ORIGIN = 'http://127.0.0.1:1'
await import('./devstack-authn.mjs')

// `nuxt dev` answers in two hops: the port pipes from an inner server on a unix
// socket, and only the inner one holds a page whole, with its headers still unsent.
const socketPath = join(tmpdir(), `devstack-authn-${process.pid}.sock`)
const inner = http.createServer((req, res) => {
  const { pathname } = new URL(req.url, 'http://x')
  const type = pathname === '/data' ? 'application/json' : 'text/html;charset=utf-8'
  const headers = { 'content-type': type }
  if (pathname === '/sized') headers['content-length'] = Buffer.byteLength(PAGE)
  if (pathname === '/sent') res.writeHead(200, headers)
  else for (const [k, v] of Object.entries(headers)) res.setHeader(k, v)
  res.end(pathname === '/buffer' ? Buffer.from(PAGE) : PAGE)
})
const server = http.createServer((req, res) => {
  const { method, headers, url: path } = req
  req.pipe(
    http.request({ socketPath, method, path, headers }, (page) => {
      res.writeHead(page.statusCode, page.headers)
      page.pipe(res)
    })
  )
})
before(async () => {
  await new Promise((done) => inner.listen(socketPath, done))
  await new Promise((done) => server.listen(0, '127.0.0.1', done))
})
after(() => {
  server.close()
  inner.close()
})

const get = (path, headers = {}) =>
  new Promise((resolve, reject) => {
    http
      .get(
        {
          host: '127.0.0.1',
          port: server.address().port,
          path,
          headers: { host: HOST, accept: 'text/html', ...headers }
        },
        async (res) => {
          const chunks = []
          for await (const c of res) chunks.push(c)
          const raw = Buffer.concat(chunks)
          resolve({ body: raw.toString(), size: raw.length, headers: res.headers })
        }
      )
      .on('error', reject)
  })

const scriptIn = (body) => body.match(/<head><script>(.*?)<\/script>/s)?.[1]

for (const path of ['/', '/buffer', '/sized', '/?devstack-signin=off'])
  test(`a page load carries the label script: ${path}`, async () => {
    const { body, size, headers } = await get(path)
    assert.match(scriptIn(body) ?? '', /ENG-12550/)
    assert.equal(body.replace(/<script>.*?<\/script>/s, ''), PAGE)
    assert.equal(Number(headers['content-length']), size)
  })

test('anything else passes through unchanged', async () => {
  assert.equal((await get('/data')).body, PAGE)
  assert.equal((await get('/sent')).body, PAGE)
  assert.equal((await get('/', { host: 'other.localhost' })).body, PAGE)
  assert.equal((await get('/', { accept: '*/*' })).body, PAGE)
})

// A document whose title trims and collapses space on read, and tells the observer
// about every write, as a browser does. `html` holds what the script adds to the page.
const tab = (script, { webdriver = false, framed = false } = {}) => {
  let raw = ''
  let notify
  let writes = 0
  const html = []
  const element = () => ({
    style: {},
    attributes: {},
    setAttribute(name, value) {
      this.attributes[name] = value
    },
    attachShadow({ mode }) {
      this.shadow = { mode, text: '', append: (text) => (this.shadow.text += text) }
      return this.shadow
    }
  })
  const document = {
    head: {},
    documentElement: { append: (el) => html.push(el) },
    createElement: element,
    get title() {
      return raw.replace(/\s+/g, ' ').trim()
    },
    set title(value) {
      if (++writes > 50) throw new Error('title loop')
      raw = value
      notify?.()
    }
  }
  class MutationObserver {
    constructor(callback) {
      notify = callback
    }
    observe() {}
  }
  const page = {
    document,
    MutationObserver,
    navigator: { webdriver },
    addEventListener: (event, run) => event === 'DOMContentLoaded' && run()
  }
  page.window = page
  page.top = framed ? {} : page
  vm.runInNewContext(script, page)
  return { document, html }
}

test('the label stays in front of every title the app sets, once', async () => {
  const { document } = tab(scriptIn((await get('/')).body))
  assert.equal(document.title, 'ENG-12550')
  for (const [set, shown] of [
    ['Projects | Speckle', 'ENG-12550 · Projects | Speckle'],
    ['Models | Speckle', 'ENG-12550 · Models | Speckle'],
    ['ENG-12550 clash', 'ENG-12550 · ENG-12550 clash'],
    ['ENG-12550 · Models | Speckle', 'ENG-12550 · Models | Speckle'],
    ['', 'ENG-12550']
  ]) {
    document.title = set
    assert.equal(document.title, shown)
  }
})

test('the notch shows the label once, where the app and its tests do not look', async () => {
  const { html } = tab(scriptIn((await get('/')).body))
  assert.equal(html.length, 1)
  const [notch] = html
  assert.equal(notch.shadow.text, 'ENG-12550')
  assert.equal(notch.shadow.mode, 'closed')
  assert.equal(notch.attributes['aria-hidden'], 'true')
  assert.match(notch.style.cssText, /position: fixed/)
  assert.match(notch.style.cssText, /pointer-events: none/)
})

test('no notch in a frame or a browser a script launched; the title still has the label', async () => {
  const script = scriptIn((await get('/')).body)
  for (const where of [{ framed: true }, { webdriver: true }]) {
    const { document, html } = tab(script, where)
    assert.equal(html.length, 0)
    assert.equal(document.title, 'ENG-12550')
  }
})
