import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, CalendarClock, MapPin, Pencil, Radio } from 'lucide-react'
import { can, matchesApi, type AssignedMatch } from '@/lib/api'
import { RequireUser } from '@/app/Gate'
import { Container, Empty, Loading, PageHeader, StatusBadge, ctaCls, formatWhen, useLoad } from '@/app/kit'
import { Btn, ErrorBar, Page } from '@/app/ui'
import { ResultForm } from '../ResultForm'
import { scoreLine } from '../cricket'
import { roundLabel } from '../groups'

export function ScorerMatches() {
  return (
    <RequireUser
      allow={can.score}
      denied={{ title: 'This is the scorer console', text: 'Only users with the Scorer role are assigned matches.' }}
    >
      <Console />
    </RequireUser>
  )
}

type Data = { matches: AssignedMatch[] }

function Console() {
  const { data, error, reload } = useLoad<Data>(async () => ({ matches: await matchesApi.assigned() }), [])

  const todo = data?.matches.filter((m) => m.status !== 'completed') ?? []
  const done = data?.matches.filter((m) => m.status === 'completed') ?? []

  return (
    <Page>
      <Container>
        <PageHeader
          tag="Scorer console"
          title={
            <>
              My <span className="text-primary-ink">matches</span>
            </>
          }
          meta={
            data ? (
              <span className="font-mono text-xs uppercase tracking-widest">
                {todo.length} to score · {done.length} scored
              </span>
            ) : undefined
          }
        />
        {error ? <ErrorBar>{error.message}</ErrorBar> : null}
        {!data && !error ? <Loading /> : null}
        {data ? (
          <>
            <section className="flex flex-col gap-4">
              <h2 className="display border-b-2 border-foreground pb-2 text-4xl">To score</h2>
              {todo.length ? (
                <ul className="grid gap-4 xl:grid-cols-2">
                  {todo.map((m) => (
                    <MatchCard key={m.id} m={m} knockout={m.knockout} onSaved={reload} />
                  ))}
                </ul>
              ) : (
                <Empty title="All caught up">No matches waiting for a result. Organizers assign you from their fixtures.</Empty>
              )}
            </section>
            {done.length ? (
              <section className="flex flex-col gap-4">
                <h2 className="display border-b-2 border-foreground pb-2 text-4xl">Already scored</h2>
                <ul className="grid gap-4 xl:grid-cols-2">
                  {done.map((m) => (
                    <MatchCard key={m.id} m={m} knockout={m.knockout} onSaved={reload} />
                  ))}
                </ul>
              </section>
            ) : null}
          </>
        ) : null}
      </Container>
    </Page>
  )
}

function MatchCard({ m, knockout, onSaved }: { m: AssignedMatch; knockout: boolean; onSaved: () => void }) {
  const [editing, setEditing] = useState(false)
  const done = m.status === 'completed'
  const ready = Boolean(m.home_team && m.away_team)
  return (
    <li className="flex min-w-0 flex-col gap-4 border-2 border-foreground p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <span className="font-mono text-[10px] uppercase tracking-widest opacity-70">
          {m.tournament_name} · {roundLabel(m)}
        </span>
        <StatusBadge status={m.status}>{done ? 'Final' : m.status === 'scheduled' ? 'To score' : undefined}</StatusBadge>
      </div>
      <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm opacity-80">
        <span className="flex items-center gap-1.5">
          <CalendarClock className="size-3.5" aria-hidden /> {formatWhen(m.scheduled_at)}
        </span>
        <span className="flex items-center gap-1.5">
          <MapPin className="size-3.5" aria-hidden /> {m.venue || 'Venue TBA'}
        </span>
      </div>

      {ready && !done ? (
        <Link to={`/scorer/matches/${m.id}`} className={`${ctaCls} w-fit`}>
          <Radio className="size-4" aria-hidden /> {m.status === 'scheduled' ? 'Score live' : 'Open live console'}
        </Link>
      ) : null}

      {!ready ? (
        <p className="font-mono text-xs uppercase tracking-widest opacity-60">Waiting for both teams to be decided.</p>
      ) : m.status === 'live' || m.status === 'finished' ? (
        <p className="text-sm opacity-80">
          {m.status === 'live' ? 'Being scored live.' : 'Finished: waiting for the organizer to confirm.'} The score comes
          from the live console.
        </p>
      ) : done && !editing ? (
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="grid flex-1 grid-cols-[1fr_auto_1fr] items-center gap-3">
            <span className="truncate text-right font-bold uppercase">{m.home_team!.name}</span>
            <span className="display bg-foreground px-3 py-1 text-4xl text-primary-ink">
              {scoreLine(m)}
            </span>
            <span className="truncate font-bold uppercase">{m.away_team!.name}</span>
          </div>
          <Btn onClick={() => setEditing(true)}>
            <Pencil className="size-4" aria-hidden /> Correct
          </Btn>
        </div>
      ) : (
        <>
          {!done ? <p className="font-mono text-[10px] uppercase tracking-widest opacity-60">Or enter the final score</p> : null}
          <ResultForm
            match={m}
            knockout={knockout}
            onSaved={() => {
              setEditing(false)
              onSaved()
            }}
          />
        </>
      )}

      <Link
        to={`/tournaments/${m.tournament_id}?tab=fixtures`}
        className="flex w-fit items-center gap-1 font-mono text-xs font-bold uppercase tracking-widest hover:text-primary-ink"
      >
        Open tournament <ArrowUpRight className="size-3.5" aria-hidden />
      </Link>
    </li>
  )
}
