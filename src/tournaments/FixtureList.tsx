import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { AnimatePresence, motion } from 'motion/react'
import { CalendarClock, MapPin, Radio, Settings2, UserRound, X } from 'lucide-react'
import { api, matchesApi, usersApi, type Channel, type Match, type User } from '@/lib/api'
import { cn } from '@/lib/utils'
import { Empty, StatusBadge, formatWhen, fromInputDateTime, toInputDateTime } from '@/app/kit'
import { Btn, ErrorBar, Field, inputCls, usePoll } from '@/app/ui'
import { ResultForm } from './ResultForm'
import { isCricketMatch, scoreLine } from './cricket'
import { sideName } from './groups'
import { ConfirmResult } from './live/ConfirmResult'

/** e.g. "GMT+6": the zone kick-offs are entered in (stored with this offset, shown to viewers in theirs). */
function localZone() {
  const part = new Intl.DateTimeFormat([], { timeZoneName: 'short' }).formatToParts(new Date()).find((p) => p.type === 'timeZoneName')
  return part?.value ?? 'local'
}

function ScheduleForm({ match, scorers, onSaved }: { match: Match; scorers: User[]; onSaved: () => void }) {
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
      <Field label="Kick-off" hint={`Your local time (${localZone()})`}>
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
  manage,
  open,
  onToggle,
  scorers,
  onChange,
  streams,
}: {
  m: Match
  manage: boolean
  open: boolean
  onToggle: () => void
  scorers: User[]
  onChange: () => void
  streams: Channel[]
}) {
  const live = streams.find((c) => c.status.live)
  const stream = live ?? streams[0]
  const done = m.status === 'completed'
  const homeWon = done && m.winner_team_id != null && m.winner_team_id === m.home_team?.id
  const awayWon = done && m.winner_team_id != null && m.winner_team_id === m.away_team?.id
  const cricket = isCricketMatch(m)
  const knockout = m.knockout
  const penalties = done && knockout && !cricket && m.home_score === m.away_score
  const ready = Boolean(m.home_team && m.away_team)
  const inPlay = m.status === 'live' || m.status === 'finished'

  return (
    <li className={cn('border-2 border-foreground transition-colors', open && 'bg-foreground/5')}>
      <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-3 px-4 py-4 md:px-6">
        <span className={cn('truncate text-right text-lg font-bold uppercase md:text-xl', done && !homeWon && 'opacity-60')}>
          {sideName(m, 'home')}
        </span>
        <Link
          to={`/matches/${m.id}`}
          // The name holds what the link shows (the score, or VS): "Match page: Mech 2–1 Arts".
          aria-label={`Match page: ${sideName(m, 'home')} ${done || inPlay ? scoreLine(m) : 'vs'} ${sideName(m, 'away')}`}
          className={cn(
            'display relative min-w-24 px-3 py-1 text-center text-3xl transition-colors md:text-4xl',
            done && 'bg-foreground text-primary-ink hover:bg-primary hover:text-primary-foreground',
            inPlay && 'border-2 border-primary text-primary-ink hover:bg-primary hover:text-primary-foreground',
            !done && !inPlay && 'border-2 border-foreground/30 text-2xl opacity-60 hover:opacity-100 md:text-2xl',
          )}
        >
          {done || inPlay ? scoreLine(m) : 'VS'}
          {m.status === 'live' ? (
            <span className="absolute -right-1.5 -top-1.5 size-3 animate-blink rounded-full bg-primary" aria-hidden />
          ) : null}
        </Link>
        <span className={cn('truncate text-lg font-bold uppercase md:text-xl', done && !awayWon && 'opacity-60')}>
          {sideName(m, 'away')}
        </span>
      </div>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-foreground/15 px-4 py-2.5 text-sm md:px-6">
        {m.group_label ? (
          <span className="border border-foreground px-2 py-0.5 font-mono text-xs font-bold uppercase tracking-widest">Group {m.group_label}</span>
        ) : null}
        <StatusBadge status={m.status}>{done ? (penalties ? 'FT · pens' : cricket ? 'Result' : 'Full time') : undefined}</StatusBadge>
        {m.result_text ? <span className="font-bold">{m.result_text}</span> : null}
        {inPlay && m.live_text ? <span className="font-bold text-primary-ink">{m.live_text}</span> : null}
        <span className="flex items-center gap-1.5 opacity-80">
          <CalendarClock className="size-3.5" aria-hidden /> {formatWhen(m.scheduled_at)}
        </span>
        <span className="flex items-center gap-1.5 opacity-80">
          <MapPin className="size-3.5" aria-hidden /> {m.venue || 'Venue TBA'}
        </span>
        <span className="flex items-center gap-1.5 opacity-80">
          <UserRound className="size-3.5" aria-hidden /> {m.scorer?.name ?? 'No scorer'}
        </span>
        {stream ? (
          <Link
            to={`/live/${stream.slug}`}
            className={cn(
              'flex items-center gap-1.5 px-2 py-0.5 font-mono text-xs font-bold uppercase tracking-widest',
              live ? 'bg-primary text-primary-foreground' : 'border border-foreground/40 hover:bg-foreground hover:text-background',
            )}
          >
            {live ? <span className="size-2 animate-blink rounded-full bg-foreground" aria-hidden /> : <Radio className="size-3.5" aria-hidden />}
            {live ? 'Watch live' : 'Stream'}
          </Link>
        ) : null}
        {manage ? (
          <button
            type="button"
            onClick={onToggle}
            aria-expanded={open}
            className="ml-auto flex items-center gap-1.5 font-mono text-xs font-bold uppercase tracking-widest hover:text-primary-ink"
          >
            {open ? <X className="size-3.5" aria-hidden /> : <Settings2 className="size-3.5" aria-hidden />}
            {open ? 'Close' : 'Manage'}
          </button>
        ) : null}
      </div>
      <AnimatePresence initial={false}>
        {manage && open ? (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            className="overflow-hidden"
          >
            <div className="flex flex-col gap-6 border-t-2 border-foreground px-4 py-5 md:px-6">
              <ScheduleForm match={m} scorers={scorers} onSaved={onChange} />
              <div className="flex flex-col gap-4 border-t border-dashed border-foreground/40 pt-5">
                {ready && !done ? (
                  <Link
                    to={`/scorer/matches/${m.id}`}
                    className="flex w-fit items-center gap-1.5 border-2 border-foreground px-3 py-2 font-mono text-xs font-bold uppercase tracking-widest transition-colors hover:bg-foreground hover:text-background"
                  >
                    <Radio className="size-3.5" aria-hidden /> {m.status === 'scheduled' ? 'Score live' : 'Open live console'}
                  </Link>
                ) : null}
                {ready && m.status === 'finished' ? (
                  <ConfirmResult match={m} knockout={knockout} streams={streams} onDone={onChange} />
                ) : ready && m.status === 'live' ? (
                  <p className="text-sm opacity-80">Being scored live. Confirm the result here once the scorer finishes.</p>
                ) : ready ? (
                  <ResultForm key={`${m.id}-${m.status}-${m.home_score}-${m.away_score}-${m.home_balls}-${m.away_balls}-${m.no_result}`} match={m} knockout={knockout} onSaved={onChange} />
                ) : (
                  <p className="font-mono text-xs uppercase tracking-widest opacity-60">Result entry opens once both teams are known.</p>
                )}
              </div>
            </div>
          </motion.div>
        ) : null}
      </AnimatePresence>
    </li>
  )
}

const NO_STREAMS: Channel[] = []

/** Fixtures grouped by round. The organizer can schedule, assign scorers and enter results. */
export function FixtureList({
  matches,
  manage,
  onChange,
}: {
  matches: Match[]
  manage: boolean
  onChange: () => void
}) {
  const [open, setOpen] = useState<number | null>(null)
  const [scorers, setScorers] = useState<User[]>([])

  // Streams linked to these fixtures; the live flag follows going on/off air.
  const tid = matches[0]?.tournament_id
  const { data: channels } = usePoll(
    () => (tid ? api.listChannels({ tournamentId: tid }) : Promise.resolve([])),
    60_000,
    [tid],
    ['channels'],
  )
  const streamsByMatch = useMemo(() => {
    const map = new Map<number, Channel[]>()
    for (const c of channels ?? []) if (c.match) map.set(c.match.id, [...(map.get(c.match.id) ?? []), c])
    return map
  }, [channels])

  useEffect(() => {
    if (manage) usersApi.list('scorer').then(setScorers, () => {})
  }, [manage])

  const playable = matches.filter((m) => !m.is_bye)
  if (!playable.length) {
    return <Empty title="No fixtures yet">The organizer generates them after closing registration.</Empty>
  }
  const rounds = new Map<number, Match[]>()
  for (const m of playable) rounds.set(m.round, [...(rounds.get(m.round) ?? []), m])

  return (
    <div className="flex flex-col gap-10">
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
                      manage={manage}
                      open={open === m.id}
                      onToggle={() => setOpen(open === m.id ? null : m.id)}
                      scorers={scorers}
                      streams={streamsByMatch.get(m.id) ?? NO_STREAMS}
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
