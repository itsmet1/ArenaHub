import { Link } from 'react-router-dom'
import { motion } from 'motion/react'
import { Trophy } from 'lucide-react'
import type { Match } from '@/lib/api'
import { cn } from '@/lib/utils'
import { inningsText, isCricketMatch } from './cricket'
import { slotName } from './groups'

const ROW = 'h-9' // one team row; every match is exactly two rows so columns align

function TeamRow({ m, side }: { m: Match; side: 'home' | 'away' }) {
  const team = side === 'home' ? m.home_team : m.away_team
  const score = side === 'home' ? m.home_score : m.away_score
  const wickets = side === 'home' ? m.home_wickets : m.away_wickets
  const from = side === 'home' ? m.home_from : m.away_from
  const done = m.status === 'completed'
  const inPlay = m.status === 'live' || m.status === 'finished'
  const won = Boolean(team && done && m.winner_team_id === team.id)
  const lost = Boolean(team && done && !m.is_bye && !won)
  return (
    <div
      className={cn(
        ROW,
        'flex items-center justify-between gap-3 border px-3 text-[13px] font-bold uppercase transition-colors',
        won ? 'border-primary bg-primary text-primary-foreground' : 'border-background/40 bg-foreground',
        !team && 'border-dashed border-background/20',
      )}
    >
      <span className={cn('truncate', !team && 'font-normal opacity-60', lost && 'opacity-60')}>
        {team ? team.name : from ? slotName(from) : m.is_bye ? 'Bye' : 'TBD'}
      </span>
      {team && (done || inPlay) && !m.is_bye ? <span className={cn('font-mono', inPlay && 'text-primary-ink')}>{isCricketMatch(m) ? inningsText(score, wickets) : (score ?? 0)}</span> : null}
    </div>
  )
}

function MatchBox({ m }: { m: Match }) {
  // Read as "Match page: Civil 2, Arts 1": the link's name is what it shows (WCAG label in name).
  const rows = (
    <>
      <TeamRow m={m} side="home" />
      <span className="sr-only">, </span>
      <TeamRow m={m} side="away" />
      {m.status === 'live' ? (
        <span className="absolute -right-1 -top-1 size-2.5 animate-blink rounded-full bg-primary" aria-label="Live" />
      ) : null}
    </>
  )
  if (m.is_bye || !(m.home_team || m.away_team)) return <div className="relative flex flex-col gap-px">{rows}</div>
  return (
    <Link
      to={`/matches/${m.id}`}
      className="relative flex flex-col gap-px outline-offset-2 transition-opacity hover:opacity-80"
    >
      <span className="sr-only">Match page: </span>
      {rows}
    </Link>
  )
}

/** Knockout bracket: one column per round. Later rounds sit centred between the matches that feed them. */
export function BracketView({ matches, champion }: { matches: Match[]; champion: string | null }) {
  const rounds = new Map<number, Match[]>()
  for (const m of matches) rounds.set(m.round, [...(rounds.get(m.round) ?? []), m])
  const ordered = [...rounds.entries()].sort(([a], [b]) => a - b).map(([, ms]) => ms.sort((a, b) => a.position - b.position))

  return (
    <div className="relative overflow-x-auto border-2 border-foreground bg-foreground p-4 text-background md:p-6">
      <div className="flex min-w-max gap-8">
        {ordered.map((round, r) => (
          <div key={round[0].round} className="flex w-56 flex-col">
            <span className="mb-4 font-mono text-[10px] uppercase tracking-widest opacity-60">{round[0].round_name}</span>
            {/* justify-around + equal-height items = each match centred between its two feeders */}
            <div className="flex flex-1 flex-col justify-around">
              {round.map((m, i) => (
                <motion.div
                  key={m.id}
                  className="py-2"
                  initial={{ opacity: 0, x: -12 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ duration: 0.4, delay: r * 0.12 + i * 0.03 }}
                >
                  <MatchBox m={m} />
                </motion.div>
              ))}
            </div>
          </div>
        ))}
        <div className="flex w-56 flex-col">
          <span className="mb-4 font-mono text-[10px] uppercase tracking-widest text-primary-ink">Champion</span>
          <div className="flex flex-1 flex-col justify-center">
            <div
              className={cn(
                'flex flex-col items-center gap-2 border-2 p-6 text-center',
                champion ? 'border-primary bg-primary text-primary-foreground' : 'border-dashed border-background/30',
              )}
            >
              <Trophy className="size-6" aria-hidden />
              <span className="display text-4xl">{champion ?? '???'}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
