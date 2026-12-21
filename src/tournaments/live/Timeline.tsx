import type { MatchEvent, MatchLive } from '@/lib/api'
import { cn } from '@/lib/utils'
import type { PendingEvent } from './useEventQueue'
import { kindLabel, teamName } from './score'
import { ballMark } from './cricketLive'

type Row = Pick<MatchEvent, 'kind' | 'minute' | 'voided'> & {
  team_id?: number | null
  player_name?: string | null
  player_id?: number | null
  value?: number
  period?: string | null
}

/**
 * A match's events, newest first. The scorer console also shows undone events (struck through)
 * and events still waiting to be sent from that phone; the public page shows only what counts.
 */
export function Timeline({ m, pending = [], showUndone = false }: { m: MatchLive; pending?: PendingEvent[]; showUndone?: boolean }) {
  const stored = [...m.events].reverse().filter((e) => showUndone || !e.voided)
  if (!stored.length && !pending.length) return null
  return (
    <section className="flex flex-col gap-2" aria-label="Timeline">
      <h2 className="display border-b-2 border-foreground pb-1 text-3xl">Timeline</h2>
      <ol className="flex flex-col">
        {[...pending].reverse().map((p) => (
          <TimelineRow key={p.client_id} m={m} e={{ ...p, minute: p.minute ?? null, voided: false }} waiting />
        ))}
        {stored.map((e) => (
          <TimelineRow key={e.id} m={m} e={e} />
        ))}
      </ol>
    </section>
  )
}

const MARK: Record<string, string> = { yellow: 'bg-yellow-400', red: 'bg-red-600' }

function TimelineRow({ m, e, waiting }: { m: MatchLive; e: Row; waiting?: boolean }) {
  const player = e.player_name ?? [...m.home_players, ...m.away_players].find((p) => p.id === e.player_id)?.name
  const isPeriod = e.kind === 'period'
  const spec = m.rules?.kinds.find((k) => k.kind === e.kind)
  const scores = spec?.scores
  const cricket = m.rules?.key === 'cricket'
  return (
    <li
      className={cn(
        'flex items-center gap-3 border-b border-foreground/15 py-2.5 text-sm',
        e.voided && 'opacity-40',
        waiting && 'opacity-60',
        isPeriod && 'bg-foreground/5',
      )}
    >
      <span className="w-10 shrink-0 font-mono text-xs tabular-nums opacity-70">
        {e.minute == null ? '' : cricket ? ballNumber(e.minute, Boolean(spec?.legal_ball)) : `${e.minute}′`}
      </span>
      {MARK[e.kind] ? <span className={cn('h-4 w-3 shrink-0 rounded-[2px]', MARK[e.kind])} aria-hidden /> : null}
      {scores ? <span className="size-2.5 shrink-0 rounded-full bg-primary" aria-hidden /> : null}
      <span className={cn('flex-1', e.voided && 'line-through')}>
        {isPeriod ? (
          <strong className="uppercase">{e.period}</strong>
        ) : (
          <>
            {cricket ? <strong>{cricketLabel(e.kind, e.value ?? 0)}</strong> : <strong>{kindLabel(m.rules, e.kind)}</strong>}
            {!cricket && e.value && e.value > 1 ? ` +${e.value}` : ''} · {teamName(m, e.team_id)}
            {player ? ` · ${player}` : ''}
          </>
        )}
      </span>
      {waiting ? <span className="font-mono text-[10px] uppercase tracking-widest">waiting to send</span> : null}
      {e.voided ? <span className="font-mono text-[10px] uppercase tracking-widest">undone</span> : null}
    </li>
  )
}

/**
 * Cricket marks a ball by over and ball: the 1st ball is 0.1, the 6th 0.6, the 7th 1.1. `balls` is
 * the innings' legal balls after this event; a wide or no-ball belongs to the ball still to come.
 */
function ballNumber(balls: number, legal: boolean) {
  const n = legal ? balls : balls + 1
  return `${Math.floor((n - 1) / 6)}.${((n - 1) % 6) + 1}`
}

function cricketLabel(kind: string, value: number) {
  if (kind === 'run') return value === 0 ? 'Dot ball' : value === 1 ? '1 run' : value === 4 ? 'Four' : value === 6 ? 'Six' : `${value} runs`
  if (kind === 'wicket') return 'Wicket'
  return ballMark(kind, value)
}
