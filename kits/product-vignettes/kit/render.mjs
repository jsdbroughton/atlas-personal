// Deterministic clip renderer: seeks a page frame by frame and encodes with ffmpeg.
// Every run owns its port, Chrome profiles and output dir, so clips can render in parallel.
import { createServer } from 'node:http'
import { readFile, mkdir, rm, stat } from 'node:fs/promises'
import { execFileSync, spawnSync } from 'node:child_process'
import path from 'node:path'
import os from 'node:os'
import puppeteer from 'puppeteer-core'

const ROOT = path.resolve(import.meta.dirname, '..')
const arg = (k, d) => { const i = process.argv.indexOf('--' + k); return i > 0 ? process.argv[i + 1] : d }
const has = k => process.argv.includes('--' + k)
const clip = process.argv[2]
const W = +arg('w', 1040), H = +arg('h', 840), DSF = +arg('dsf', 2), FPS = +arg('fps', 60)
const WORKERS = +arg('workers', 6)
const OUT = path.join(ROOT, '_out', clip)
const TMP = path.join(os.tmpdir(), `clip-${clip}-${process.pid}`)
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.svg': 'image/svg+xml', '.png': 'image/png', '.webp': 'image/webp', '.woff2': 'font/woff2', '.json': 'application/json', '.css': 'text/css' }

const server = createServer(async (req, res) => {
  const p = path.join(ROOT, decodeURIComponent(req.url.split('?')[0]))
  const body = await readFile(p).catch(() => null)
  if (!body) { res.writeHead(404); return res.end() }
  res.writeHead(200, { 'content-type': MIME[path.extname(p)] || 'application/octet-stream' }); res.end(body)
})
await new Promise(r => server.listen(0, '127.0.0.1', r))
const url = `http://127.0.0.1:${server.address().port}/${clip}/clip.html`

const launch = i => puppeteer.launch({
  executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  headless: 'new', userDataDir: path.join(TMP, 'p' + i),
  args: ['--hide-scrollbars', '--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--force-color-profile=srgb'],
  defaultViewport: { width: W, height: H, deviceScaleFactor: DSF }
})
async function open(i) {
  const browser = await launch(i)
  const page = await browser.newPage()
  page.on('pageerror', e => console.error('pageerror', e.message))
  page.on('console', m => { if (m.type() === 'error') console.error('console', m.text(), m.location()?.url || '') })
  await page.goto(url, { waitUntil: 'load' })
  await page.waitForFunction('window.clip && window.clip.ready === true', { timeout: 60000 })
  return { browser, page }
}
const shot = async (page, t, file) => {
  await page.evaluate(x => window.clip.seek(x), t)
  await page.screenshot({ path: file, type: 'png', clip: { x: 0, y: 0, width: W, height: H } })
}
const ffmpeg = process.env.FFMPEG || execFileSync('uvx', ['--from', 'imageio-ffmpeg', 'python', '-c', 'import imageio_ffmpeg as i;print(i.get_ffmpeg_exe())']).toString().trim()

await mkdir(OUT, { recursive: true })
const stills = arg('stills')
if (stills) {
  const ts = stills.split(',').map(Number), { browser, page } = await open(0), dir = path.join(OUT, 'stills')
  await rm(dir, { recursive: true, force: true }); await mkdir(dir)
  for (let i = 0; i < ts.length; i++) await shot(page, ts[i], path.join(dir, `s${String(i).padStart(3, '0')}.png`))
  await browser.close()
  const cols = +arg('cols', 3)
  spawnSync(ffmpeg, ['-y', '-loglevel', 'error', '-framerate', '1', '-i', path.join(dir, 's%03d.png'), '-vf', `scale=${Math.round(W * +arg('sheet', 0.5))}:-1,tile=${cols}x${Math.ceil(ts.length / cols)}:padding=6:color=0x333333`, '-frames:v', '1', path.join(OUT, 'sheet.png')], { stdio: 'inherit' })
  console.log(path.join(OUT, 'sheet.png'))
} else {
  const first = await open(0)
  const dur = await first.page.evaluate(() => window.clip.duration)
  const total = Math.round(dur * FPS)
  const frames = path.join(TMP, 'frames'); await mkdir(frames, { recursive: true })
  const pool = [first]
  for (let i = 1; i < WORKERS; i++) pool.push(await open(i))
  let next = 0, done = 0; const t0 = Date.now()
  await Promise.all(pool.map(async ({ page }) => {
    while (next < total) {
      const n = next++
      await shot(page, n / FPS, path.join(frames, `f${String(n).padStart(5, '0')}.png`))
      if (++done % 120 === 0) console.log(`${clip} ${done}/${total} ${(done / ((Date.now() - t0) / 1000)).toFixed(1)} fps`)
    }
  }))
  await Promise.all(pool.map(p => p.browser.close()))
  const mp4 = path.join(ROOT, `${clip}.mp4`)
  spawnSync(ffmpeg, ['-y', '-loglevel', 'error', '-framerate', String(FPS), '-i', path.join(frames, 'f%05d.png'), '-c:v', 'libx264', '-preset', 'slow', '-crf', arg('crf', '16'), '-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-vf', 'scale=out_color_matrix=bt709', '-movflags', '+faststart', '-an', mp4], { stdio: 'inherit' })
  console.log(mp4, ((await stat(mp4)).size / 1e6).toFixed(1) + ' MB')
}
await rm(TMP, { recursive: true, force: true })
server.close()
process.exit(0)
