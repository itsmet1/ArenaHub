import type { Match } from '@/lib/api'

const PLACE: Record<number, string> = { 1: 'winner', 2: 'runner-up', 3: '3rd', 4: '4th' }

/** "A1" → "Group A winner", "B2" → "Group B runner-up". */
export const slotName = (code: string) => `Group ${code[0]} ${PLACE[Number(code.slice(1))] ?? `#${code.slice(1)}`}`

/** A side's team, or where its slot is filled from while the groups are still being played. */
export function sideName(m: Match, side: 'home' | 'away'): string {
  const team = side === 'home' ? m.home_team : m.away_team
  const from = side === 'home' ? m.home_from : m.away_from
  return team?.name ?? (from ? slotName(from) : 'TBD')
}

/** "Group A · Matchday 2" for group matches, plain round name otherwise. */
export const roundLabel = (m: Match) => (m.group_label ? `Group ${m.group_label} · ${m.round_name}` : m.round_name)
