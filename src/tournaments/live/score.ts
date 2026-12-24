import type { EventInput, MatchLive, SportRules } from '@/lib/api'

/** The score including events still waiting to be sent from this device. */
export function scoreWith(m: MatchLive, pending: EventInput[]): [number, number] {
  let home = m.home_score ?? 0
  let away = m.away_score ?? 0
  for (const e of pending) {
    const spec = m.rules?.kinds.find((k) => k.kind === e.kind)
    if (!spec?.scores || e.team_id == null) continue
    const toHome = (e.team_id === m.home_team?.id) !== spec.for_opponent
    if (toHome) home += e.value ?? 1
    else away += e.value ?? 1
  }
  return [home, away]
}

export function kindLabel(rules: SportRules | null, kind: string): string {
  return rules?.kinds.find((k) => k.kind === kind)?.label ?? kind
}

/** Football counts the 1st minute as 0:00–0:59. */
export function minuteAt(seconds: number | null): number | null {
  return seconds === null ? null : Math.floor(seconds / 60) + 1
}

export function teamName(m: MatchLive, teamId: number | null | undefined): string {
  if (teamId == null) return ''
  return teamId === m.home_team?.id ? m.home_team.name : teamId === m.away_team?.id ? m.away_team.name : ''
}
