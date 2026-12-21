import type { Match } from '@/lib/api'

/** Cricket matches carry their tournament's overs per innings; other sports have null. */
export const isCricketMatch = (m: Pick<Match, 'overs_per_innings'>) => m.overs_per_innings != null

/** 111 balls -> "18.3" (18 overs and 3 balls), the way scorecards write overs. */
export const oversText = (balls: number) => `${Math.floor(balls / 6)}.${balls % 6}`

/** "180/6", or "150" when bowled out (all 10 wickets), or just the runs when wickets are unknown. */
export function inningsText(runs: number | null, wickets: number | null) {
  if (runs == null) return '–'
  return wickets == null || wickets >= 10 ? String(runs) : `${runs}/${wickets}`
}

/** The short score for a fixture box: "NR" for no result, otherwise runs (or goals) a–b. */
export function scoreLine(m: Match) {
  if (m.no_result) return 'NR'
  return `${m.home_score ?? 0}–${m.away_score ?? 0}`
}
