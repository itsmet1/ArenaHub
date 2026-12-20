import { useEffect, useState, type FormEvent } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { CalendarClock, MapPin, Settings2, UserRound, X } from 'lucide-react'
import { matchesApi, tournamentsApi, type Match, type ScorerOption } from '@/lib/api'
import { cn } from '@/lib/utils'
import { Empty, StatusBadge, formatWhen, fromInputDateTime, toInputDateTime } from '@/app/kit'
import { Btn, ErrorBar, Field, inputCls } from '@/app/ui'
import { ResultForm } from './ResultForm'

function ScheduleForm({ match, scorers, onSaved }: { match: Match; scorers: ScorerOption[]; onSaved: () => void }) {
  const [when, setWhen] = useState(toInputDateTime(match.scheduled_at))
  const [venue, setVenue] = useState(match.venue ?? '')
  const [scorer, setScorer] = useState(match.scorer ? String(match.scorer.id) : '')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    setMsg(null)
    try {
      await matchesApi.update(match.id, {
        scheduled_at: fromInputDateTime(when),
        venue: venue.trim() || null,
        scorer_id: scorer ? Number(scorer) : null,
      })
      setMsg('Saved. Captains are notified of time changes.')
      onSaved()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="grid gap-4 md:grid-cols-[1fr_1fr_1fr_auto] md:items-end">
      <Field label="Kick-off">
        <input type="datetime-local" className={inputCls} value={when} onChange={(e) => setWhen(e.target.value)} />
      </Field>
      <Field label="Venue">
        <input className={inputCls} value={venue} maxLength={150} placeholder="Pitch B / Online" onChange={(e) => setVenue(e.target.value)} />
      </Field>
      <Field label="Scorer">
        <select className={inputCls} value={scorer} onChange={(e) => setScorer(e.target.value)}>
          <option value="">Unassigned</option>
          {scorers.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
      </Field>
      <Btn type="submit" variant="solid" disabled={busy}>
        {busy ? 'Saving…' : 'Save'}
      </Btn>
      {msg ? <p className="font-mono text-xs uppercase tracking-widest text-accent md:col-span-4">{msg}</p> : null}
      {error ? (
        <div className="md:col-span-4">
          <ErrorBar>{error}</ErrorBar>
        </div>
      ) : null}
    </form>
  )
}

function MatchRow({
  m,
  knockout,
  manageFixtures,
  canOverrideScores,
  open,
  onToggle,
  scorers,
  onChange,
}: {
  m: Match
  knockout: boolean
  manageFixtures: boolean
  canOverrideScores: boolean
  open: boolean
  onToggle: () => void
  scorers: ScorerOption[]
  onChange: () => void
}) {
  const done = m.status === 'completed'
  const homeWon = done && m.winner_team_id != null && m.winner_team_id === m.home_team?.id
  const awayWon = done && m.winner_team_id != null && m.winner_team_id === m.away_team?.id
  const penalties = done && knockout && m.home_score === m.away_score
  const ready = Boolean(m.home_team && m.away_team)

  return (
    <li className={cn('border-2 border-foreground transition-colors', open && 'bg-foreground/5')}>
      <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-3 px-4 py-4 md:px-6">
        <span className={cn('truncate text-right text-lg font-bold uppercase md:text-xl', done && !homeWon && 'opacity-50')}>
          {m.home_team?.name ?? 'TBD'}
        </span>
        <span
          className={cn(
            'display min-w-24 px-3 py-1 text-center text-3xl md:text-4xl',
            done ? 'bg-foreground text-primary' : 'border-2 border-foreground/30 text-2xl opacity-60 md:text-2xl',
          )}
        >
          {done ? `${m.home_score}–${m.away_score}` : 'VS'}
        </span>
        <span className={cn('truncate text-lg font-bold uppercase md:text-xl', done && !awayWon && 'opacity-50')}>
          {m.away_team?.name ?? 'TBD'}
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-foreground/15 px-4 py-2.5 text-sm md:px-6">
        <StatusBadge status={m.status}>{done ? (penalties ? 'FT · pens' : 'Full time') : 'Scheduled'}</StatusBadge>
        <span className="flex items-center gap-1.5 opacity-80">
          <CalendarClock className="size-3.5" aria-hidden /> {formatWhen(m.scheduled_at)}
        </span>
        <span className="flex items-center gap-1.5 opacity-80">
          <MapPin className="size-3.5" aria-hidden /> {m.venue || 'Venue TBA'}
        </span>
        <span className="flex items-center gap-1.5 opacity-80">
          <UserRound className="size-3.5" aria-hidden /> {m.scorer?.name ?? 'No scorer'}
        </span>
        {manageFixtures ? (
          <button
            type="button"
            onClick={onToggle}
            aria-expanded={open}
            className="ml-auto flex items-center gap-1.5 font-mono text-xs font-bold uppercase tracking-widest hover:text-primary"
          >
            {open ? <X className="size-3.5" aria-hidden /> : <Settings2 className="size-3.5" aria-hidden />}
            {open ? 'Close' : 'Manage'}
          </button>
        ) : null}
      </div>
      <AnimatePresence initial={false}>
        {manageFixtures && open ? (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            className="overflow-hidden"
          >
            <div className="flex flex-col gap-6 border-t-2 border-foreground px-4 py-5 md:px-6">
              <ScheduleForm match={m} scorers={scorers} onSaved={onChange} />
              {canOverrideScores ? <div className="border-t border-dashed border-foreground/40 pt-5">
                {ready ? (
                  <ResultForm key={`${m.id}-${m.status}-${m.home_score}-${m.away_score}`} match={m} knockout={knockout} onSaved={onChange} />
                ) : (
                  <p className="font-mono text-xs uppercase tracking-widest opacity-60">Result entry opens once both teams are known.</p>
                )}
              </div> : null}
            </div>
          </motion.div>
        ) : null}
      </AnimatePresence>
    </li>
  )
}

/** Fixtures grouped by round. Scheduling and score overrides use separate capabilities. */
export function FixtureList({
  tournamentId,
  matches,
  knockout,
  manageFixtures,
  canOverrideScores,
  onChange,
}: {
  tournamentId: number
  matches: Match[]
  knockout: boolean
  manageFixtures: boolean
  canOverrideScores: boolean
  onChange: () => void
}) {
  const [open, setOpen] = useState<number | null>(null)
  const [scorers, setScorers] = useState<ScorerOption[]>([])
  const [scorerError, setScorerError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    if (!manageFixtures) {
      setScorers([])
      setScorerError(null)
      return () => {
        active = false
      }
    }

    tournamentsApi
      .scorers(tournamentId)
      .then((users) => {
        if (active) {
          setScorers(users)
          setScorerError(null)
        }
      })
      .catch((error: unknown) => {
        if (active) {
          setScorerError(error instanceof Error ? error.message : 'Unable to load scorers.')
        }
      })
    return () => {
      active = false
    }
  }, [manageFixtures, tournamentId])

  const playable = matches.filter((m) => !m.is_bye)
  if (!playable.length) {
    return <Empty title="No fixtures yet">A tournament manager generates them after closing registration.</Empty>
  }
  const rounds = new Map<number, Match[]>()
  for (const m of playable) rounds.set(m.round, [...(rounds.get(m.round) ?? []), m])

  return (
    <div className="flex flex-col gap-10">
      {scorerError ? <ErrorBar>{scorerError}</ErrorBar> : null}
      {[...rounds.entries()]
        .sort(([a], [b]) => a - b)
        .map(([round, ms]) => {
          const played = ms.filter((m) => m.status === 'completed').length
          return (
            <section key={round} className="flex flex-col gap-3">
              <div className="flex items-baseline justify-between gap-4 border-b-2 border-foreground pb-2">
                <h3 className="display text-4xl">{ms[0].round_name}</h3>
                <span className="font-mono text-xs uppercase tracking-widest opacity-60">
                  {played}/{ms.length} played
                </span>
              </div>
              <ul className="flex flex-col gap-3">
                {ms
                  .sort((a, b) => a.position - b.position)
                  .map((m) => (
                    <MatchRow
                      key={m.id}
                      m={m}
                      knockout={knockout}
                      manageFixtures={manageFixtures}
                      canOverrideScores={canOverrideScores}
                      open={open === m.id}
                      onToggle={() => setOpen(open === m.id ? null : m.id)}
                      scorers={scorers}
                      onChange={onChange}
                    />
                  ))}
              </ul>
            </section>
          )
        })}
    </div>
  )
}
