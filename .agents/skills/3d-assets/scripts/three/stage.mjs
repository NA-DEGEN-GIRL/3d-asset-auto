// Shows pieces of a Three.js game in an installed Chrome, Edge or Chromium without a window, on the processor.
// node stage.mjs SPEC OUT BROWSER THREE  (stage.py finds the last two and applies the host's resource policy)
import { spawn } from 'node:child_process'
import { randomUUID } from 'node:crypto'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { tmpdir } from 'node:os'
import { basename, dirname, extname, isAbsolute, join, relative, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = dirname(fileURLToPath(import.meta.url)), SECONDS = 240
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.wasm': 'application/wasm', '.glb': 'model/gltf-binary', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp' }
const [specFile, out, browser, three] = process.argv.slice(2)
const fail = text => { throw new Error(text) }

const given = JSON.parse(readFileSync(specFile, 'utf8').replace(/^\uFEFF/, ''))
const unknown = Object.keys(given).filter(key => !['project', 'materials', 'pieces', 'views', 'size', 'light', 'look', 'glb'].includes(key))
if (unknown.length) fail(`Unknown in the spec: ${unknown.join(', ')}`)
const project = realpathSync(resolve(dirname(specFile), given.project ?? '.')), token = randomUUID(), listed = []
const inside = path => { const way = relative(project, path); return way && !way.startsWith('..') && !isAbsolute(way) }
const file = value => { const path = resolve(project, value); if (!existsSync(path) || !statSync(path).isFile()) fail(`Not a file: ${path}`); listed.push(path); return `./file/${listed.length - 1}/${encodeURIComponent(basename(path))}` }
// Modules keep their place in the project, because they import their neighbours.
const module = value => { const path = resolve(project, value); if (!existsSync(path)) fail(`Not a file: ${path}`); if (!inside(realpathSync(path))) fail(`A module must lie inside the project ${project}: ${path}`); return './project/' + relative(project, path).split(/[\\/]/).map(encodeURIComponent).join('/') }

const names = new Set(), pieces = (given.pieces ?? fail('The spec needs pieces')).map(piece => {
  if (!/^[A-Za-z][\w-]*$/.test(piece.name ?? '') || names.has(piece.name)) fail(`Every piece needs a name of its own, made of letters, digits, _ and -: ${piece.name}`)
  names.add(piece.name)
  if (!piece.glb === !piece.module) fail(`${piece.name}: give either glb or module`)
  return { name: piece.name, places: piece.places ?? [[0, 0, 0]], ...(piece.glb ? { glb: file(piece.glb), height: piece.height } : { module: module(piece.module), export: piece.export ?? piece.name, params: piece.params ?? {} }) }
})
const materials = Object.fromEntries(Object.entries(given.materials ?? {}).map(([name, { files = {}, ...plain }]) => [name, { ...plain, files: Object.fromEntries(Object.entries(files).map(([slot, path]) => [slot, file(path)])) }]))
const spec = { pieces, materials, views: given.views ?? {}, size: given.size ?? [1280, 720], light: given.light ?? {}, glb: given.glb,
  look: given.look && { url: module(given.look.module), export: given.look.export ?? 'look' } }

const files = new Map(), server = createServer(async (request, response) => {
  const parts = decodeURIComponent(new URL(request.url, 'http://stage').pathname).split('/').slice(1), [key, area, ...rest] = parts
  let path = null
  if (request.method === 'PUT') {
    if (key !== token || area !== 'out' || rest.length !== 1 || !/^[\w-]+\.(png|glb)$/.test(rest[0])) { response.writeHead(403).end(); return }
    const data = []
    for await (const part of request) data.push(part)
    files.set(rest[0], Buffer.concat(data))
    response.writeHead(204).end()
    return
  }
  if (key === token) {
    if (rest.length === 0) path = ['stage.html', 'stage-page.js'].includes(area) ? join(HERE, area) : null
    else if (area === 'file') path = listed[+rest[0]] ?? null
    else if (area === 'three' || area === 'project') {
      const root = area === 'three' ? realpathSync(three) : project, wanted = resolve(root, ...rest), way = relative(root, wanted)
      if (way && !way.startsWith('..') && !isAbsolute(way)) path = wanted
      // The kit stays with the skill until the game builds pieces while it runs and keeps its own copy.
      if (path && !existsSync(path) && basename(path) === 'three-kit.js') path = join(HERE, 'three-kit.js')
    }
  }
  if (!path || !existsSync(path) || !statSync(path).isFile()) { response.writeHead(404).end(); return }
  response.writeHead(200, { 'Content-Type': TYPES[extname(path).toLowerCase()] ?? 'application/octet-stream', 'Cache-Control': 'no-store' }).end(readFileSync(path))
})
await new Promise(done => server.listen(0, '127.0.0.1', done))

const profile = mkdtempSync(join(tmpdir(), 'asset-stage-')), wait = ms => new Promise(done => setTimeout(done, ms)), problems = []
const chrome = spawn(browser, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`, '--use-angle=swiftshader', '--enable-unsafe-swiftshader',
  '--disable-dev-shm-usage', '--no-first-run', '--no-default-browser-check', '--disable-extensions', '--disable-background-networking', 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] })
let said = '', ended = false
chrome.stderr.on('data', text => { said = (said + text).slice(-2000) })
const gone = new Promise(done => { chrome.on('exit', () => { ended = true; done() }); chrome.on('error', error => { said += error.message; ended = true; done() }) })
let failed = null, late
try {
  const port = await (async () => {
    for (let i = 0; i < 300 && !ended; i++) { try { const text = readFileSync(join(profile, 'DevToolsActivePort'), 'utf8'); if (text.includes('\n')) return text.split('\n')[0] } catch { /* not written yet */ } await wait(100) }
    fail(`The browser did not start: ${said.trim().split('\n').slice(-3).join(' ')}`)
  })()
  const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(target => target.type === 'page')
  const socket = new WebSocket(page.webSocketDebuggerUrl), open = new Map()
  await new Promise((done, bad) => { socket.onopen = done; socket.onerror = () => bad(new Error('No connection to the browser')) })
  let number = 0
  const call = (method, params = {}) => new Promise((done, bad) => { open.set(++number, [done, bad]); socket.send(JSON.stringify({ id: number, method, params })) })
  let overtime = false
  socket.onclose = () => { for (const [, bad] of open.values()) bad(new Error(overtime ? `The stage took longer than ${SECONDS} seconds; show fewer pieces, views or pixels at a time` : ended ? `The browser ended: ${said.trim().split('\n').slice(-3).join(' ')}` : 'The connection to the browser was lost')) }
  socket.onmessage = ({ data }) => {
    const message = JSON.parse(data)
    if (message.id) { const [done, bad] = open.get(message.id); open.delete(message.id); message.error ? bad(new Error(message.error.message)) : done(message.result) }
    else if (message.method === 'Runtime.exceptionThrown') problems.push(message.params.exceptionDetails.exception?.description?.split('\n')[0] ?? message.params.exceptionDetails.text)
    else if (message.method === 'Runtime.consoleAPICalled' && ['error', 'warning'].includes(message.params.type)) problems.push(message.params.args.map(a => a.value ?? a.description).join(' ').slice(0, 300))
    else if (message.method === 'Network.responseReceived' && message.params.response.status >= 400 && !message.params.response.url.endsWith('/favicon.ico')) problems.push(`${message.params.response.status} ${decodeURIComponent(message.params.response.url).split(token)[1]}`)
  }
  late = setTimeout(() => { overtime = true; socket.close() }, SECONDS * 1000)
  // Without the limit every stored file comes back inside a message, and Node drops the connection at a large one.
  await Promise.all([call('Runtime.enable'), call('Page.enable'), call('Network.enable', { maxPostDataSize: 1 })])
  await call('Page.navigate', { url: `http://127.0.0.1:${server.address().port}/${token}/stage.html` })
  const ask = async expression => { const { result, exceptionDetails } = await call('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true }); if (exceptionDetails) fail(exceptionDetails.exception?.description ?? exceptionDetails.text); return result.value }
  for (let i = 0; !(await ask('window.stageReady === true')); i++) { if (i > 300) fail(`The page did not load: ${problems.join('; ')}`); await wait(100) }
  const report = await ask(`stage(${JSON.stringify(spec)})`)
  mkdirSync(out, { recursive: true })
  try { for (const name of JSON.parse(readFileSync(join(out, 'report.json'), 'utf8')).files) rmSync(join(out, basename(name)), { force: true }) } catch { /* the first run here */ }
  for (const [name, data] of files) writeFileSync(join(out, name), data)
  // One set of numbers proves little: lengths and counts that were written down twice only fail with others.
  for (const key of new Set(given.pieces.filter(p => p.module).map(p => `${p.module} ${p.export ?? p.name}`))) {
    const tried = new Set(given.pieces.filter(p => p.module && `${p.module} ${p.export ?? p.name}` === key).map(p => JSON.stringify(p.params ?? {})))
    if (tried.size < 2) (report.notes ??= []).push(`${key}: shown with one set of parameters only; show a second one as well`)
  }
  report.errors.push(...new Set(problems))
  report.files = [...files.keys()]
  report.renderer = 'WebGL on the processor; times and frame rates of a player\'s computer are not measured'
  report.visual_review = 'pending: look at every picture'
  writeFileSync(join(out, 'report.json'), JSON.stringify(report, null, 2) + '\n')
  console.log(JSON.stringify(report, null, 1))
  if (report.errors.length) process.exitCode = 1
  try { await call('Browser.close') } catch { /* it closes the connection while it answers */ }
} catch (error) { failed = error } finally {
  clearTimeout(late)
  if (!ended) { await Promise.race([gone, wait(5000)]); if (!ended) { chrome.kill(); await Promise.race([gone, wait(5000)]) } }
  server.close()
  server.closeAllConnections()
  for (let i = 0; i < 20; i++) { try { rmSync(profile, { recursive: true, force: true }); break } catch { await wait(200) } }
}
if (failed) { console.error(`FAILED ${failed.message}`); process.exitCode = 1 }
