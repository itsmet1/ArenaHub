import { useEffect } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowUpRight, CalendarClock, MapPin, Radio, Trophy } from 'lucide-react'
import { api, ApiError, matchesApi, type MatchLive } from '@/lib/api'
import { formatMatchClock, useMatchClock } from '@/lib/matchClock'
import { cn } from '@/lib/utils'
import { Container, Loading, StatusBadge, formatWhen } from '@/app/kit'
import { ErrorBar, LiveBadge, Page, Tag, usePoll } from '@/app/ui'
import { Player } from '@/streaming/Player'
import { Timeline } from '../live/Timeline'
import { ConfirmResult } from '../live/ConfirmResult'
import { inningsText, isCricketMatch, oversText, scoreLine } from '../cricket'
import { roundLabel, sideName } from '../groups'
import { cricketState } from '../live/cricketLive'

/** /matches/:id — anyone can follow a match: live score, clock, timeline and its stream. */
export function MatchPage() {
  const id = Number(useParams().id)
  const { data: m, error, refresh } = usePoll(() => matchesApi.live(id), 5000, [id], [`match:${id}`])
  // Streams showing this fixture ("channels" fires when one goes on/off air or its overlay changes).
  const { data: channels, refresh: refreshStreams } = usePoll(
    () => (m ? api.listChannels({ tournamentId: m.tournament_id }) : Promise.resolve([])),
    30_000,
    [m?.tournament_id],
    ['channels'],
  )
  const streams = (channels ?? []).filter((c) => c.match?.id === id)
  const stream = streams.find((c) => c.status.live) ?? streams[0]

  useEffect(() => {
    if (!m) return
    const score = m.status === 'scheduled' ? 'vs' : scoreLine(m)
    document.title = `${m.status === 'live' ? '● ' : ''}${sideName(m, 'home')} ${score} ${sideName(m, 'away')} — ArenaHub`
  }, [m])

  if (error instanceof ApiError && error.status === 404) {
    return (
      <Page>
        <Container>
          <Tag>404</Tag>
          <h1 className="display text-7xl">No such match</h1>
          <Link to="/tournaments" className="w-fit border-2 border-foreground px-6 py-3 font-mono text-xs font-bold uppercase tracking-widest hover:bg-foreground hover:text-background">
            All tournaments
          </Link>
        </Container>
      </Page>
    )
  }
  if (!m) {
    return (
      <Page>
        <Container>{error ? <ErrorBar>{error.message}</ErrorBar> : <Loading label="Loading match" />}</Container>
      </Page>
    )
  }

  return (
    <Page>
      <Container className="max-w-5xl">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link
            to={`/tournaments/${m.tournament_id}?tab=fixtures`}
            className="flex items-center gap-1 font-mono text-xs font-bold uppercase tracking-widest hover:text-primary-ink"
          >
            <Trophy className="size-3.5" aria-hidden /> {m.tournament_name} · {roundLabel(m)}
          </Link>
          {m.can_score && m.status !== 'completed' ? (
            <Link
              to={`/scorer/matches/${m.id}`}
              className="flex items-center gap-1.5 border-2 border-foreground px-3 py-2 font-mono text-xs font-bold uppercase tracking-widest transition-colors hover:bg-foreground hover:text-background"
            >
              <Radio className="size-3.5" aria-hidden /> Open live console
            </Link>
          ) : null}
        </div>

        <Scoreboard m={m} />

        {m.can_confirm && m.status === 'finished' ? (
          <ConfirmResult
            match={m}
            knockout={m.knockout}
            streams={streams}
            onDone={() => {
              void refresh()
              void refreshStreams()
            }}
          />
        ) : null}

        <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm opacity-80">
          <span className="flex items-center gap-1.5">
            <CalendarClock className="size-4" aria-hidden /> {formatWhen(m.scheduled_at)}
          </span>
          <span className="flex items-center gap-1.5">
            <MapPin className="size-4" aria-hidden /> {m.venue || 'Venue TBA'}
          </span>
        </div>

        {stream ? (
          <section className="flex flex-col gap-3" aria-label="Stream">
            <div className="flex items-center justify-between">
              <h2 className="display text-3xl">Watch</h2>
              <Link to={`/live/${stream.slug}`} className="flex items-center gap-1 font-mono text-xs font-bold uppercase tracking-widest hover:text-primary-ink">
                {stream.title} <ArrowUpRight className="size-3.5" aria-hidden />
              </Link>
            </div>
            <Player channel={stream} />
          </section>
        ) : null}

        <Timeline m={m} />
        {m.status === 'scheduled' ? (
          <p className="border-2 border-dashed border-foreground/40 p-4 text-sm opacity-80">
            Not started yet. Goals, cards and periods appear here as the scorer records them — no need to reload.
          </p>
        ) : null}
      </Container>
    </Page>
  )
}

function Scoreboard({ m }: { m: MatchLive }) {
  const seconds = useMatchClock(m.clock_seconds, m.clock_running)
  const started = m.status !== 'scheduled'
  const done = m.status === 'completed'
  const cricket = isCricketMatch(m)
  const over = cricket && m.status === 'live' ? cricketState(m, [], 'home').over : []
  const knockoutDraw = done && m.knockout && m.home_score === m.away_score
  const showClock = m.status === 'live' && m.rules?.uses_clock && seconds !== null && (m.clock_running || seconds > 0)

  const team = (side: 'home' | 'away') => {
    const t = side === 'home' ? m.home_team : m.away_team
    const won = done && t != null && m.winner_team_id === t.id
    const [runs, wickets, balls] = side === 'home' ? [m.home_score, m.home_wickets, m.home_balls] : [m.away_score, m.away_wickets, m.away_balls]
    return (
      <span className={cn('text-xl font-bold uppercase leading-tight md:text-4xl', side === 'home' && 'text-right', done && !won && 'opacity-50')}>
        {sideName(m, side)}
        {cricket && started && !m.no_result ? (
          <span className="block font-mono text-sm tracking-widest opacity-80" data-testid={`innings-${side}`}>
            {inningsText(runs, wickets)}
            {balls != null ? ` (${oversText(balls)})` : ''}
          </span>
        ) : null}
        {won && knockoutDraw && !cricket ? <span className="block font-mono text-[10px] tracking-widest text-primary-ink">won on penalties</span> : null}
      </span>
    )
  }

  return (
    <section aria-label="Scoreboard" className="flex flex-col gap-4 bg-foreground p-5 text-background md:p-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        {m.status === 'live' ? <LiveBadge live /> : <StatusBadge status={m.status}>{done ? (cricket ? 'Result' : 'Full time') : undefined}</StatusBadge>}
        <span className="flex items-center gap-3 font-mono text-xs uppercase tracking-widest">
          {m.period ? <span>{m.period}</span> : null}
          {showClock ? (
            <span className="bg-primary px-2 py-1 text-sm font-bold tabular-nums text-primary-foreground" data-testid="match-clock">
              {formatMatchClock(seconds)}
            </span>
          ) : null}
        </span>
      </div>
      <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-4">
        {team('home')}
        <span
          className={cn('display px-2 text-7xl tabular-nums md:text-9xl', started ? 'text-primary-ink' : 'text-4xl opacity-60 md:text-6xl')}
          aria-live="polite"
          data-testid="match-score"
        >
          {started ? scoreLine(m) : 'VS'}
        </span>
        {team('away')}
      </div>
      {m.live_text ? (
        <p className="font-mono text-sm font-bold uppercase tracking-widest text-primary-ink" data-testid="live-text">
          {m.live_text}
        </p>
      ) : null}
      {cricket && m.status === 'live' && over.length ? (
        <ol className="flex flex-wrap items-center gap-1.5" aria-label="This over">
          <li className="font-mono text-[10px] uppercase tracking-widest opacity-60">This over</li>
          {over.map((mark, i) => (
            <li
              key={i}
              className={cn(
                'min-w-8 border border-background/40 px-1.5 py-0.5 text-center font-mono text-xs font-bold',
                mark === 'W' && 'border-primary bg-primary text-primary-foreground',
                (mark === '4' || mark === '6') && 'bg-background text-foreground',
              )}
            >
              {mark}
            </li>
          ))}
        </ol>
      ) : null}
      {m.result_text ? (
        <p className="font-mono text-sm font-bold uppercase tracking-widest text-primary-ink" data-testid="result-text">
          {m.result_text}
        </p>
      ) : null}
      {m.status === 'finished' ? (
        <p className="font-mono text-xs uppercase tracking-widest opacity-80">
          {cricket ? 'Match over' : 'Final whistle'} · the organizer is confirming the result
        </p>
      ) : null}
    </section>
  )
}
