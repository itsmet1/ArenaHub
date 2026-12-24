import type { EventInput, MatchEvent, MatchLive } from '@/lib/api'
import { oversText } from '../cricket'

export type Side = 'home' | 'away'
export const FIRST_INNINGS = '1st innings'
export const INNINGS_BREAK = 'Innings break'
export const SECOND_INNINGS = '2nd innings'

export type Figures = { runs: number; wickets: number; balls: number }

type Delivery = Pick<MatchEvent, 'kind' | 'value'> & { team_id?: number | null }

const other = (side: Side): Side => (side === 'home' ? 'away' : 'home')

/** Every delivery that counts, stored ones first, then those still waiting to be sent. */
function deliveries(m: MatchLive, pending: EventInput[]): Delivery[] {
  return [
    ...m.events.filter((e) => !e.voided && e.kind !== 'period'),
    ...pending.filter((e) => e.kind !== 'period').map((e) => ({ kind: e.kind, value: e.value ?? 1, team_id: e.team_id })),
  ]
}

/**
 * The live state of a cricket match on this phone, including balls still waiting to be sent:
 * each side's runs/wickets/balls, who batted first, who is batting now and the current over.
 */
export function cricketState(m: MatchLive, pending: EventInput[], chosenOpener: Side) {
  const kinds = m.rules?.kinds ?? []
  const spec = (kind: string) => kinds.find((k) => k.kind === kind)
  const sideOf = (teamId: number | null | undefined): Side | null =>
    teamId === m.home_team?.id ? 'home' : teamId === m.away_team?.id ? 'away' : null

  const figures: Record<Side, Figures> = { home: { runs: 0, wickets: 0, balls: 0 }, away: { runs: 0, wickets: 0, balls: 0 } }
  const all = deliveries(m, pending)
  for (const d of all) {
    const side = sideOf(d.team_id)
    const k = spec(d.kind)
    if (!side || !k) continue
    if (k.scores) figures[side].runs += d.value ?? 0
    if (k.legal_ball) figures[side].balls += 1
    if (k.wicket) figures[side].wickets += 1
  }

  const firstBall = all.find((d) => sideOf(d.team_id))
  const battedFirst: Side | null = firstBall ? sideOf(firstBall.team_id) : null
  const period = [...pending].reverse().find((e) => e.kind === 'period')?.period ?? m.period ?? FIRST_INNINGS
  const innings: 1 | 2 | 'break' = period === SECOND_INNINGS ? 2 : period === INNINGS_BREAK ? 'break' : 1
  const opener = battedFirst ?? chosenOpener
  const batting: Side = innings === 2 ? other(opener) : opener

  // The current over: the batting side's deliveries since its last completed over.
  const mine = all.filter((d) => sideOf(d.team_id) === batting)
  let legal = 0
  let start = 0
  mine.forEach((d, i) => {
    if (spec(d.kind)?.legal_ball) {
      legal += 1
      if (legal % 6 === 0) start = i + 1
    }
  })
  const over = mine.slice(start).map((d) => ballMark(d.kind, d.value ?? 0))

  const quota = (m.overs_per_innings ?? 20) * 6
  const now = figures[batting]
  const target = innings === 2 ? figures[opener].runs + 1 : null
  const chased = target !== null && now.runs >= target
  const done = now.wickets >= 10 || now.balls >= quota || chased
  return { figures, battedFirst, innings, batting, over, quota, target, inningsOver: done, chased }
}

/** How a delivery is written in an over: "•" a dot, "4", "W", "Wd", "Nb+2", "2b". */
export function ballMark(kind: string, value: number): string {
  if (kind === 'wicket') return 'W'
  if (kind === 'wide') return value > 1 ? `Wd+${value - 1}` : 'Wd'
  if (kind === 'no_ball') return value > 1 ? `Nb+${value - 1}` : 'Nb'
  if (kind === 'bye') return `${value}b`
  return value === 0 ? '•' : String(value)
}

/** "17/1 (1.0)". */
export const scoreText = (f: Figures) => `${f.runs}/${f.wickets} (${oversText(f.balls)})`
