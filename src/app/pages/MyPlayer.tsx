import { Link, useParams } from 'react-router-dom'
import { CalendarClock, MapPin, Trophy } from 'lucide-react'
import { can, matchesApi, teamsApi } from '@/lib/api'
import { RequireUser } from '../Gate'
import { Container, Empty, Loading, PageHeader, StatusBadge, formatWhen, useLoad } from '../kit'
import { ErrorBar, Page } from '../ui'

export function MyPlayer() {
  return (
    <RequireUser allow={can.player} denied={{ title: 'Player page', text: 'Accept a team invitation to become a player.' }}>
      <Dashboard />
    </RequireUser>
  )
}

export function PlayerTeamDetails() {
  const { teamId = '' } = useParams()
  const { data, error } = useLoad(() => teamsApi.get(teamId), [teamId])
  return (
    <Page>
      <Container>
        {error ? <ErrorBar>{error.message}</ErrorBar> : null}
        {!data && !error ? <Loading /> : null}
        {data ? (
          <>
            <PageHeader
              tag="Team"
              title={<>{data.name}</>}
              meta={<span className="font-mono text-xs uppercase tracking-widest">{data.players.filter((p) => p.member_status === 'accepted').length} accepted players</span>}
            />
            <section className="border-2 border-foreground">
              <div className="border-b-2 border-foreground bg-foreground px-5 py-3 font-mono text-xs uppercase tracking-widest text-background">
                Roster
              </div>
              <ol className="divide-y-2 divide-foreground">
                {data.players.map((player) => (
                  <li key={player.id} className="grid gap-2 px-5 py-4 md:grid-cols-[5rem_1fr_1fr_8rem]">
                    <span className="font-mono text-xs text-primary-ink">
                      {player.jersey_number != null ? `#${player.jersey_number}` : '—'}
                    </span>
                    <span className="font-semibold">{player.name}</span>
                    <span className="font-mono text-xs uppercase opacity-70">{player.username ? `@${player.username}` : 'Guest player'}</span>
                    <span className="font-mono text-xs uppercase">{player.position || 'No role'}</span>
                  </li>
                ))}
              </ol>
            </section>
          </>
        ) : null}
      </Container>
    </Page>
  )
}

function Dashboard() {
  const { data, error } = useLoad(async () => ({
    teams: await teamsApi.memberships(),
    matches: await matchesApi.playerSchedule(),
  }), [])

  return (
    <Page>
      <Container>
        <PageHeader
          tag="Player"
          title={<>My <span className="text-primary-ink">player page</span></>}
          meta={data ? (
            <span className="font-mono text-xs uppercase tracking-widest">
              {data.teams.length} teams · {data.matches.length} games
            </span>
          ) : undefined}
        />
        {error ? <ErrorBar>{error.message}</ErrorBar> : null}
        {!data && !error ? <Loading /> : null}
        {data ? (
          <div className="grid gap-8 lg:grid-cols-12">
            <section className="flex flex-col gap-4 lg:col-span-4">
              <h2 className="display border-b-2 border-foreground pb-2 text-4xl">My teams</h2>
              {data.teams.length ? (
                <ul className="flex flex-col gap-3">
                  {data.teams.map((team) => (
                    <li key={team.id} className="border-2 border-foreground p-4">
                      <Link to={`/player-teams/${team.id}`} className="block">
                        <span className="display text-3xl">{team.name}</span>
                        <span className="mt-2 flex items-center justify-between font-mono text-[10px] uppercase tracking-widest opacity-70">
                          {team.players.filter((p) => p.member_status === 'accepted').length} players
                          {team.tournament_id ? <StatusBadge status={team.status} /> : null}
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <Empty title="No accepted teams">Accept a team invitation to see it here.</Empty>
              )}
            </section>
            <section className="flex flex-col gap-4 lg:col-span-8">
              <h2 className="display border-b-2 border-foreground pb-2 text-4xl">My schedule</h2>
              {data.matches.length ? (
                <ul className="grid gap-3 md:grid-cols-2">
                  {data.matches.map((match) => (
                    <li key={match.id} className="border-2 border-foreground p-4">
                      <Link to={`/tournaments/${match.tournament_id}`} className="flex flex-col gap-3">
                        <span className="font-mono text-[10px] uppercase tracking-widest opacity-60">
                          {match.tournament_name} · {match.round_name}
                        </span>
                        <span className="display text-3xl">
                          {match.home_team?.name ?? 'TBD'} <span className="text-primary-ink">{match.home_score ?? '-'}–{match.away_score ?? '-'}</span> {match.away_team?.name ?? 'TBD'}
                        </span>
                        <span className="flex flex-wrap gap-4 font-mono text-xs uppercase opacity-70">
                          <span className="flex items-center gap-1"><CalendarClock className="size-3.5" />{formatWhen(match.scheduled_at)}</span>
                          {match.venue ? <span className="flex items-center gap-1"><MapPin className="size-3.5" />{match.venue}</span> : null}
                          {match.status === 'completed' ? <span className="flex items-center gap-1"><Trophy className="size-3.5" />Final</span> : null}
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <Empty title="No scheduled games">Games for your accepted teams will appear here.</Empty>
              )}
            </section>
          </div>
        ) : null}
      </Container>
    </Page>
  )
}
