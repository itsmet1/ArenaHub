// Starts the ArenaHub API for the browser tests on a throwaway SQLite database with fresh demo data.
// Used by playwright.config.ts (webServer). Works on macOS/Linux (.venv/bin) and Windows (.venv\Scripts).
import { spawn, spawnSync } from 'node:child_process'
import { createServer } from 'node:http'
import { existsSync, rmSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const backend = join(dirname(fileURLToPath(import.meta.url)), '..', 'backend')
const python = [join(backend, '.venv', 'bin', 'python'), join(backend, '.venv', 'Scripts', 'python.exe')].find(existsSync)
  ?? process.env.PYTHON
  ?? 'python3'
const db = join(backend, 'e2e.db') // *.db is git-ignored
const outbox = join(backend, 'e2e-outbox.txt') // emails the API "sends" during the run
const port = process.env.E2E_API_PORT ?? '8010'
const aiPort = '8011'
const env = {
  ...process.env,
  ARENAHUB_DATABASE_URL: `sqlite:///${db}`,
  ARENAHUB_ENV: 'development',
  ARENAHUB_MAIL_OUTBOX: outbox,
  ARENAHUB_APP_BASE_URL: 'http://localhost:3100',
  // Never touch a developer's running MediaMTX: the test API would push its throwaway channels into
  // it. Port 9 (discard) has nothing listening, so the API simply sees the media server as down.
  ARENAHUB_MEDIAMTX_API_URL: 'http://127.0.0.1:9',
  ARENAHUB_MEDIAMTX_PLAYBACK_URL: 'http://127.0.0.1:9',
  ARENAHUB_AI_ENABLED: 'true',
  ARENAHUB_OLLAMA_BASE_URL: `http://127.0.0.1:${aiPort}`,
}

rmSync(db, { force: true })
rmSync(outbox, { force: true })
const seed = spawnSync(python, ['-m', 'app.seed'], { cwd: backend, env, stdio: 'inherit' })
if (seed.status !== 0) process.exit(seed.status ?? 1)

// Stands in for Ollama: answers with the leader of the table it was sent, so the tests can tell that
// the right data reached the model. A question containing "fail" gets an error.
createServer((req, res) => {
  let body = ''
  req.on('data', (chunk) => (body += chunk))
  req.on('end', () => {
    const { model, messages } = JSON.parse(body)
    const [context, question] = messages.at(-1).content.split('User question:')
    if (question?.includes('fail')) return res.writeHead(500).end()
    const data = JSON.parse(context.slice(context.indexOf('{')))
    const leader = data.tournament?.table?.items[0]?.team ?? 'nobody'
    res.setHeader('content-type', 'application/json')
    res.end(JSON.stringify({ model, message: { role: 'assistant', content: `Leader: ${leader}. Public: ${data.public_tournaments?.total}.` } }))
  })
}).listen(Number(aiPort), '127.0.0.1')

const api = spawn(python, ['-m', 'uvicorn', 'app.main:app', '--port', port], { cwd: backend, env, stdio: 'inherit' })
for (const sig of ['SIGINT', 'SIGTERM']) process.on(sig, () => api.kill(sig))
api.on('exit', (code) => process.exit(code ?? 0))
