// Rehearsal check for the laptop demo: `pnpm demo:check` while `pnpm demo` runs (docs/DEMO.md).
// Plays three phones on the Wi-Fi address: one browses and opens the scorer console, one broadcasts a
// (fake) camera from the Studio over https, one watches the video. The test channel is deleted after.
// Uses the installed Chrome (or set PW_CHANNEL=chromium after `pnpm exec playwright install chromium`).
import { chromium } from '@playwright/test'
import { networkInterfaces } from 'node:os'

const IP = process.argv[2] ?? process.env.DEMO_HOST ?? Object.values(networkInterfaces()).flat()
  .find((a) => a?.family === 'IPv4' && !a.internal && /^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(a.address))?.address
const HTTP = `http://${IP}:3000`
const HTTPS = `https://${IP}:3443`
console.log(`Checking the demo at ${HTTP} and ${HTTPS}`)
const phone = { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true, ignoreHTTPSErrors: true }
const ok = (m) => console.log('ok  ', m)
const browser = await chromium.launch({
  channel: process.env.PW_CHANNEL ?? 'chrome',
  args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'],
})
const errors = []
async function signIn(p, base, who) {
  await p.goto(`${base}/login`)
  await p.getByLabel('Email').fill(`${who}@arenahub.dev`)
  await p.getByLabel('Password', { exact: true }).fill('arena123')
  await p.getByRole('button', { name: /^sign in$/i }).click()
  await p.waitForURL(/\/tournaments$/)
}
let slug, token
try {
  // 1. A phone on the Wi-Fi: browse, then the scorer's list and console (not started).
  const sc = await browser.newContext({ ...phone, permissions: [] })
  const s = await sc.newPage()
  s.on('pageerror', (e) => errors.push(e.message))
  const t0 = Date.now()
  await s.goto(`${HTTP}/tournaments/1?tab=fixtures`)
  await s.getByText('Matchday 1').waitFor()
  ok(`fixtures load on a phone over Wi-Fi (${Date.now() - t0} ms)`)
  await signIn(s, HTTP, 'scorer')
  await s.goto(`${HTTP}/scorer`)
  await s.getByRole('link', { name: 'Score live' }).first().click()
  await s.getByRole('button', { name: 'Start match' }).waitFor()
  await s.getByText(/Live sync|Connected/).first().waitFor()
  ok('scorer console opens with live sync (http)')

  // 2. The organizer's phone broadcasts its camera from the Studio over https.
  const oc = await browser.newContext({ ...phone, permissions: ['camera', 'microphone'] })
  const o = await oc.newPage()
  o.on('pageerror', (e) => errors.push(e.message))
  await signIn(o, HTTPS, 'organizer')
  token = await o.evaluate(() => localStorage.getItem('arenahub.token'))
  await o.goto(`${HTTPS}/live/new`)
  await o.getByLabel('Title').fill('Demo probe (delete me)')
  await o.getByRole('button', { name: /create channel/i }).click()
  await o.waitForURL(/\/studio\//)
  slug = new URL(o.url()).pathname.split('/').pop()
  await o.getByRole('button', { name: /This browser/ }).click()
  await o.getByRole('button', { name: /^Camera$/ }).click()
  await o.getByRole('button', { name: /Go live/ }).click()
  await o.getByText(/On air/i).first().waitFor({ timeout: 20000 })
  ok('phone camera goes live from the Studio over https (WebRTC to MediaMTX)')

  // 3. Another phone watches it over plain http.
  const vc = await browser.newContext(phone)
  const v = await vc.newPage()
  v.on('pageerror', (e) => errors.push(e.message))
  await v.goto(`${HTTP}/live/${slug}`)
  await v.waitForFunction(() => { const el = document.querySelector('video'); return el && el.currentTime > 1 }, null, { timeout: 25000 })
  ok('a viewer on the Wi-Fi sees the video playing')
} catch (e) {
  console.log('FAIL', e.message.split('\n')[0])
  process.exitCode = 1
} finally {
  if (!process.exitCode) console.log('\nall checks passed: phones can browse, score, broadcast and watch')
  if (slug && token) {
    const h = { Authorization: `Bearer ${token}` }
    await fetch(`http://127.0.0.1:8000/api/v1/channels/${slug}/stop`, { method: 'POST', headers: h }).catch(() => {})
    const r = await fetch(`http://127.0.0.1:8000/api/v1/channels/${slug}`, { method: 'DELETE', headers: h })
    console.log('cleanup: channel deleted', r.status)
  }
  console.log('page errors:', errors.length ? errors : 'none')
  await browser.close()
}
