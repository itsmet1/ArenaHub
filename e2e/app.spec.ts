import { existsSync, readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, request, test, type APIRequestContext, type Page } from '@playwright/test'

// Emails the test API "sends" (see e2e/start-api.mjs: ARENAHUB_MAIL_OUTBOX).
const OUTBOX = fileURLToPath(new URL('../backend/e2e-outbox.txt', import.meta.url))

// End-to-end walk through every role against freshly seeded demo data (see playwright.config.ts).
// Scenarios run in order and share one page: later ones build on earlier ones (e.g. the captain
// registers in the tournament the organizer created).
test.describe.configure({ mode: 'serial' })

let page: Page
const consoleErrors: string[] = []
let newTournamentPath = ''

async function login(email: string) {
  await page.goto('/login')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password', { exact: true }).fill('arena123')
  await page.getByRole('button', { name: /^sign in$/i }).click()
  await page.waitForURL(/\/tournaments$/)
}

async function logout() {
  await page.getByRole('button', { name: 'Log out' }).first().click()
  await expect(page.getByRole('link', { name: 'Log in' }).first()).toBeVisible()
}

test.beforeAll(async ({ browser }) => {
  page = await browser.newPage({ viewport: { width: 1440, height: 1000 } })
  page.on('console', (m) => m.type() === 'error' && consoleErrors.push(m.text()))
  page.on('pageerror', (e) => consoleErrors.push(e.message))
})

test.afterAll(async () => {
  await page.close()
})

test('public visitors can browse tournaments, brackets and tables', async () => {
  await page.goto('/tournaments')
  await expect(page.getByRole('heading', { name: 'Campus Cup' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Valorant Campus Open' })).toBeVisible()

  await page.getByRole('button', { name: 'Live', exact: true }).click()
  await expect(page).toHaveURL(/status=in_progress/)
  await expect(page.getByRole('heading', { name: 'Valorant Campus Open' })).toHaveCount(0)

  await page.goto('/tournaments/2?tab=bracket')
  await expect(page.getByText('Quarter-finals').first()).toBeVisible()
  await expect(page.getByText('Champion').first()).toBeVisible()

  await page.goto('/tournaments/1?tab=fixtures')
  // kick-offs are stored with a UTC offset and shown in the viewer's own time zone
  await expect(page.getByText(/(GMT|UTC)/).first()).toBeVisible()

  await page.goto('/tournaments/1?tab=table')
  await expect(page.locator('tbody tr').first()).toContainText('CS Dept')

  await page.goto('/tournaments/3')
  await expect(page.getByRole('link', { name: /log in to register a team/i })).toBeVisible()
})

test('organizer reviews teams, enters a result and creates a tournament', async () => {
  await login('organizer@arenahub.dev')
  await expect(page.getByRole('link', { name: /new tournament/i })).toBeVisible()

  await page.goto('/tournaments/3?tab=teams')
  const hexa = page.locator('li', { hasText: 'Hexa' }).first()
  await hexa.getByPlaceholder('Optional note to the captain').fill('Welcome!')
  await hexa.getByRole('button', { name: 'Approve' }).click()
  await expect(hexa).toContainText(/approved/i)

  // A spectator in another browser keeps the fixtures open; the result must reach them live
  // (this page has no polling, so only the WebSocket can deliver it).
  const spectator = await page.context().browser()!.newPage()
  spectator.on('console', (m) => m.type() === 'error' && consoleErrors.push(`spectator: ${m.text()}`))
  await spectator.goto('/tournaments/2?tab=fixtures')
  const pending = spectator.locator('li', { hasText: 'Scheduled' })
  await expect(pending.first()).toBeVisible()
  const pendingBefore = await pending.count()

  await page.goto('/tournaments/2?tab=fixtures')
  await page
    .locator('li', { hasText: 'Scheduled' })
    .filter({ has: page.getByRole('button', { name: 'Manage' }) })
    .first()
    .evaluate((el) => el.setAttribute('data-e2e', 'target'))
  const match = page.locator('li[data-e2e="target"]')
  await match.getByRole('button', { name: 'Manage' }).click()
  const increase = match.getByRole('button', { name: /^Increase .* score$/ })
  await increase.first().click()
  await increase.first().click()
  await increase.nth(1).click()
  await match.getByRole('button', { name: 'Confirm result' }).click()
  await expect(match).toContainText('2–1')
  await expect(pending).toHaveCount(pendingBefore - 1, { timeout: 5000 })
  await spectator.close()

  // Put a fixture on a stream: the overlay takes its teams, and the fixture links to the stream.
  await page.goto('/live/new')
  await page.getByLabel('Title').fill('Cup camera one')
  await page.getByRole('button', { name: /create channel/i }).click()
  await page.waitForURL(/\/studio\//)
  const slug = new URL(page.url()).pathname.split('/').pop()!
  const picker = page.getByLabel('Fixture on this stream')
  await expect(picker.locator('option').nth(1)).toBeAttached()
  const fixture = (await picker.locator('option').nth(1).textContent())!
  await picker.selectOption({ index: 1 })
  await expect(page.getByLabel('home team name')).toHaveValue(fixture.split(' vs ')[0])
  await expect(page.getByLabel('home team name')).toHaveAttribute('readonly', '')
  // Phone encoders can scan the connection instead of typing it (hidden until asked: it holds the key).
  await page.getByRole('button', { name: 'OBS / encoder' }).click()
  await page.getByRole('button', { name: 'Show QR for phone' }).click()
  await expect(page.getByAltText(/Larix Broadcaster/)).toHaveAttribute('src', /^data:image\/png/)
  await page.getByRole('button', { name: 'Plain URL' }).click()
  await expect(page.getByAltText('QR code of the RTMP URL')).toHaveAttribute('src', /^data:image\/png/)
  // No media server in this test run: answer the replay list instead of letting it 503.
  await page.route('**/api/v1/channels/*/recordings', (r) => r.fulfill({ json: [] }))
  await page.goto(`/live/${slug}`)
  await page.getByRole('link', { name: fixture.split(' · ')[0] }).click()
  await expect(page).toHaveURL(/tab=fixtures/)
  await expect(page.getByRole('link', { name: 'Stream', exact: true })).toHaveAttribute('href', `/live/${slug}`)

  await page.goto('/tournaments/new')
  await page.getByLabel('Name').fill('Freshers Futsal')
  await page.getByRole('button', { name: 'League' }).click()
  await page.getByLabel('Max teams').fill('6')
  await page.getByLabel('Min squad').fill('1')
  await page.getByRole('button', { name: /create draft/i }).click()
  await page.waitForURL(/\/tournaments\/\d+$/)
  newTournamentPath = new URL(page.url()).pathname
  await expect(page.getByRole('heading', { name: 'Freshers Futsal' })).toBeVisible()
  await page.getByRole('button', { name: 'Open registration' }).click()
  await expect(page.getByRole('button', { name: 'Close registration' })).toBeVisible()

  // Cricket asks for overs per innings and switches the league points to 2 · 1 · 0.
  await page.goto('/tournaments/new')
  await page.getByLabel('Name').fill('Evening T10')
  await page.getByRole('button', { name: 'League' }).click()
  await expect(page.getByLabel('Overs per innings')).toHaveCount(0)
  await page.getByLabel('Sport').selectOption('cricket')
  await expect(page.getByLabel('Win')).toHaveValue('2')
  await expect(page.getByLabel('Tie / no result')).toHaveValue('1')
  await page.getByLabel('Overs per innings').fill('10')
  await page.getByLabel('Min squad').fill('1')
  await page.getByRole('button', { name: /create draft/i }).click()
  await page.waitForURL(/\/tournaments\/\d+$/)
  const facts = page.locator('dl').first()
  await expect(facts.getByText('Overs per innings')).toBeVisible()
  await expect(facts.getByText('2 · 1 · 0')).toBeVisible()

  // Groups + knockout: the groups must fit the team limit.
  await page.goto('/tournaments/new')
  await page.getByLabel('Name').fill('Freshers Futsal')
  await page.getByRole('button', { name: 'Groups' }).click()
  await expect(page.getByLabel('Groups', { exact: true })).toHaveValue('2')
  await expect(page.getByLabel('Go through per group')).toHaveValue('2')
  await expect(page.getByText('Group points')).toBeVisible()
  await page.getByLabel('Groups', { exact: true }).fill('4')
  await page.getByLabel('Min squad').fill('1')
  await page.getByRole('button', { name: /create draft/i }).click()
  await expect(page.getByText(/need room for at least 12 teams/)).toBeVisible()
  await page.getByLabel('Groups', { exact: true }).fill('2')
  await page.getByRole('button', { name: /create draft/i }).click()
  await page.waitForURL(/\/tournaments\/\d+$/)
  await expect(page.getByText(/Groups \+ knockout/).first()).toBeVisible()
  await expect(page.locator('dl').first().getByText('2 · top 2')).toBeVisible()
  await page.goto('/tournaments') // a draft is hidden once signed out: leave it before logging out
  await logout()
})

test('captain builds a reusable team, a player accepts, and the team registers', async () => {
  await login('mech@arenahub.dev')
  await page.goto('/teams/new')
  await page.getByLabel('Team name').fill('Mech Futsal')
  await page.getByLabel('Player 1 username').fill('mech')
  await page.getByRole('button', { name: 'Add player' }).click()
  await page.getByLabel('Player 2 username').fill('eee')
  await page.getByRole('button', { name: /create team/i }).click()
  await expect(page.getByText(/pending invitations/i)).toBeVisible()
  await logout()

  await login('eee@arenahub.dev')
  await page.goto('/notifications')
  await page.getByRole('button', { name: 'Accept' }).first().click()
  await expect(page.getByText(/you accepted/i).first()).toBeVisible()
  await logout()

  await login('mech@arenahub.dev')
  await page.goto(`${newTournamentPath}/register`)
  await page.getByRole('button', { name: /mech futsal/i }).click()
  await page.getByRole('button', { name: /submit for approval/i }).click()
  await page.waitForURL(/tab=teams/)
  await expect(page.getByText('Mech Futsal').first()).toBeVisible()
  await page.goto('/my-teams')
  await expect(page.getByRole('heading', { name: 'Tournament registrations' })).toBeVisible()
  await expect(page.getByText(/pending invitations/i)).toHaveCount(0)
  await logout()
})

test('a viewer who accepts an invitation becomes a player without reloading', async () => {
  await login('mech@arenahub.dev')
  await page.goto('/teams/new')
  await page.getByLabel('Team name').fill('Mech Reserves')
  await page.getByLabel('Player 1 username').fill('viewer')
  await page.getByRole('button', { name: /create team/i }).click()
  await expect(page.getByText(/pending invitations/i)).toBeVisible()
  await logout()

  await login('viewer@arenahub.dev')
  await expect(page.getByRole('link', { name: 'My player page' })).toHaveCount(0)
  await page.goto('/notifications')
  await page.getByRole('button', { name: 'Accept' }).first().click()
  await expect(page.getByText(/you accepted/i).first()).toBeVisible()
  await expect(page.getByRole('link', { name: 'My player page' }).first()).toBeVisible()
  await logout()
})

test('player sees their teams and schedule', async () => {
  await login('demoplayer@arenahub.dev')
  await page.goto('/my-player')
  await expect(page.getByText('Demo Squad').first()).toBeVisible()
  await expect(page.getByText('Campus Cup').first()).toBeVisible()
  await logout()
})

test('sessions renew silently and logging out really ends them', async () => {
  await login('arts@arenahub.dev')
  // the short-lived access token goes bad; the refresh cookie renews it without a sign-in
  await page.evaluate(() => localStorage.setItem('arenahub.token', 'expired-or-garbage'))
  await page.goto('/my-teams')
  await expect(page.getByRole('heading', { name: /my teams/i })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Log out' }).first()).toBeVisible()

  await logout()
  await page.reload()
  await expect(page.getByRole('link', { name: 'Log in' }).first()).toBeVisible()
})

test('a forgotten password can be reset from the emailed link', async () => {
  await page.goto('/login')
  await page.getByRole('link', { name: 'Forgot password?' }).click()
  await expect(page.getByRole('button', { name: /send reset link/i })).toBeVisible() // page loaded on demand
  await page.getByLabel('Email').fill('law@arenahub.dev')
  await page.getByRole('button', { name: /send reset link/i }).click()
  await expect(page.getByText(/reset link is on its way/i)).toBeVisible()

  let link = ''
  await expect
    .poll(() => {
      const mail = existsSync(OUTBOX) ? readFileSync(OUTBOX, 'utf8') : ''
      link = mail.match(/http\S+reset-password\?token=\S+/)?.[0] ?? ''
      return link
    })
    .not.toBe('')
  await page.goto(new URL(link).pathname + new URL(link).search)
  await page.getByLabel(/^New password/).fill('fresh-pass-42') // label also carries the hint text
  await page.getByLabel('Repeat new password').fill('fresh-pass-42')
  await page.getByRole('button', { name: /save new password/i }).click()
  await expect(page.getByText(/password changed/i)).toBeVisible()
  await expect(page.getByRole('button', { name: /^sign in$/i })).toBeVisible()
  await page.getByLabel('Email').fill('law@arenahub.dev')
  await page.getByLabel('Password', { exact: true }).fill('fresh-pass-42')
  await page.getByRole('button', { name: /^sign in$/i }).click()
  await page.waitForURL(/\/tournaments$/)
  await logout()
})

test('scorer console and admin role management', async () => {
  await login('scorer@arenahub.dev')
  await page.goto('/scorer')
  await expect(page.getByRole('heading', { name: 'To score' })).toBeVisible()
  await logout()

  await login('admin@arenahub.dev')
  await page.goto('/admin/users')
  const viewerRow = page.locator('tr', { hasText: 'viewer@arenahub.dev' })
  await viewerRow.getByRole('combobox').selectOption('scorer')
  await expect(viewerRow.getByRole('combobox')).toHaveValue('scorer')
  await logout()
})

test('permission pages for the wrong role and for signed-out visitors', async () => {
  await login('viewer@arenahub.dev') // promoted to scorer above, still not an organizer
  await page.goto('/tournaments/new')
  await expect(page.getByText('Only organizers create tournaments')).toBeVisible()
  await logout()
  await page.goto('/my-teams')
  await expect(page.getByText('Sign in to continue')).toBeVisible()
})

test('phone layout has a menu and no sideways scrolling', async () => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/tournaments/1?tab=fixtures')
  await expect(page.getByText('Matchday 1')).toBeVisible()
  await page.getByRole('button', { name: 'Open menu' }).click()
  await expect(page.locator('#app-menu')).toBeVisible()
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow).toBeLessThanOrEqual(0)
})

/** Signed-in API client for one demo account (separate from the shared page's session). */
async function apiAs(email: string): Promise<{ api: APIRequestContext; headers: Record<string, string> }> {
  const api = await request.newContext({ baseURL: test.info().project.use.baseURL })
  const r = await api.post('/api/v1/auth/login', { data: { email, password: 'arena123' } })
  expect(r.ok()).toBeTruthy()
  return { api, headers: { Authorization: `Bearer ${(await r.json()).access_token}` } }
}

test("a scorer's goal reaches a viewer's stream overlay without reloading", async ({ browser }) => {
  const scorer = await apiAs('scorer@arenahub.dev')
  const organizer = await apiAs('organizer@arenahub.dev')
  const assigned = await (await scorer.api.get('/api/v1/matches/assigned', { headers: scorer.headers })).json()
  const match = assigned.find((m: { status: string; home_team: unknown; away_team: unknown }) =>
    m.status === 'scheduled' && m.home_team && m.away_team)
  expect(match).toBeTruthy()
  const linked = await organizer.api.patch('/api/v1/channels/campus-cup-live', {
    headers: organizer.headers, data: { match_id: match.id },
  })
  expect(linked.ok()).toBeTruthy()

  const viewer = await browser.newPage()
  await viewer.route('**/api/v1/channels/*/recordings', (r) => r.fulfill({ json: [] }))
  await viewer.goto('/live/campus-cup-live')
  const overlay = viewer.getByLabel(/^Score \d+ to \d+$/)
  await expect(viewer.getByText(match.home_team.name).first()).toBeVisible()

  const score = (path: string, data?: object) =>
    scorer.api.post(`/api/v1/matches/${match.id}/${path}`, { headers: scorer.headers, data })
  expect((await score('start')).ok()).toBeTruthy()
  expect((await score('clock', { action: 'start' })).ok()).toBeTruthy()
  await expect(overlay).toHaveAttribute('aria-label', 'Score 0 to 0', { timeout: 2000 })
  // The match clock runs on in the viewer's browser between updates.
  const clock = viewer.getByTestId('overlay-clock')
  await expect(clock).toHaveText(/^00:0\d$/)
  const first = await clock.textContent()
  await expect(clock).not.toHaveText(first!, { timeout: 3000 })

  const sent = Date.now()
  expect((await score('events', { kind: 'goal', team_id: match.home_team.id })).status()).toBe(201)
  // pushed over the WebSocket: well inside the 3 s poll the page would otherwise fall back to
  await expect(overlay).toHaveAttribute('aria-label', 'Score 1 to 0', { timeout: 2000 })
  expect(Date.now() - sent).toBeLessThan(2000)

  await viewer.close()
  await scorer.api.dispose()
  await organizer.api.dispose()
})

test('scorer runs a match from a phone, including a goal tapped with no signal', async ({ browser }) => {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true })
  const phone = await context.newPage()
  phone.on('pageerror', (e) => consoleErrors.push(e.message))
  await phone.goto('/login')
  await phone.getByLabel('Email').fill('scorer@arenahub.dev')
  await phone.getByLabel('Password', { exact: true }).fill('arena123')
  await phone.getByRole('button', { name: /^sign in$/i }).click()
  await phone.waitForURL(/\/tournaments$/)

  await phone.goto('/scorer')
  await phone.getByRole('link', { name: 'Score live' }).first().click()
  await phone.waitForURL(/\/scorer\/matches\/\d+$/)
  const matchId = Number(new URL(phone.url()).pathname.split('/').pop())
  await phone.getByRole('button', { name: 'Start match' }).click()
  const score = phone.getByTestId('console-score')
  await expect(score).toHaveText('0–0')

  // A goal with its scorer picked from the roster
  await phone.getByRole('button', { name: /^Goal for / }).first().click()
  const sheet = phone.getByRole('dialog')
  await sheet.getByRole('button').nth(1).click() // the first player (after the close button)
  await expect(score).toHaveText('1–0')
  await expect(phone.getByRole('region', { name: 'Timeline' })).toContainText('Goal')
  await expect(phone.getByRole('status')).not.toContainText('waiting')

  // No signal: the goal is kept on the phone and sent when the connection is back
  await context.setOffline(true)
  await phone.getByRole('button', { name: /^Goal for / }).nth(1).click()
  await phone.getByRole('button', { name: "Don't know / skip" }).click()
  await expect(score).toHaveText('1–1')
  await expect(phone.getByRole('status')).toContainText('1 waiting to send', { timeout: 5000 })
  await context.setOffline(false)
  await expect(phone.getByRole('status')).not.toContainText('waiting', { timeout: 12_000 })
  const stored = await (await phone.request.get(`/api/v1/matches/${matchId}`)).json()
  expect([stored.home_score, stored.away_score]).toEqual([1, 1])

  await phone.getByRole('button', { name: 'Undo last' }).click()
  await expect(score).toHaveText('1–0')
  await phone.getByRole('button', { name: 'Finish match' }).click()
  await phone.getByRole('button', { name: 'Yes, finish' }).click()
  await expect(phone.getByText('Awaiting confirmation')).toBeVisible()
  const overflow = await phone.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow).toBeLessThanOrEqual(0)
  await context.close()
})

test('anyone can follow a match page live, and fixtures show the live score', async ({ browser }) => {
  const scorer = await apiAs('scorer@arenahub.dev')
  const assigned = await (await scorer.api.get('/api/v1/matches/assigned', { headers: scorer.headers })).json()
  const match = assigned.find((m: { status: string; home_team: unknown; away_team: unknown }) =>
    m.status === 'scheduled' && m.home_team && m.away_team)
  expect(match).toBeTruthy()
  const live = await (await scorer.api.get(`/api/v1/matches/${match.id}`, { headers: scorer.headers })).json()
  const send = (path: string, data?: object) =>
    scorer.api.post(`/api/v1/matches/${match.id}/${path}`, { headers: scorer.headers, data })

  const viewer = await browser.newPage() // signed out
  viewer.on('pageerror', (e) => consoleErrors.push(e.message))
  await viewer.goto(`/matches/${match.id}`)
  const score = viewer.getByTestId('match-score')
  await expect(score).toHaveText('VS')
  await expect(viewer.getByText('Not started yet')).toBeVisible()

  expect((await send('start')).ok()).toBeTruthy()
  expect((await send('events', { kind: 'period', period: '1st half' })).ok()).toBeTruthy()
  expect((await send('clock', { action: 'start' })).ok()).toBeTruthy()
  const striker = live.home_players[0]
  expect((await send('events', { kind: 'goal', team_id: match.home_team.id, player_id: striker.id })).status()).toBe(201)
  expect((await send('events', { kind: 'yellow', team_id: match.away_team.id })).status()).toBe(201)

  await expect(score).toHaveText('1–0', { timeout: 2000 })
  await expect(viewer.getByText('Live', { exact: true }).first()).toBeVisible()
  const timeline = viewer.getByRole('region', { name: 'Timeline' })
  await expect(timeline).toContainText(`Goal · ${match.home_team.name} · ${striker.name}`)
  await expect(timeline).toContainText('Yellow card')
  await expect(viewer.getByTestId('match-clock')).toHaveText(/^00:0\d$/)

  // an undone goal disappears from the public timeline and the score
  const state = await (await send('events', { kind: 'goal', team_id: match.away_team.id })).json()
  await expect(score).toHaveText('1–1', { timeout: 2000 })
  expect((await send(`events/${state.events.at(-1).id}/undo`)).ok()).toBeTruthy()
  await expect(score).toHaveText('1–0', { timeout: 2000 })
  await expect(timeline.getByText('undone')).toHaveCount(0)

  // the tournament's fixture list shows the live score and leads to the match page
  await viewer.goto(`/tournaments/${match.tournament_id}?tab=fixtures`)
  const link = viewer.getByRole('link', { name: `Match page: ${match.home_team.name} 1–0 ${match.away_team.name}` })
  await expect(link).toHaveText('1–0')
  await link.click()
  await expect(viewer).toHaveURL(new RegExp(`/matches/${match.id}$`))
  await viewer.close()
  await scorer.api.dispose()
})

test('organizer confirms a finished match and stops its stream in the same step', async ({ browser }) => {
  const scorer = await apiAs('scorer@arenahub.dev')
  const organizer = await apiAs('organizer@arenahub.dev')
  // the match the phone test finished at 1–0
  const assigned = await (await scorer.api.get('/api/v1/matches/assigned', { headers: scorer.headers })).json()
  const match = assigned.find((m: { status: string }) => m.status === 'finished')
  expect(match).toBeTruthy()
  const link = await organizer.api.patch('/api/v1/channels/campus-cup-live', { headers: organizer.headers, data: { match_id: match.id } })
  expect(link.ok()).toBeTruthy()
  const notes = await (await organizer.api.get('/api/v1/notifications', { headers: organizer.headers })).json()
  expect(notes.some((n: { type: string; link: string }) => n.type === 'match_finished' && n.link === `/matches/${match.id}`)).toBeTruthy()

  const context = await browser.newContext()
  const org = await context.newPage()
  org.on('pageerror', (e) => consoleErrors.push(e.message))
  await org.route('**/api/v1/channels/*/recordings', (r) => r.fulfill({ json: [] }))
  await org.goto('/login')
  await org.getByLabel('Email').fill('organizer@arenahub.dev')
  await org.getByLabel('Password', { exact: true }).fill('arena123')
  await org.getByRole('button', { name: /^sign in$/i }).click()
  await org.waitForURL(/\/tournaments$/)

  await org.goto(`/matches/${match.id}`)
  const panel = org.getByRole('region', { name: 'Confirm result' })
  await expect(panel).toContainText(`${match.home_team.name} ${match.home_score}–${match.away_score} ${match.away_team.name}`)
  const stopToggle = panel.getByRole('switch', { name: /Also stop the stream “Campus Cup · Live”/ })
  await expect(stopToggle).toHaveAttribute('aria-checked', 'false') // not on air in this test run
  await stopToggle.click()
  await panel.getByRole('button', { name: 'Confirm result' }).click()
  await expect(org.getByText('Full time')).toBeVisible()
  await expect(panel).toHaveCount(0)

  // the stream is stopped: its encoder can't reconnect until the owner allows it again
  await org.goto('/studio/campus-cup-live')
  await expect(org.getByText('Stream stopped')).toBeVisible()
  await org.getByRole('button', { name: 'Allow streaming again' }).click()
  await expect(org.getByText('Stream stopped')).toHaveCount(0)
  const channel = await (await organizer.api.get('/api/v1/channels/campus-cup-live', { headers: organizer.headers })).json()
  expect(channel.stopped_at).toBeNull()

  await context.close()
  await scorer.api.dispose()
  await organizer.api.dispose()
})

async function signIn(p: Page, email: string) {
  await p.goto('/login')
  await p.getByLabel('Email').fill(email)
  await p.getByLabel('Password', { exact: true }).fill('arena123')
  await p.getByRole('button', { name: /^sign in$/i }).click()
  await p.waitForURL(/\/tournaments$/)
}

type Api = Awaited<ReturnType<typeof apiAs>>

/** A fresh tournament set up through the API like an organizer would: the captains register, all approved, fixtures out. */
async function tournamentWithFixtures(org: Api, data: Record<string, unknown>, depts: string[], teamName: (dept: string) => string) {
  const t = await (await org.api.post('/api/v1/tournaments', {
    headers: org.headers,
    data: { max_teams: depts.length, min_squad: 1, max_squad: 5, ...data },
  })).json()
  const setStatus = (status: string) => org.api.patch(`/api/v1/tournaments/${t.id}/status`, { headers: org.headers, data: { status } })
  expect((await setStatus('registration_open')).ok()).toBeTruthy()
  for (const [i, dept] of depts.entries()) {
    const cap = await apiAs(`${dept}@arenahub.dev`)
    const team = await (await cap.api.post(`/api/v1/tournaments/${t.id}/teams`, {
      headers: cap.headers,
      data: { name: teamName(dept), players: [{ name: `Striker ${i + 1}`, jersey_number: 9 }, { name: `Keeper ${i + 1}`, jersey_number: 1 }] },
    })).json()
    expect((await org.api.post(`/api/v1/teams/${team.id}/review`, { headers: org.headers, data: { decision: 'approved' } })).ok()).toBeTruthy()
    await cap.api.dispose()
  }
  expect((await setStatus('registration_closed')).ok()).toBeTruthy()
  const fixtures = await (await org.api.post(`/api/v1/tournaments/${t.id}/fixtures`, { headers: org.headers, data: {} })).json()
  return { t, fixtures }
}

test('sprint demo: two phones, a goal reaches the viewer within a second and the bracket advances', async ({ browser }) => {
  const org = await apiAs('organizer@arenahub.dev')
  const scorerApi = await apiAs('scorer@arenahub.dev')
  const { t, fixtures } = await tournamentWithFixtures(
    org,
    { name: 'Demo Day Cup', sport: 'football', format: 'knockout' },
    ['cs', 'eee', 'mech', 'civil'],
    (dept) => `Demo ${dept.toUpperCase()}`,
  )
  const semi = fixtures.find((m: { round: number; position: number }) => m.round === 1)
  const scorerId = (await (await scorerApi.api.get('/api/v1/auth/me', { headers: scorerApi.headers })).json()).id
  expect((await org.api.patch(`/api/v1/matches/${semi.id}`, { headers: org.headers, data: { scorer_id: scorerId } })).ok()).toBeTruthy()

  const phone = { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true }
  const scorerCtx = await browser.newContext(phone)
  const viewerCtx = await browser.newContext(phone)
  const scorer = await scorerCtx.newPage()
  const viewer = await viewerCtx.newPage()
  for (const p of [scorer, viewer]) p.on('pageerror', (e) => consoleErrors.push(e.message))
  await signIn(scorer, 'scorer@arenahub.dev')
  await scorer.goto(`/scorer/matches/${semi.id}`)
  await viewer.goto(`/matches/${semi.id}`) // signed out
  await expect(viewer.getByTestId('match-score')).toHaveText('VS')

  await scorer.getByRole('button', { name: 'Start match' }).click()
  await expect(viewer.getByTestId('match-score')).toHaveText('0–0')
  await scorer.getByRole('button', { name: /^Goal for / }).first().click()
  const tapped = Date.now()
  await scorer.getByRole('dialog').getByRole('button', { name: /Striker/ }).click()
  await expect(viewer.getByTestId('match-score')).toHaveText('1–0', { timeout: 3000 })
  const delay = Date.now() - tapped
  test.info().annotations.push({ type: 'goal → viewer', description: `${delay} ms` })
  console.log(`goal on the scorer's phone reached the viewer's phone in ${delay} ms`)
  expect(delay).toBeLessThan(1500) // < 1 s locally; a little slack for slow CI machines
  await expect(viewer.getByRole('region', { name: 'Timeline' })).toContainText(`Goal · ${semi.home_team.name} · Striker 1`)

  await scorer.getByRole('button', { name: 'Finish match' }).click()
  await scorer.getByRole('button', { name: 'Yes, finish' }).click()
  await expect(viewer.getByText('the organizer is confirming the result', { exact: false })).toBeVisible()
  expect((await org.api.post(`/api/v1/matches/${semi.id}/confirm`, { headers: org.headers, data: {} })).ok()).toBeTruthy()
  await expect(viewer.getByText('Full time')).toBeVisible()

  // The winner has moved into the final, and the goal counts in the stats.
  await viewer.goto(`/tournaments/${t.id}?tab=bracket`)
  // The winner's name is on the final's link (Chrome may put a space before the comma between the two rows).
  await expect(viewer.getByRole('link', { name: new RegExp(`^Match page: ${semi.home_team.name} ?, TBD$`) })).toBeVisible()
  await viewer.goto(`/tournaments/${t.id}?tab=stats`)
  const scorers = viewer.getByRole('region', { name: 'Top scorers' })
  await expect(scorers).toContainText('Striker 1')
  await expect(scorers).toContainText(semi.home_team.name)

  await scorerCtx.close()
  await viewerCtx.close()
  await org.api.dispose()
  await scorerApi.api.dispose()
})

test('organizer enters a cricket scorecard and the table ranks by net run rate', async ({ browser }) => {
  const org = await apiAs('organizer@arenahub.dev')
  const { t, fixtures } = await tournamentWithFixtures(
    org,
    { name: 'Evening T10 League', sport: 'cricket', format: 'league', overs_per_innings: 10 },
    ['cs', 'eee', 'mech'],
    (dept) => `${dept.toUpperCase()} XI`,
  )
  const first = fixtures[0]
  const [home, away] = [first.home_team.name, first.away_team.name]

  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } })
  const p = await ctx.newPage()
  p.on('pageerror', (e) => consoleErrors.push(e.message))
  await signIn(p, 'organizer@arenahub.dev')
  await p.goto(`/tournaments/${t.id}?tab=fixtures`)
  await p.getByRole('button', { name: 'Manage' }).first().click()

  // The home side bats first and makes 92/4 in 10 overs; the away side is bowled out for 71 in 8.3.
  await p.getByRole('group', { name: 'Batted first' }).getByRole('button', { name: home }).click()
  await p.getByLabel(`${home} runs`).fill('92')
  await p.getByLabel(`${home} wickets`).selectOption('4')
  await p.getByLabel(`${home} overs`).fill('10')
  await p.getByLabel(`${away} runs`).fill('71')
  await p.getByLabel(`${away} wickets`).selectOption('10')
  await p.getByLabel(`${away} overs`).fill('8.6')
  // 8.6 isn't a number of overs: the browser holds the form back before anything is sent.
  expect(await p.getByLabel(`${away} overs`).evaluate((el) => (el as HTMLInputElement).validity.patternMismatch)).toBe(true)
  await p.getByLabel(`${away} overs`).fill('8.3')
  await p.getByRole('button', { name: 'Confirm result' }).click()
  await expect(p.getByText(`${home} won by 21 runs`)).toBeVisible()

  // Bowled out counts all 10 overs: 92/10 - 71/10 = +2.100.
  await p.goto(`/tournaments/${t.id}?tab=table`)
  const table = p.getByRole('table')
  await expect(table.getByRole('row').nth(1)).toContainText(home)
  await expect(table.getByRole('row').nth(1)).toContainText('+2.100')
  await expect(table.getByRole('row').nth(1)).toContainText('92/10.0')

  await p.goto(`/matches/${first.id}`)
  await expect(p.getByTestId('result-text')).toHaveText(`${home} won by 21 runs`)
  await expect(p.getByTestId('innings-away')).toHaveText('71 (8.3)')

  await ctx.close()
  await org.api.dispose()
})

test('cricket ball by ball from a phone: extras, a wicket, a ball with no signal, and the chase', async ({ browser }) => {
  const org = await apiAs('organizer@arenahub.dev')
  const scorerApi = await apiAs('scorer@arenahub.dev')
  const { t, fixtures } = await tournamentWithFixtures(
    org,
    { name: 'Lunchtime Single Over', sport: 'cricket', format: 'league', overs_per_innings: 1 },
    ['cs', 'eee'],
    (dept) => `${dept.toUpperCase()} Sixers`,
  )
  const m = fixtures[0]
  const [home, away] = [m.home_team.name, m.away_team.name]
  const scorerId = (await (await scorerApi.api.get('/api/v1/auth/me', { headers: scorerApi.headers })).json()).id
  expect((await org.api.patch(`/api/v1/matches/${m.id}`, { headers: org.headers, data: { scorer_id: scorerId } })).ok()).toBeTruthy()

  const created = await (await org.api.post('/api/v1/channels', {
    headers: org.headers,
    data: { title: 'Lunchtime cricket', sport: 'cricket', match_id: m.id },
  })).json()
  const slug = created.channel.slug

  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true })
  const phone = await context.newPage()
  phone.on('pageerror', (e) => consoleErrors.push(e.message))
  // Signed-out viewers: one on the match page, one watching the stream's overlay.
  const viewerCtx = await browser.newContext({ viewport: { width: 1280, height: 800 } })
  const fan = await viewerCtx.newPage()
  const watcher = await viewerCtx.newPage()
  for (const p of [fan, watcher]) p.on('pageerror', (e) => consoleErrors.push(e.message))
  await watcher.route('**/api/v1/channels/*/recordings', (r) => r.fulfill({ json: [] }))
  await fan.goto(`/matches/${m.id}`)
  await watcher.goto(`/live/${slug}`)

  await signIn(phone, 'scorer@arenahub.dev')
  await phone.goto(`/scorer/matches/${m.id}`)
  await phone.getByRole('button', { name: 'Start match' }).click()
  const innings = phone.getByTestId('console-innings')
  const sync = phone.getByRole('status').filter({ hasText: /sync|Connected|Offline|Sending/ })
  await expect(innings).toHaveText('0/0 (0.0)')

  // Home opens: 4, 6, a wide with a run (2), a wicket, 1 ...
  await phone.getByRole('button', { name: `4 runs for ${home}` }).click()
  await phone.getByRole('button', { name: `6 runs for ${home}` }).click()
  await phone.getByRole('button', { name: `Wide for ${home}` }).click()
  await phone.getByRole('dialog').getByRole('button', { name: 'Wd +1' }).click()
  await phone.getByRole('button', { name: `Wicket for ${home}` }).click()
  await phone.getByRole('button', { name: `1 runs for ${home}` }).click()
  await expect(innings).toHaveText('13/1 (0.4)')
  await expect(fan.getByTestId('live-text')).toHaveText(`${home} 13/1 (0.4 ov) · RR 19.50`)
  await expect(fan.getByTestId('innings-home')).toHaveText('13/1 (0.4)')
  await expect(fan.getByRole('list', { name: 'This over' })).toContainText('Wd+1')
  await expect(watcher.getByTestId('overlay-clock')).toHaveText('0.4 ov')
  await expect(watcher.getByLabel(/^Score \d+ to \d+$/)).toHaveText('13/1-0/0')
  await expect(phone.getByRole('list', { name: 'This over' })).toHaveText(/4.*6.*Wd\+1.*W.*1/)

  // ... a four with no signal, kept on the phone and sent when it's back, then a dot ball.
  await context.setOffline(true)
  await phone.getByRole('button', { name: `4 runs for ${home}` }).click()
  await expect(innings).toHaveText('17/1 (0.5)')
  await expect(sync).toContainText('1 waiting to send', { timeout: 5000 })
  await context.setOffline(false)
  await expect(sync).not.toContainText('waiting', { timeout: 12_000 })
  await phone.getByRole('button', { name: `Dot ball for ${home}` }).click()
  await expect(innings).toHaveText('17/1 (1.0)')
  await expect(phone.getByText(`${home}'s overs are done.`)).toBeVisible()
  await expect(phone.getByRole('button', { name: `6 runs for ${home}` })).toBeDisabled()

  await phone.getByRole('button', { name: 'Start 2nd innings' }).click()
  await expect(phone.getByTestId('console-target')).toHaveText('Target 18 · need 18 from 6 balls')
  await expect(watcher.getByTestId('overlay-note')).toHaveText(`${away} need 18 runs from 6 balls · RRR 18.00`)
  await phone.getByRole('button', { name: `6 runs for ${away}` }).click()
  await expect(watcher.getByTestId('overlay-note')).toHaveText(`${away} need 12 runs from 5 balls · RRR 14.40`)
  await expect(fan.getByTestId('live-text')).toHaveText(`${away} need 12 runs from 5 balls · RRR 14.40`)
  for (let i = 0; i < 2; i++) await phone.getByRole('button', { name: `6 runs for ${away}` }).click()
  await expect(phone.getByText(`${away} reached the target.`)).toBeVisible()
  await expect(phone.getByRole('region', { name: 'Timeline' })).toContainText('0.3')
  await phone.getByRole('button', { name: 'Finish match' }).click()
  await phone.getByRole('button', { name: 'Yes, finish' }).click()
  await expect(phone.getByText('Awaiting confirmation')).toBeVisible()
  const overflow = await phone.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow).toBeLessThanOrEqual(0)

  expect((await org.api.post(`/api/v1/matches/${m.id}/confirm`, { headers: org.headers, data: {} })).ok()).toBeTruthy()
  await expect(watcher.getByTestId('overlay-note')).toHaveText(`${away} won by 10 wickets (3 balls left)`)
  await expect(watcher.getByTestId('overlay-clock')).toHaveText('Result')
  await viewerCtx.close()
  await phone.goto(`/matches/${m.id}`)
  await expect(phone.getByTestId('result-text')).toHaveText(`${away} won by 10 wickets (3 balls left)`)
  await phone.goto(`/tournaments/${t.id}?tab=table`)
  await expect(phone.getByRole('table').getByRole('row').nth(1)).toContainText(away)

  await context.close()
  await org.api.dispose()
  await scorerApi.api.dispose()
})

test('groups then knockout: group tables, the bracket fills from them, and a champion', async ({ browser }) => {
  const org = await apiAs('organizer@arenahub.dev')
  const depts = ['cs', 'mech', 'eee', 'civil', 'arts', 'business'] // snake draw: A = cs civil arts, B = mech eee business
  const { t, fixtures } = await tournamentWithFixtures(
    org,
    { name: 'Freshers Futsal Cup', sport: 'football', format: 'groups', group_count: 2, advance_per_group: 2 },
    depts,
    (dept) => `${dept.toUpperCase()} FC`,
  )
  type M = { id: number; round: number; position: number; group_label: string | null; home_team: { name: string } | null; away_team: { name: string } | null }
  const rank = (name: string) => depts.indexOf(name.split(' ')[0].toLowerCase())
  const result = (id: number, home: number, away: number, extra: object = {}) =>
    org.api.post(`/api/v1/matches/${id}/result`, { headers: org.headers, data: { home_score: home, away_score: away, ...extra } })
  const groupStage = (fixtures as M[]).filter((m) => m.group_label).sort((a, b) => a.round - b.round || a.position - b.position)

  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 } })
  const p = await ctx.newPage()
  p.on('pageerror', (e) => consoleErrors.push(e.message))
  await signIn(p, 'organizer@arenahub.dev')

  // Before any result: the knockout is drawn with labelled slots.
  await p.goto(`/tournaments/${t.id}?tab=bracket`)
  await expect(p.getByText('Semi-finals')).toBeVisible()
  await expect(p.getByText('Group A winner')).toBeVisible()
  await expect(p.getByText('Group B runner-up')).toBeVisible()
  await expect(p.getByText('Matchday 1')).toHaveCount(0) // group matches stay off the bracket

  // Every group match but one: the team registered first wins 1-0.
  for (const m of groupStage.slice(0, -1)) {
    const homeWins = rank(m.home_team!.name) < rank(m.away_team!.name)
    expect((await result(m.id, homeWins ? 1 : 0, homeWins ? 0 : 1)).ok()).toBeTruthy()
  }
  await p.goto(`/tournaments/${t.id}?tab=table`)
  await expect(p.getByRole('tab', { name: 'Groups' })).toHaveAttribute('aria-selected', 'true')
  const groupA = p.locator('table', { has: p.locator('caption', { hasText: 'Group A' }) })
  await expect(groupA.locator('tbody tr')).toHaveCount(3)
  await expect(p.getByText(/Top 2 of each group/)).toBeVisible()

  // The last group match is entered in the fixtures list, tagged with its group.
  const last = groupStage[groupStage.length - 1]
  await p.goto(`/tournaments/${t.id}?tab=fixtures`)
  const row = p.locator('li', { hasText: last.home_team!.name }).filter({ hasText: last.away_team!.name }).filter({ hasText: `Group ${last.group_label}` })
  await row.getByRole('button', { name: 'Manage' }).click()
  const increase = row.getByRole('button', { name: /^Increase .* score$/ })
  await increase.nth(rank(last.home_team!.name) < rank(last.away_team!.name) ? 0 : 1).click()
  await row.getByRole('button', { name: 'Confirm result' }).click()
  await expect(row).toContainText(/1–0|0–1/)

  await p.goto(`/tournaments/${t.id}?tab=table`)
  await expect(groupA.locator('tbody tr').first()).toContainText('CS FC')
  await expect(p.getByText('Final').first()).toBeVisible()

  // A1 v B2 and B1 v A2 are filled in.
  await p.goto(`/tournaments/${t.id}?tab=bracket`)
  await expect(p.getByRole('link', { name: /^Match page: CS FC ?, EEE FC$/ })).toBeVisible()
  await expect(p.getByRole('link', { name: /^Match page: MECH FC ?, CIVIL FC$/ })).toBeVisible()
  await expect(p.getByText('Group A winner')).toHaveCount(0)

  // The knockout needs winners; the final crowns the champion.
  const matches = (await (await org.api.get(`/api/v1/tournaments/${t.id}/matches`, { headers: org.headers })).json()) as (M & { round_name: string })[]
  const semis = matches.filter((m) => m.round_name === 'Semi-finals').sort((a, b) => a.position - b.position)
  expect((await result(semis[0].id, 1, 1)).status()).toBe(400)
  expect((await result(semis[0].id, 2, 0)).ok()).toBeTruthy()
  expect((await result(semis[1].id, 0, 1)).ok()).toBeTruthy()
  const final = matches.find((m) => m.round_name === 'Final')!
  expect((await result(final.id, 3, 1)).ok()).toBeTruthy()
  await p.goto(`/tournaments/${t.id}?tab=bracket`)
  // The page banner and the bracket's last column both name the champion.
  await expect(p.getByText('Champion', { exact: true }).locator('xpath=..').getByText('CS FC', { exact: true })).toHaveCount(2)

  // Phone: the group tables fit without sideways scrolling.
  await p.setViewportSize({ width: 375, height: 800 })
  await p.goto(`/tournaments/${t.id}?tab=table`)
  await expect(groupA).toBeVisible()
  expect(await p.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375)
  await ctx.close()
  await org.api.dispose()
})

test('a viewer follows on a phone, hears a match go live in the bell, then unfollows', async ({ browser }) => {
  const org = await apiAs('organizer@arenahub.dev')
  const viewerApi = await apiAs('viewer@arenahub.dev')
  const { t, fixtures } = await tournamentWithFixtures(
    org,
    { name: 'Followers Cup', sport: 'football', format: 'knockout' },
    ['cs', 'eee'],
    (dept) => `Fan ${dept.toUpperCase()}`,
  )
  const final = fixtures[0]
  const unread = async () =>
    (await (await viewerApi.api.get('/api/v1/notifications/unread-count', { headers: viewerApi.headers })).json()).count

  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true })
  const viewer = await ctx.newPage()
  viewer.on('pageerror', (e) => consoleErrors.push(e.message))
  await signIn(viewer, 'viewer@arenahub.dev')
  await viewer.goto(`/tournaments/${t.id}`)
  const follow = viewer.getByRole('button', { name: /^Follow(ing)? \d+ followers?$/ })
  await expect(follow).toHaveAttribute('aria-pressed', 'false')
  await follow.click()
  await expect(follow).toHaveAttribute('aria-pressed', 'true')
  await expect(follow).toHaveAccessibleName('Following 1 follower')
  await expect(follow).toContainText('Following')

  // The organizer kicks off; the viewer's bell lights up without a reload (pushed over the WebSocket).
  const before = await unread()
  expect((await org.api.post(`/api/v1/matches/${final.id}/start`, { headers: org.headers })).ok()).toBeTruthy()
  await expect(viewer.getByRole('link', { name: `Notifications, ${before + 1} unread` })).toBeVisible()

  // The Following page, from the phone menu: the live match, and Unfollow.
  await viewer.getByRole('button', { name: 'Open menu' }).click()
  await viewer.locator('#app-menu').getByRole('link', { name: 'Following' }).click()
  await viewer.waitForURL(/\/following$/)
  const row = viewer.locator('li', { hasText: 'Followers Cup' })
  await expect(row.getByRole('link', { name: /Live now: Fan CS v Fan EEE/ })).toBeVisible()
  const overflow = await viewer.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow).toBeLessThanOrEqual(0)

  await viewer.goto('/notifications')
  await expect(viewer.getByRole('button', { name: /Live now.*Fan CS vs Fan EEE \(Followers Cup\)/ })).toBeVisible()

  await viewer.goto('/following')
  const unfollow = viewer.locator('li', { hasText: 'Followers Cup' }).getByRole('button', { name: /^Follow(ing)? \d+ followers?$/ })
  await unfollow.click()
  await expect(unfollow).toHaveAttribute('aria-pressed', 'false')
  await viewer.reload()
  await expect(viewer.getByRole('heading', { level: 1, name: 'Following' })).toBeVisible()
  await expect(viewer.locator('li', { hasText: 'Followers Cup' })).toHaveCount(0)

  await ctx.close()
  await org.api.dispose()
  await viewerApi.api.dispose()
})

test('an admin hides a tournament, the organizer is told why, and the audit log shows it', async ({ browser }) => {
  const org = await apiAs('organizer@arenahub.dev')
  const t = await (await org.api.post('/api/v1/tournaments', {
    headers: org.headers,
    data: { name: 'Prize Draw Cup', sport: 'football', format: 'knockout', max_teams: 4, min_squad: 1, max_squad: 5 },
  })).json()
  expect((await org.api.patch(`/api/v1/tournaments/${t.id}/status`, { headers: org.headers, data: { status: 'registration_open' } })).ok()).toBeTruthy()

  const adminCtx = await browser.newContext({ viewport: { width: 1280, height: 900 } })
  const admin = await adminCtx.newPage()
  admin.on('pageerror', (e) => consoleErrors.push(e.message))
  await signIn(admin, 'admin@arenahub.dev')
  await admin.getByRole('link', { name: 'Admin', exact: true }).first().click()
  await admin.waitForURL(/\/admin\/users$/)
  await admin.getByRole('navigation', { name: 'Admin' }).getByRole('link', { name: 'Tournaments' }).click()
  await admin.getByRole('searchbox', { name: 'Search tournaments' }).fill('Prize Draw')
  const row = admin.locator('li', { hasText: 'Prize Draw Cup' })
  await row.getByRole('button', { name: 'Hide' }).click()
  const hideButton = row.getByRole('button', { name: 'Hide tournament' })
  await expect(hideButton).toBeDisabled() // a reason is required
  await row.getByLabel('Why hide Prize Draw Cup?').fill('Spam: prizes for signing up, not a real tournament.')
  await hideButton.click()
  await expect(row).toContainText('Spam: prizes for signing up')
  await expect(row.getByRole('button', { name: 'Unhide' })).toBeVisible()

  // Gone for everyone else.
  const visitor = await (await browser.newContext()).newPage()
  await visitor.goto(`/tournaments/${t.id}`)
  await expect(visitor.getByText('No such tournament')).toBeVisible()
  await visitor.goto('/tournaments')
  await expect(visitor.getByRole('heading', { name: 'Campus Cup' })).toBeVisible()
  await expect(visitor.getByRole('heading', { name: 'Prize Draw Cup' })).toHaveCount(0)

  // The organizer still sees it, with the reason, the notice and the history.
  const notes = await (await org.api.get('/api/v1/notifications', { headers: org.headers })).json()
  expect(notes[0].type).toBe('tournament_hidden')
  const orgCtx = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true })
  const organizer = await orgCtx.newPage()
  await signIn(organizer, 'organizer@arenahub.dev')
  await organizer.goto(`/tournaments/${t.id}`)
  const banner = organizer.getByRole('status').filter({ hasText: 'Hidden by an admin' })
  await expect(banner).toContainText('Spam: prizes for signing up, not a real tournament.')
  await expect(banner).toContainText('Only you and the admins can see this tournament')
  const history = organizer.getByRole('region', { name: 'History' })
  await expect(history).toContainText('Hid Prize Draw Cup')
  await expect(history).toContainText('Created Prize Draw Cup')
  const overflow = await organizer.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow).toBeLessThanOrEqual(0)

  // The admin finds it in the audit log, sees what changed, and unhides it from the tournament page.
  await row.getByRole('link', { name: 'History' }).click()
  await admin.waitForURL(new RegExp(`/admin/audit\\?tournament=${t.id}$`))
  const first = admin.getByRole('list', { name: 'Audit log' }).getByRole('listitem').first()
  await expect(first).toContainText('Hid Prize Draw Cup: Spam: prizes for signing up')
  await expect(first).toContainText('Admin (@admin)')
  await first.getByText('Before and after').click()
  await expect(first.getByText('reason')).toBeVisible()
  await admin.goto(`/tournaments/${t.id}`)
  await admin.getByRole('button', { name: 'Unhide' }).click()
  await expect(admin.getByText('Hidden by an admin')).toHaveCount(0)
  await visitor.goto(`/tournaments/${t.id}`)
  await expect(visitor.getByRole('heading', { name: 'Prize Draw Cup' })).toBeVisible()

  await adminCtx.close()
  await orgCtx.close()
  await visitor.context().close()
  await org.api.dispose()
})

// The case study from start to finish, with every step done in the app the way each person would:
// no API shortcuts. Each person has their own browser.
test('case study: a knockout run in the app from the first click to the champion', async ({ browser }) => {
  test.setTimeout(180_000)
  const NAME = 'Case Study Cup'
  const depts = ['mech', 'eee', 'civil', 'arts'] // usernames are their email names (cs is cs_user)
  const open = async (email: string | null, opts: Parameters<typeof browser.newContext>[0] = {}) => {
    const ctx = await browser.newContext(opts)
    const p = await ctx.newPage()
    p.on('pageerror', (e) => consoleErrors.push(`${email ?? 'visitor'}: ${e.message}`))
    if (email) await signIn(p, email)
    return { ctx, p }
  }
  const phone = { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true }

  // 1. The organizer creates the tournament and opens registration.
  const org = await open('organizer@arenahub.dev')
  await org.p.goto('/tournaments/new')
  await org.p.getByLabel('Name').fill(NAME)
  await org.p.getByRole('button', { name: 'Knockout' }).click()
  await org.p.getByLabel('Max teams').fill('4')
  await org.p.getByLabel('Min squad').fill('1')
  await org.p.getByRole('button', { name: /create draft/i }).click()
  await org.p.waitForURL(/\/tournaments\/\d+$/)
  const path = new URL(org.p.url()).pathname
  await org.p.getByRole('button', { name: 'Open registration' }).click()
  await expect(org.p.getByRole('button', { name: 'Close registration' })).toBeVisible()

  // 2. A student follows it from their phone.
  const fan = await open('viewer@arenahub.dev', phone)
  await fan.p.goto(path)
  await fan.p.getByRole('button', { name: /^Follow(ing)? \d+ followers?$/ }).click()
  await expect(fan.p.getByRole('button', { name: /^Follow(ing)? \d+ followers?$/ })).toHaveAttribute('aria-pressed', 'true')

  // 3. Four department captains each build a team and enter it.
  for (const dept of depts) {
    const cap = await open(`${dept}@arenahub.dev`)
    await cap.p.goto('/teams/new')
    await cap.p.getByLabel('Team name').fill(`Case ${dept.toUpperCase()}`)
    await cap.p.getByLabel('Player 1 username').fill(dept) // the captain plays too
    await cap.p.getByRole('button', { name: /create team/i }).click()
    await cap.p.waitForURL(/\/my-teams$/)
    await cap.p.goto(`${path}/register`)
    await cap.p.getByRole('button', { name: new RegExp(`Case ${dept}`, 'i') }).click()
    await cap.p.getByRole('button', { name: /submit for approval/i }).click()
    await cap.p.waitForURL(/tab=teams/)
    await cap.ctx.close()
  }

  // 4. The organizer approves them, closes registration and makes the bracket.
  await org.p.goto(`${path}?tab=teams`)
  for (const dept of depts) {
    const row = org.p.locator('li', { hasText: `Case ${dept.toUpperCase()}` }).first()
    await row.getByRole('button', { name: 'Approve' }).click()
    await expect(row).toContainText(/approved/i)
  }
  await org.p.goto(path) // the organizer's controls are on the overview
  await org.p.getByRole('button', { name: 'Close registration' }).click()
  await org.p.getByRole('button', { name: 'Generate fixtures' }).click()
  await expect(org.p.getByRole('button', { name: 'Generate fixtures' })).toHaveCount(0)
  await org.p.goto(`${path}?tab=fixtures`)
  const rows = org.p.locator('li').filter({ has: org.p.getByRole('button', { name: /^(Manage|Close)$/ }) })
  await expect(rows).toHaveCount(3) // two semi-finals and the final

  // 5. The first semi-final gets the referee as its scorer.
  const semi1 = rows.filter({ hasNotText: 'TBD' }).first()
  const semi1Link = semi1.getByRole('link', { name: /^Match page: / })
  const semi1Id = (await semi1Link.getAttribute('href'))!.split('/').pop()
  const semi1Name = (await semi1Link.getAttribute('aria-label'))!.replace('Match page: ', '')
  const [semi1Home] = semi1Name.split(' vs ')
  await semi1.getByRole('button', { name: 'Manage' }).click()
  await semi1.getByLabel('Scorer').selectOption({ label: 'Referee Hasan' })
  await semi1.getByRole('button', { name: 'Save' }).click()
  await expect(semi1.getByText(/^Saved\./)).toBeVisible()
  await semi1.getByRole('button', { name: 'Close' }).click()

  // 6. The referee scores it live from a phone while a visitor watches the match page.
  const ref = await open('scorer@arenahub.dev', phone)
  const watcher = await open(null, phone)
  await watcher.p.goto(`/matches/${semi1Id}`)
  await expect(watcher.p.getByTestId('match-score')).toHaveText('VS')
  await ref.p.goto('/scorer')
  await ref.p.locator('li', { hasText: NAME }).getByRole('link', { name: 'Score live' }).click()
  await ref.p.waitForURL(new RegExp(`/scorer/matches/${semi1Id}$`))
  await ref.p.getByRole('button', { name: 'Start match' }).click()
  await expect(watcher.p.getByTestId('match-score')).toHaveText('0–0')
  await ref.p.getByRole('button', { name: /^Goal for / }).first().click()
  await ref.p.getByRole('dialog').getByRole('button', { name: /Captain/ }).click()
  await expect(watcher.p.getByTestId('match-score')).toHaveText('1–0', { timeout: 3000 })
  await ref.p.getByRole('button', { name: 'Finish match' }).click()
  await ref.p.getByRole('button', { name: 'Yes, finish' }).click()
  await expect(ref.p.getByText('Awaiting confirmation')).toBeVisible()

  // 7. The organizer confirms it; the winner moves into the final.
  await org.p.goto(`/matches/${semi1Id}`)
  const confirm = org.p.getByRole('region', { name: 'Confirm result' })
  await confirm.getByRole('button', { name: 'Confirm result' }).click()
  await expect(org.p.getByText('Full time').first()).toBeVisible()
  await expect(watcher.p.getByText('Full time').first()).toBeVisible()

  // 8. The other semi-final and the final are entered from the fixture list.
  const enter = async (match: ReturnType<typeof org.p.locator>, home: number, away: number) => {
    // pin the row to its match: once played it is no longer "Scheduled"
    const href = (await match.getByRole('link', { name: /^Match page: / }).getAttribute('href'))!
    const row = rows.filter({ has: org.p.locator(`a[href="${href}"]`) })
    await row.getByRole('button', { name: 'Manage' }).click()
    const up = row.getByRole('button', { name: /^Increase .* score$/ })
    for (let i = 0; i < home; i++) await up.first().click()
    for (let i = 0; i < away; i++) await up.nth(1).click()
    await row.getByRole('button', { name: 'Confirm result' }).click()
    await expect(row).toContainText(`${home}–${away}`)
  }
  await org.p.goto(`${path}?tab=fixtures`)
  const toPlay = () => rows.filter({ hasText: 'Scheduled' }).filter({ hasNotText: 'TBD' })
  await expect(toPlay()).toHaveCount(1)
  await enter(toPlay().first(), 2, 0)
  await expect(toPlay()).toHaveCount(1) // the final, now with both teams
  const final = toPlay().first()
  await expect(final).toContainText(semi1Home)
  const champion = (await final.getByRole('link', { name: /^Match page: / }).getAttribute('aria-label'))!
    .replace('Match page: ', '').split(' vs ')[0]
  await enter(final, 3, 1)

  // 9. The champion is on the tournament page and the bracket, in the stats, and in the fan's bell.
  await org.p.goto(path)
  await expect(org.p.getByText('Champion', { exact: true }).first()).toBeVisible()
  await expect(org.p.getByText(champion, { exact: true }).first()).toBeVisible()
  await org.p.goto(`${path}?tab=stats`)
  await expect(org.p.getByRole('region', { name: 'Top scorers' })).toContainText(semi1Home)
  await fan.p.goto('/notifications')
  await expect(fan.p.getByText(`${champion} are the champions of ${NAME}!`)).toBeVisible()
  const overflow = await fan.p.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow).toBeLessThanOrEqual(0)

  for (const s of [org, fan, ref, watcher]) await s.ctx.close()
})

test('no browser console errors during the run', async () => {
  expect(consoleErrors).toEqual([])
})
