import { Link } from 'react-router-dom'
import { ArrowUpRight, Pencil, Plus, Search } from 'lucide-react'
import { can, teamsApi, type Team } from '@/lib/api'
import { RequireUser } from '@/app/Gate'
import { Container, Empty, Loading, PageHeader, StatusBadge, ctaCls, outlineCls, useLoad } from '@/app/kit'
import { ErrorBar, Page } from '@/app/ui'

export function MyTeams() {
  return (
    <RequireUser allow={can.captain} denied={{ title: 'This page is for team captains', text: 'Captains see their registrations here.' }}>
      <List />
    </RequireUser>
  )
}

function List() {
  const { data, error } = useLoad(() => teamsApi.mine(), [])
  return (
    <Page>
      <Container>
        <PageHeader
          tag="Team captain"
          title={
            <>
              My <span className="text-primary-ink">teams</span>
            </>
          }
          actions={
            <>
              <Link to="/teams/new" className={ctaCls}>
                <Plus className="size-4" aria-hidden /> Create team
              </Link>
              <Link to="/tournaments?status=registration_open" className={outlineCls}>
                <Search className="size-4" aria-hidden /> Find tournament
              </Link>
            </>
          }
        />
        {error ? <ErrorBar>{error.message}</ErrorBar> : null}
        {!data && !error ? <Loading /> : null}
        {data && !data.length ? (
          <Empty title="No teams yet">Create a reusable team, then select it when registering for a tournament.</Empty>
        ) : null}
        {data && data.length ? (
          <>
            <TeamSection
              title="Your teams"
              hint="Reusable squads. Pick one when registering for a tournament."
              teams={data.filter((t) => t.tournament_id === null)}
            />
            <TeamSection
              title="Tournament registrations"
              hint="Each registration's review status and the organizer's notes."
              teams={data.filter((t) => t.tournament_id !== null)}
            />
          </>
        ) : null}
      </Container>
    </Page>
  )
}

function TeamSection({ title, hint, teams }: { title: string; hint: string; teams: Team[] }) {
  if (!teams.length) return null
  return (
    <section className="flex flex-col gap-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2 border-b-2 border-foreground pb-2">
        <h2 className="display text-4xl">{title}</h2>
        <span className="text-sm opacity-70">{hint}</span>
      </div>
      <ul className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {teams.map((team) => (
          <TeamTile key={team.id} team={team} />
        ))}
      </ul>
    </section>
  )
}

function TeamTile({ team }: { team: Team }) {
  const pending = team.players.filter((player) => player.member_status === 'pending')
  return (
    <li className="flex flex-col gap-4 border-2 border-foreground p-5">
      <div className="flex items-start justify-between gap-3">
        <h3 className="display text-4xl">{team.name}</h3>
        {team.tournament_id ? <StatusBadge status={team.status} /> : null}
      </div>
      <span className="font-mono text-xs uppercase tracking-widest opacity-60">{team.players.length} players</span>
      {pending.length ? (
        <span className="border-l-4 border-accent pl-3 text-sm">
          Pending invitations: {pending.map((player) => player.username ?? player.name).join(', ')}
        </span>
      ) : null}
      {team.review_note ? (
        <p className="border-l-4 border-accent pl-3 text-sm">
          <span className="font-mono text-[10px] uppercase tracking-widest opacity-60">Organizer · </span>
          {team.review_note}
        </p>
      ) : null}
      <div className="mt-auto flex flex-wrap gap-2">
        {team.tournament_id ? (
          <Link to={`/tournaments/${team.tournament_id}`} className={outlineCls}>
            Tournament <ArrowUpRight className="size-4" aria-hidden />
          </Link>
        ) : (
          <Link to="/tournaments?status=registration_open" className={outlineCls}>
            Register for tournament <ArrowUpRight className="size-4" aria-hidden />
          </Link>
        )}
        {team.tournament_id === null || team.status === 'pending' || team.status === 'changes_requested' ? (
          <Link to={`/teams/${team.id}/edit`} className={outlineCls}>
            <Pencil className="size-4" aria-hidden /> Edit
          </Link>
        ) : null}
      </div>
    </li>
  )
}
