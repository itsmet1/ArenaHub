import { Link } from 'react-router-dom'
import { ArrowUpRight, Pencil, Search } from 'lucide-react'
import { can, teamsApi } from '@/lib/api'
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
              My <span className="text-primary">teams</span>
            </>
          }
          actions={
            <Link to="/tournaments?status=registration_open" className={ctaCls}>
              <Search className="size-4" aria-hidden /> Find a tournament
            </Link>
          }
        />
        {error ? <ErrorBar>{error.message}</ErrorBar> : null}
        {!data && !error ? <Loading /> : null}
        {data && !data.length ? (
          <Empty title="No teams yet">Find a tournament with open registration and sign your team up.</Empty>
        ) : null}
        {data && data.length ? (
          <ul className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {data.map((team) => (
              <li key={team.id} className="flex flex-col gap-4 border-2 border-foreground p-5">
                <div className="flex items-start justify-between gap-3">
                  <h2 className="display text-4xl">{team.name}</h2>
                  <StatusBadge status={team.status} />
                </div>
                <span className="font-mono text-xs uppercase tracking-widest opacity-60">{team.players.length} players</span>
                {team.review_note ? (
                  <p className="border-l-4 border-accent pl-3 text-sm">
                    <span className="font-mono text-[10px] uppercase tracking-widest opacity-60">Organizer · </span>
                    {team.review_note}
                  </p>
                ) : null}
                <div className="mt-auto flex flex-wrap gap-2">
                  <Link to={`/tournaments/${team.tournament_id}`} className={outlineCls}>
                    Tournament <ArrowUpRight className="size-4" aria-hidden />
                  </Link>
                  {team.status === 'pending' || team.status === 'changes_requested' ? (
                    <Link to={`/teams/${team.id}/edit`} className={outlineCls}>
                      <Pencil className="size-4" aria-hidden /> Edit
                    </Link>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        ) : null}
      </Container>
    </Page>
  )
}
