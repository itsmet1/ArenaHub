import { useState, type ReactNode } from 'react'
import { X } from 'lucide-react'
import type { EventInput, MatchLive } from '@/lib/api'
import { cn } from '@/lib/utils'
import { Segmented } from '@/app/ui'
import { oversText } from '../cricket'
import { INNINGS_BREAK, SECOND_INNINGS, cricketState, scoreText, type Side } from './cricketLive'

type Extra = 'wide' | 'no_ball' | 'bye'

const EXTRAS: Record<Extra, { title: string; options: { value: number; label: string }[] }> = {
  wide: { title: 'Wide', options: [1, 2, 3, 4, 5].map((v) => ({ value: v, label: v === 1 ? 'Wd' : `Wd +${v - 1}` })) },
  no_ball: { title: 'No-ball · runs off the bat', options: [1, 2, 3, 4, 5, 6, 7].map((v) => ({ value: v, label: v === 1 ? 'Nb' : `Nb +${v - 1}` })) },
  bye: { title: 'Byes / leg byes', options: [1, 2, 3, 4].map((v) => ({ value: v, label: `${v} bye${v > 1 ? 's' : ''}` })) },
}

/**
 * The cricket scoring pad: one tap per delivery for the side batting now. Runs 0–6 and a wicket
 * are one tap; wides, no-balls and byes ask how many runs. The innings switch follows the score:
 * when 10 wickets fall, the overs run out or the chase is won, the pad says so.
 */
export function CricketPad({
  m,
  pending,
  disabled,
  onBall,
  onPeriod,
}: {
  m: MatchLive
  pending: EventInput[]
  disabled: boolean
  onBall: (kind: string, side: Side, value: number, ballsAfter: number) => void
  onPeriod: (name: string) => void
}) {
  const [opener, setOpener] = useState<Side>('home')
  const [extra, setExtra] = useState<Extra | null>(null)
  const s = cricketState(m, pending, opener)
  const team = (side: Side) => (side === 'home' ? m.home_team : m.away_team)
  const name = team(s.batting)?.name ?? ''
  const now = s.figures[s.batting]
  const ball = (kind: string, value: number, legal: boolean) => onBall(kind, s.batting, value, now.balls + (legal ? 1 : 0))
  const blocked = disabled || s.innings === 'break' || s.inningsOver

  return (
    <section className="flex flex-col gap-3" aria-label="Cricket scoring">
      {s.innings === 1 && !s.battedFirst ? (
        <div className="flex flex-col gap-2">
          <span className="font-mono text-xs uppercase tracking-widest opacity-70">Who bats first?</span>
          <Segmented<Side>
            label="Batting first"
            value={opener}
            onChange={setOpener}
            options={[
              { value: 'home', label: m.home_team?.name ?? 'Home' },
              { value: 'away', label: m.away_team?.name ?? 'Away' },
            ]}
          />
        </div>
      ) : null}

      <div className="flex flex-wrap items-end justify-between gap-2 border-2 border-foreground p-3">
        <div className="flex flex-col">
          <span className="font-mono text-[10px] uppercase tracking-widest opacity-60">
            {s.innings === 'break' ? 'Innings break' : `${s.innings === 2 ? '2nd' : '1st'} innings · batting`}
          </span>
          <span className="text-lg font-bold uppercase">{name}</span>
        </div>
        <span className="display text-4xl tabular-nums" data-testid="console-innings">
          {scoreText(now)}
        </span>
        {s.target !== null ? (
          <span className="w-full font-mono text-xs uppercase tracking-widest" data-testid="console-target">
            {s.chased
              ? `Target ${s.target} reached`
              : `Target ${s.target} · need ${s.target - now.runs} from ${s.quota - now.balls} balls`}
          </span>
        ) : null}
        <ol className="flex w-full flex-wrap gap-1.5" aria-label="This over">
          {s.over.length ? (
            s.over.map((mark, i) => (
              <li
                key={i}
                className={cn(
                  'min-w-8 border border-foreground px-1.5 py-0.5 text-center font-mono text-xs font-bold',
                  mark === 'W' && 'bg-primary text-primary-foreground',
                  (mark === '4' || mark === '6') && 'bg-foreground text-background',
                )}
              >
                {mark}
              </li>
            ))
          ) : (
            <li className="font-mono text-[10px] uppercase tracking-widest opacity-50">New over · {oversText(now.balls)}</li>
          )}
        </ol>
      </div>

      {s.inningsOver && s.innings !== 'break' ? (
        <p className="border-2 border-primary p-3 text-sm" role="status">
          <strong>
            {s.chased ? `${name} reached the target.` : now.wickets >= 10 ? `${name} are all out.` : `${name}'s overs are done.`}
          </strong>{' '}
          {s.innings === 1 ? 'Take the innings break, then start the 2nd innings.' : 'Finish the match below.'}
        </p>
      ) : null}

      <div className="grid grid-cols-3 gap-2">
        {[0, 1, 2, 3, 4, 6].map((runs) => (
          <PadKey key={runs} strong={runs === 4 || runs === 6} disabled={blocked} label={runs === 0 ? `Dot ball for ${name}` : `${runs} runs for ${name}`} onClick={() => ball('run', runs, true)}>
            {runs === 0 ? '•' : runs}
          </PadKey>
        ))}
      </div>
      <div className="grid grid-cols-4 gap-2">
        <PadKey disabled={blocked} label={`Wide for ${name}`} onClick={() => setExtra('wide')}>
          Wd
        </PadKey>
        <PadKey disabled={blocked} label={`No-ball for ${name}`} onClick={() => setExtra('no_ball')}>
          Nb
        </PadKey>
        <PadKey disabled={blocked} label={`Byes for ${name}`} onClick={() => setExtra('bye')}>
          Bye
        </PadKey>
        <PadKey wicket disabled={blocked} label={`Wicket for ${name}`} onClick={() => ball('wicket', 1, true)}>
          W
        </PadKey>
      </div>

      <div className="flex flex-wrap gap-2">
        {s.innings === 1 ? (
          <PeriodKey disabled={disabled || !s.battedFirst} onClick={() => onPeriod(INNINGS_BREAK)}>
            End 1st innings
          </PeriodKey>
        ) : null}
        {s.innings !== 2 ? (
          <PeriodKey disabled={disabled || !s.battedFirst} onClick={() => onPeriod(SECOND_INNINGS)}>
            Start 2nd innings
          </PeriodKey>
        ) : null}
      </div>

      {extra ? (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-foreground/60 md:items-center" role="dialog" aria-modal="true" aria-label={EXTRAS[extra].title} onClick={() => setExtra(null)}>
          <div className="flex w-full max-w-md flex-col gap-3 bg-background p-4" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between">
              <span className="font-mono text-xs font-bold uppercase tracking-widest">
                {EXTRAS[extra].title} · {name}
              </span>
              <button type="button" aria-label="Cancel" onClick={() => setExtra(null)} className="hover:text-primary-ink">
                <X className="size-5" aria-hidden />
              </button>
            </div>
            <div className="grid grid-cols-3 gap-2">
              {EXTRAS[extra].options.map((o) => (
                <PadKey
                  key={o.value}
                  label={o.label}
                  onClick={() => {
                    ball(extra, o.value, extra === 'bye')
                    setExtra(null)
                  }}
                >
                  {o.label}
                </PadKey>
              ))}
            </div>
          </div>
        </div>
      ) : null}
    </section>
  )
}

function PadKey({ children, onClick, label, strong, wicket, disabled }: { children: ReactNode; onClick: () => void; label: string; strong?: boolean; wicket?: boolean; disabled?: boolean }) {
  return (
    <button
      type="button"
      aria-label={label}
      disabled={disabled}
      onClick={onClick}
      className={cn(
        'flex min-h-14 items-center justify-center border-2 border-foreground font-mono text-xl font-bold uppercase transition-colors active:scale-[0.98] disabled:opacity-30',
        strong && 'bg-foreground text-background hover:bg-primary hover:text-primary-foreground',
        wicket && 'border-primary bg-primary text-primary-foreground hover:bg-foreground hover:text-background',
        !strong && !wicket && 'hover:bg-foreground hover:text-background',
      )}
    >
      {children}
    </button>
  )
}

function PeriodKey({ children, onClick, disabled }: { children: ReactNode; onClick: () => void; disabled: boolean }) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className="flex-1 border-2 border-foreground px-3 py-3 font-mono text-[11px] font-bold uppercase tracking-widest transition-colors hover:bg-foreground hover:text-background disabled:opacity-30"
    >
      {children}
    </button>
  )
}
