// The presentation setup in one command: `pnpm demo` (add `--reset` to reload the demo data first).
//
// Starts on this laptop, for phones on the same Wi-Fi:
//   - the API (backend/.venv, the database in backend/.env, else SQLite);
//   - MediaMTX (media/mediamtx), if the binary is there;
//   - the built web app twice: http://<ip>:3000 for everyone, and https://<ip>:3443 (self-signed)
//     for broadcasting with a phone's camera, which browsers only allow over https.
// It then prints the addresses with a QR code. Ctrl+C stops everything.
// Works on macOS, Linux and Windows. See docs/DEMO.md.
import { spawn, spawnSync } from 'node:child_process'
import { existsSync } from 'node:fs'
import { createConnection } from 'node:net'
import { networkInterfaces } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import QRCode from 'qrcode'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const backend = join(root, 'backend')
const media = join(root, 'media')
const args = new Set(process.argv.slice(2))
const win = process.platform === 'win32'

const python = [join(backend, '.venv', 'bin', 'python'), join(backend, '.venv', 'Scripts', 'python.exe')].find(existsSync)
const mediamtx = [join(media, 'mediamtx'), join(media, 'mediamtx.exe')].find(existsSync)
const vite = join(root, 'node_modules', 'vite', 'bin', 'vite.js')

const color = (n) => (s) => (process.stdout.isTTY ? `\x1b[${n}m${s}\x1b[0m` : s)
const [bold, dim, red, green, cyan] = [1, 2, 31, 32, 36].map(color)
const fail = (msg) => {
  console.error(red(`\n✗ ${msg}\n`))
  process.exit(1)
}

/** The address phones use: the first private IPv4 of a real network interface. */
function lanAddress() {
  const candidates = Object.entries(networkInterfaces())
    .flatMap(([name, list]) => (list ?? []).map((a) => ({ name, ...a })))
    .filter((a) => a.family === 'IPv4' && !a.internal)
    .filter((a) => /^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(a.address))
    // Wi-Fi and Ethernet before VPNs, Docker and virtual machines.
    .sort((a, b) => Number(/^(utun|docker|br-|veth|vmnet|vbox|bridge)/i.test(a.name)) - Number(/^(utun|docker|br-|veth|vmnet|vbox|bridge)/i.test(b.name)))
  return process.env.DEMO_HOST ?? candidates[0]?.address
}

const portInUse = (port) =>
  new Promise((resolve) => {
    const s = createConnection({ port, host: '127.0.0.1' })
    s.once('connect', () => (s.destroy(), resolve(true)))
    s.once('error', () => resolve(false))
  })

async function waitFor(url, what, seconds = 60) {
  for (let i = 0; i < seconds * 2; i++) {
    try {
      const r = await fetch(url, { signal: AbortSignal.timeout(2000) })
      if (r.ok) return r
    } catch {}
    await new Promise((r) => setTimeout(r, 500))
  }
  fail(`${what} didn't start within ${seconds} s (see its log lines above)`)
}

// ---------- checks ----------
if (!python) fail('No Python virtualenv in backend/.venv. Set it up first (README.md, "Run it locally").')
if (!existsSync(vite)) fail('Frontend packages are missing: run `pnpm install` first.')
const host = lanAddress()
if (!host) fail('No Wi-Fi or Ethernet address found. Connect to the network the phones will use (a phone hotspot works).')

const ports = { 8000: 'API', 3000: 'web app (http)', 3443: 'web app (https)', ...(mediamtx ? { 8889: 'MediaMTX', 1935: 'MediaMTX RTMP' } : {}) }
const busy = []
for (const [port, what] of Object.entries(ports)) if (await portInUse(Number(port))) busy.push(`${port} (${what})`)
if (busy.length) fail(`Already in use: ${busy.join(', ')}. Stop whatever is running there (an earlier pnpm dev / demo?) and try again.`)

// ---------- prepare ----------
const env = {
  ...process.env,
  // Links in emails (password reset) and QR codes should open on the phones too.
  ARENAHUB_APP_BASE_URL: process.env.ARENAHUB_APP_BASE_URL ?? `http://${host}:3000`,
}

if (args.has('--reset')) {
  console.log(bold('\n▸ Reloading the demo data (this deletes everything in the database)'))
  const seed = spawnSync(python, ['-m', 'app.seed'], { cwd: backend, env, stdio: 'inherit' })
  if (seed.status !== 0) fail('Seeding failed (see above). Is the database in backend/.env running?')
}

if (!args.has('--no-build')) {
  console.log(bold('\n▸ Building the web app (once; phones load the built app much faster)'))
  const build = spawnSync(process.execPath, [vite, 'build', '--logLevel', 'error'], { cwd: root, stdio: 'inherit' })
  if (build.status !== 0) fail('The build failed (see above).')
}

// ---------- start ----------
const children = []
function start(name, paint, cmd, argv, opts) {
  const child = spawn(cmd, argv, { ...opts, env, stdio: ['ignore', 'pipe', 'pipe'], windowsHide: true })
  const tag = paint(name.padEnd(5))
  for (const stream of [child.stdout, child.stderr]) {
    let buf = ''
    stream.on('data', (chunk) => {
      buf += chunk
      const lines = buf.split(/\r?\n/)
      buf = lines.pop()
      for (const line of lines) if (line.trim()) console.log(`${tag} ${dim(line)}`)
    })
  }
  child.on('exit', (code, signal) => {
    if (!stopping) {
      console.error(red(`\n✗ ${name} stopped (${signal ?? `exit ${code}`}). Stopping the rest.`))
      stop(1)
    }
  })
  children.push(child)
  return child
}

let stopping = false
function stop(code = 0) {
  if (stopping) return
  stopping = true
  console.log(dim('\nStopping…'))
  for (const c of children) if (c.exitCode === null) (win ? spawnSync('taskkill', ['/pid', String(c.pid), '/t', '/f']) : c.kill('SIGINT'))
  setTimeout(() => process.exit(code), 1500).unref()
}
process.on('SIGINT', () => stop(0))
process.on('SIGTERM', () => stop(0))

console.log(bold('\n▸ Starting'))
start('api', cyan, python, ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000', '--timeout-keep-alive', '30'], { cwd: backend })
if (mediamtx) start('media', green, mediamtx, ['mediamtx.yml'], { cwd: media })
else console.log(red('  No MediaMTX binary in media/: everything works except video (backend/README.md §2).'))
start('web', bold, process.execPath, [vite, 'preview', '--host', '0.0.0.0', '--port', '3000', '--strictPort'], { cwd: root })
start('https', bold, process.execPath, [vite, 'preview', '--mode', 'https', '--host', '0.0.0.0', '--port', '3443', '--strictPort'], { cwd: root })

const health = await (await waitFor('http://127.0.0.1:8000/api/v1/health', 'The API')).json()
await waitFor('http://127.0.0.1:3000/', 'The web app')

// ---------- tell the presenter ----------
const site = `http://${host}:3000`
const qr = await QRCode.toString(site, { type: 'terminal', small: true })
console.log(`
${bold('ArenaHub demo is running')} ${dim(`(version ${health.version}, media server ${health.media_server})`)}

  ${bold('This laptop')}        http://localhost:3000
  ${bold('Phones, same Wi-Fi')} ${cyan(site)}   ← scan:
${qr}
  ${bold('Phone camera')}       ${cyan(`https://${host}:3443`)}  (the Studio; accept the certificate warning once)
  ${bold('OBS / Larix')}        rtmp://${host}:1935/live  (each channel's Studio shows its key)

  Accounts (password ${bold('arena123')}): organizer@ · scorer@ · viewer@ · admin@ · cs@ … ${dim('@arenahub.dev')}
  ${dim('Phones can\'t connect? Allow incoming connections when the firewall asks, and use a phone hotspot')}
  ${dim('if the campus Wi-Fi keeps devices apart. Ctrl+C stops everything.')}
`)
