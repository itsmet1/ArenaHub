import { writeFileSync } from 'node:fs'
import AxeBuilder from '@axe-core/playwright'
import { expect, request, test, type Browser, type Page } from '@playwright/test'

// Accessibility (WCAG 2.1 A and AA, checked by axe-core) and phone layout on every main page, for
// each kind of user. Read-only: it signs in and looks, so it doesn't disturb app.spec.ts.
// A11Y_REPORT=file.json writes every finding to the file instead of failing.

const ENV = (globalThis as { process?: { env: Record<string, string | undefined> } }).process?.env ?? {}
const REPORT = ENV.A11Y_REPORT
const SHOTS = ENV.A11Y_SHOTS // a folder: also save a screenshot of every phone page
const PHONE = { viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true }
const findings: Record<string, unknown>[] = []

type Visit = { who: string | null; path: string | ((ids: Ids) => string); name: string; ready?: (p: Page) => Promise<void> }
type Ids = { completedMatch: number; scheduledMatch: number }

const VISITS: Visit[] = [
  { who: null, path: '/', name: 'home' },
  { who: null, path: '/tournaments', name: 'tournament list' },
  { who: null, path: '/tournaments/1', name: 'tournament overview (league)' },
  { who: null, path: '/tournaments/1?tab=fixtures', name: 'fixtures' },
  { who: null, path: '/tournaments/1?tab=table', name: 'league table' },
  { who: null, path: '/tournaments/1?tab=stats', name: 'stats' },
  { who: null, path: '/tournaments/1?tab=teams', name: 'teams' },
  { who: null, path: '/tournaments/2?tab=bracket', name: 'bracket' },
  { who: null, path: (ids) => `/matches/${ids.completedMatch}`, name: 'match page' },
  { who: null, path: '/live', name: 'live streams' },
  { who: null, path: '/login', name: 'sign in' },
  { who: null, path: '/register', name: 'sign up' },
  { who: null, path: '/forgot-password', name: 'forgot password' },
  { who: 'viewer', path: '/notifications', name: 'notifications' },
  { who: 'viewer', path: '/following', name: 'following' },
  { who: 'viewer', path: '/assistant', name: 'AI assistant' },
  { who: 'mech', path: '/my-teams', name: 'my teams (captain)' },
  { who: 'mech', path: '/teams/new', name: 'new team' },
  { who: 'mech', path: '/tournaments/3/register', name: 'register a team' },
  { who: 'demoplayer', path: '/my-player', name: 'player page' },
  { who: 'scorer', path: '/scorer', name: 'scorer console' },
  { who: 'scorer', path: (ids) => `/scorer/matches/${ids.scheduledMatch}`, name: 'live scoring' },
  { who: 'organizer', path: '/tournaments/new', name: 'new tournament' },
  { who: 'organizer', path: '/tournaments/3', name: 'organizer overview' },
  { who: 'organizer', path: '/tournaments/3?tab=teams', name: 'team review' },
  { who: 'organizer', path: '/live/new', name: 'new stream' },
  { who: 'organizer', path: '/studio/campus-cup-live', name: 'studio' },
  { who: 'admin', path: '/admin/users', name: 'admin: users' },
  { who: 'admin', path: '/admin/tournaments', name: 'admin: tournaments' },
  { who: 'admin', path: '/admin/audit', name: 'admin: audit log' },
]

let ids: Ids

test.beforeAll(async () => {
  const api = await request.newContext({ baseURL: test.info().project.use.baseURL })
  const token = (await (await api.post('/api/v1/auth/login', { data: { email: 'scorer@arenahub.dev', password: 'arena123' } })).json()).access_token
  const assigned: { id: number; status: string; home_team: unknown; away_team: unknown }[] =
    await (await api.get('/api/v1/matches/assigned', { headers: { Authorization: `Bearer ${token}` } })).json()
  const matches: { id: number; status: string }[] = await (await api.get('/api/v1/tournaments/1/matches')).json()
  ids = {
    completedMatch: matches.find((m) => m.status === 'completed')!.id,
    scheduledMatch: assigned.find((m) => m.status === 'scheduled' && m.home_team && m.away_team)!.id,
  }
  await api.dispose()
})

test.afterAll(() => {
  if (REPORT) writeFileSync(REPORT, JSON.stringify(findings, null, 2))
})

async function pageFor(browser: Browser, who: string | null, phone: boolean) {
  const ctx = await browser.newContext(phone ? PHONE : {})
  const p = await ctx.newPage()
  // No media server in the test run: answer the replay list instead of letting it fail.
  await p.route('**/api/v1/channels/*/recordings', (r) => r.fulfill({ json: [] }))
  if (who) {
    await p.goto('/login')
    await p.getByLabel('Email').fill(`${who}@arenahub.dev`)
    await p.getByLabel('Password', { exact: true }).fill('arena123')
    await p.getByRole('button', { name: /^sign in$/i }).click()
    await p.waitForURL(/\/tournaments$/)
  }
  return { ctx, p }
}

async function settle(p: Page) {
  await p.waitForLoadState('networkidle')
  await p.evaluate(() => document.fonts.ready)
  await p.waitForTimeout(400) // entrance animations
}

for (const phone of [false, true]) {
  for (const v of VISITS) {
    test(`${phone ? 'phone' : 'desktop'} · ${v.name}${v.who ? ` (${v.who})` : ''}`, async ({ browser }) => {
      const { ctx, p } = await pageFor(browser, v.who, phone)
      const path = typeof v.path === 'string' ? v.path : v.path(ids)
      await p.goto(path)
      await settle(p)
      await expect(p.locator('main, [role="main"]').first()).toBeVisible()

      const result = await new AxeBuilder({ page: p }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze()
      const problems = result.violations.map((x) => ({
        rule: x.id,
        impact: x.impact,
        help: x.help,
        nodes: x.nodes.map((n) => ({ target: n.target.join(' '), summary: n.failureSummary?.split('\n').slice(0, 3).join(' ') })),
        count: x.nodes.length,
      }))
      // Against the set viewport: phone emulation widens window.innerWidth to fit wide content.
      const width = p.viewportSize()!.width
      const overflow = await p.evaluate((w) => document.documentElement.scrollWidth - w, width)
      // What sticks out, when something does (deepest elements first).
      const wide = overflow > 0
        ? await p.evaluate((w) => [...document.querySelectorAll('body *')]
          .filter((el) => el.getBoundingClientRect().right > w + 1 && !el.closest('.overflow-x-auto, .overflow-hidden'))
          .filter((el, _, all) => !all.some((o) => o !== el && el.contains(o)))
          .slice(0, 5).map((el) => `${el.tagName.toLowerCase()}.${[...el.classList].slice(0, 4).join('.')} → ${Math.round(el.getBoundingClientRect().right)}px`), width)
        : []
      if (SHOTS && phone) await p.screenshot({ path: `${SHOTS}/${v.name.replace(/[^a-z0-9]+/gi, '-')}.png` })
      if (REPORT) {
        findings.push({ page: v.name, path, phone, who: v.who, overflow, wide, problems })
      } else {
        expect(problems, `accessibility problems on ${path}`).toEqual([])
        expect(overflow, `sideways scrolling on ${path}`).toBeLessThanOrEqual(0)
      }
      await ctx.close()
    })
  }
}

/** Press Tab until `target` has the keyboard focus (fails after `max` presses). */
async function tabTo(p: Page, target: ReturnType<Page['locator']>, max = 80) {
  for (let i = 0; i < max; i++) {
    await p.keyboard.press('Tab')
    if (await target.evaluate((el) => el === document.activeElement).catch(() => false)) {
      // the focus must be visible: the browser's ring or our own
      const ring = await target.evaluate((el) => {
        const s = getComputedStyle(el)
        return s.outlineStyle !== 'none' || s.boxShadow !== 'none' || s.backgroundColor !== getComputedStyle(el.parentElement!).backgroundColor
      })
      expect(ring, 'focus is visible').toBeTruthy()
      return
    }
  }
  throw new Error(`Tab never reached ${target}`)
}

test('keyboard only: skip the menu, sign in, and reach the controls each role needs', async ({ browser }) => {
  const ctx = await browser.newContext()
  const p = await ctx.newPage()

  // The first Tab offers "Skip to content", which moves the focus past the menu.
  await p.goto('/tournaments')
  const skip = p.getByRole('link', { name: 'Skip to content' })
  await expect(skip).toBeAttached() // the page is loaded on demand
  await p.keyboard.press('Tab')
  await expect(skip).toBeFocused()
  await expect(skip).toBeVisible()
  await p.keyboard.press('Enter')
  await expect(p.locator('#main')).toBeFocused()

  // Sign in without the mouse.
  await p.goto('/login')
  await tabTo(p, p.getByLabel('Email'))
  await p.keyboard.type('organizer@arenahub.dev')
  await tabTo(p, p.getByLabel('Password', { exact: true }), 5)
  await p.keyboard.type('arena123')
  await p.keyboard.press('Enter')
  await p.waitForURL(/\/tournaments$/)

  // The organizer opens a fixture's controls from the keyboard.
  await p.goto('/tournaments/1?tab=fixtures')
  const manage = p.getByRole('button', { name: 'Manage' }).first()
  await tabTo(p, manage, 150)
  await p.keyboard.press('Enter')
  await expect(p.getByRole('button', { name: 'Close' }).first()).toHaveAttribute('aria-expanded', 'true')
  await tabTo(p, p.getByLabel('Scorer').first(), 10)

  // Reviewing a team: Approve is reachable.
  await p.goto('/tournaments/3?tab=teams')
  await tabTo(p, p.getByRole('button', { name: 'Approve' }).first(), 150)

  // The tournament tabs move with the arrow keys.
  await p.goto('/tournaments/1')
  const tabs = p.getByRole('tab')
  await tabs.first().focus()
  await p.keyboard.press('ArrowRight')
  await expect(tabs.nth(1)).toBeFocused()
  await ctx.close()

  // The scorer reaches "Start match" (not pressed: the other browser tests use this match).
  const ctx2 = await browser.newContext()
  const s = await ctx2.newPage()
  await s.goto('/login')
  await s.getByLabel('Email').fill('scorer@arenahub.dev')
  await s.getByLabel('Password', { exact: true }).fill('arena123')
  await s.getByRole('button', { name: /^sign in$/i }).click()
  await s.waitForURL(/\/tournaments$/)
  await s.goto(`/scorer/matches/${ids.scheduledMatch}`)
  await tabTo(s, s.getByRole('button', { name: 'Start match' }), 60)
  await ctx2.close()
})
