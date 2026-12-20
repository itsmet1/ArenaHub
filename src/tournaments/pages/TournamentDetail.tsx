import { useCallback, useMemo, useRef, type KeyboardEvent } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { CalendarDays, MapPin, Pencil, RotateCw, Trophy, UserPlus } from 'lucide-react'
import {
  ApiError,
  can,
  sportLabel,
  tournamentsApi,
  type Match,
  type Team,
  type Tournament,
} from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { cn } from '@/lib/utils'
import { GateMessage } from '@/app/Gate'
import { Container, Empty, Loading, PageHeader, StatusBadge, ctaCls, formatDate, outlineCls, useLoad } from '@/app/kit'
import { ErrorBar, Page } from '@/app/ui'
import { BracketView } from '../BracketView'
import { FixtureList } from '../FixtureList'
import { OrganizerPanel } from '../OrganizerPanel'
import { StandingsView } from '../StandingsView'
import { TeamCard } from '../TeamCard'
import { sportImage } from '../TournamentCard'
import { useTournamentPermissions } from '../useTournamentPermissions'

type Tab = 'overview' | 'teams' | 'fixtures' | 'bracket' | 'table'
type Bundle = { t: Tournament; teams: Team[]; matches: Match[] }

export function TournamentDetail() {
  const { id = '' } = useParams()
  const { user } = useAuth()
  const [params, setParams] = useSearchParams()

  const { data, error, reload } = useLoad<Bundle>(async () => {
    const [t, teams, matches] = await Promise.all([
      tournamentsApi.get(id),
      tournamentsApi.teams(id),
      tournamentsApi.matches(id),
    ])
    return { t, teams, matches }
  }, [id, user?.id])

  if (error instanceof ApiError && error.status === 404) {
    return (
      <GateMessage tag="404" title="No such tournament">
        <Link to="/tournaments" className={outlineCls}>
          All tournaments
        </Link>
      </GateMessage>
    )
  }
  if (!data) {
    return (
      <Page>
        <Container>{error ? <ErrorBar>{error.message}</ErrorBar> : <Loading />}</Container>
      </Page>
    )
  }
  return (
    <Detail
      bundle={data}
      reload={reload}
      // Data is on screen but the latest refresh failed: say so instead of silently showing stale data.
      refreshError={error}
      tab={params.get('tab') as Tab | null}
      setTab={(tab) => setParams({ tab }, { replace: true })}
    />
  )
}

function Detail({
  bundle: { t, teams, matches },
  reload,
  refreshError,
  tab: requested,
  setTab,
}: {
  bundle: Bundle
  reload: () => void
  refreshError: Error | null
  tab: Tab | null
  setTab: (t: Tab) => void
}) {
  const tabRefs = useRef(new Map<Tab, HTMLButtonElement>())
  const { user } = useAuth()
  const { permissions, error: permissionError } = useTournamentPermissions(t)
  const knockout = t.format === 'knockout'
  const teamsById = useMemo(() => new Map(teams.map((x) => [x.id, x])), [teams])
  const champion = t.champion_team_id ? (teamsById.get(t.champion_team_id)?.name ?? null) : null
  const myTeam = user ? teams.find((x) => x.captain.id === user.id && x.status !== 'rejected') : undefined
  const canRegister =
    t.status === 'registration_open' &&
    can.captain(user) &&
    !myTeam &&
    !permissions.manageSettings
  const ownerName = t.owner_organization?.name ?? t.owner_user?.name ?? 'Unknown owner'

  const tabs: { key: Tab; label: string }[] = [
    { key: 'overview', label: 'Overview' },
    { key: 'teams', label: `Teams · ${permissions.viewManagement ? teams.length : t.approved_teams}` },
    { key: 'fixtures', label: 'Fixtures' },
    knockout ? { key: 'bracket', label: 'Bracket' } : { key: 'table', label: 'Table' },
  ]
  const tab: Tab = tabs.some((x) => x.key === requested) ? (requested as Tab) : 'overview'

  // WAI-ARIA tabs: arrow keys move between tabs, Home/End jump to the ends.
  const onTabKey = (e: KeyboardEvent<HTMLButtonElement>) => {
    // Use the focused tab itself (not render state) so repeated key presses never act on a stale tab.
    const i = tabs.findIndex((x) => `tab-${x.key}` === e.currentTarget.id)
    const target =
      e.key === 'ArrowRight' ? (i + 1) % tabs.length
      : e.key === 'ArrowLeft' ? (i - 1 + tabs.length) % tabs.length
      : e.key === 'Home' ? 0
      : e.key === 'End' ? tabs.length - 1
      : -1
    if (target < 0) return
    e.preventDefault()
    const next = tabs[target].key
    setTab(next)
    tabRefs.current.get(next)?.focus()
  }

  return (
    <Page>
      <div className="relative overflow-hidden border-b-2 border-foreground">
        <img src={sportImage(t)} alt="" aria-hidden className="absolute inset-0 size-full object-cover opacity-15 grayscale" />
        <div className="grid-lines pointer-events-none absolute inset-0 text-foreground" aria-hidden />
        <Container className="relative">
          <PageHeader
            tag={`${t.category} · ${sportLabel(t.sport)} · ${knockout ? 'Knockout' : 'League'}`}
            title={t.name}
            meta={
              <>
                <StatusBadge status={t.status} />
                <span className="flex items-center gap-1.5">
                  <CalendarDays className="size-4" aria-hidden /> {formatDate(t.start_date)}
                  {t.end_date ? ` → ${formatDate(t.end_date)}` : ''}
                </span>
                {t.venue ? (
                  <span className="flex items-center gap-1.5">
                    <MapPin className="size-4" aria-hidden /> {t.venue}
                  </span>
                ) : null}
                <span className="opacity-70">Created by {t.organizer.name}</span>
                <span className="opacity-70">
                  Owned by {t.owner_organization ? `organization ${ownerName}` : ownerName}
                </span>
              </>
            }
            actions={
              canRegister ? (
                <Link to={`/tournaments/${t.id}/register`} className={ctaCls}>
                  <UserPlus className="size-4" aria-hidden /> Register a team
                </Link>
              ) : t.status === 'registration_open' && !user ? (
                <Link to={`/login?next=${encodeURIComponent(`/tournaments/${t.id}`)}`} className={ctaCls}>
                  Log in to register a team
                </Link>
              ) : null
            }
          />
        </Container>
      </div>

      <Container className="gap-6">
        {refreshError ? (
          <div role="alert" className="flex flex-wrap items-center justify-between gap-3 border-2 border-foreground bg-primary px-4 py-3 text-primary-foreground">
            <span className="font-mono text-xs font-bold uppercase tracking-widest">
              Couldn't refresh: {refreshError.message}. Showing the last loaded data.
            </span>
            <button
              type="button"
              onClick={reload}
              className="flex items-center gap-2 border-2 border-foreground px-3 py-1.5 font-mono text-xs font-bold uppercase tracking-widest transition-colors hover:bg-foreground hover:text-background"
            >
              <RotateCw className="size-3.5" aria-hidden /> Retry
            </button>
          </div>
        ) : null}
        {permissionError ? (
          <ErrorBar>
            Could not verify tournament management permissions: {permissionError.message}. Management controls are hidden.
          </ErrorBar>
        ) : null}
        {myTeam ? (
          <div className="flex flex-wrap items-center gap-3 border-2 border-accent bg-accent/10 px-4 py-3">
            <span className="font-mono text-xs uppercase tracking-widest">Your team</span>
            <strong className="uppercase">{myTeam.name}</strong>
            <StatusBadge status={myTeam.status} />
            {myTeam.review_note ? <span className="text-sm opacity-80">“{myTeam.review_note}”</span> : null}
            {['pending', 'changes_requested'].includes(myTeam.status) && t.status === 'registration_open' ? (
              <Link to={`/teams/${myTeam.id}/edit`} className="ml-auto flex items-center gap-1.5 font-mono text-xs font-bold uppercase tracking-widest hover:text-primary">
                <Pencil className="size-3.5" aria-hidden /> Edit registration
              </Link>
            ) : null}
          </div>
        ) : null}

        {champion ? (
          <div className="flex items-center gap-4 bg-primary px-5 py-4 text-primary-foreground">
            <Trophy className="size-8 shrink-0" aria-hidden />
            <div className="flex flex-col">
              <span className="font-mono text-xs uppercase tracking-widest">Champion</span>
              <span className="display text-5xl">{champion}</span>
            </div>
          </div>
        ) : null}

        <div role="tablist" aria-label="Tournament sections" className="flex flex-wrap border-b-2 border-foreground">
          {tabs.map((x) => (
            <button
              key={x.key}
              ref={(el) => {
                if (el) tabRefs.current.set(x.key, el)
                else tabRefs.current.delete(x.key)
              }}
              id={`tab-${x.key}`}
              role="tab"
              type="button"
              aria-selected={tab === x.key}
              aria-controls="tournament-tabpanel"
              tabIndex={tab === x.key ? 0 : -1}
              onKeyDown={onTabKey}
              onClick={() => setTab(x.key)}
              className={cn(
                'px-4 py-3 font-mono text-xs font-bold uppercase tracking-widest transition-colors',
                tab === x.key ? 'bg-foreground text-background' : 'hover:bg-foreground/10',
              )}
            >
              {x.label}
            </button>
          ))}
        </div>

        <div role="tabpanel" id="tournament-tabpanel" aria-labelledby={`tab-${tab}`} tabIndex={0} className="focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-primary">
          {tab === 'overview' ? (
            <Overview
              t={t}
              matches={matches}
              canViewManagement={permissions.viewManagement}
              canManageSettings={permissions.manageSettings}
              canManageFixtures={permissions.manageFixtures}
              reload={reload}
            />
          ) : null}
          {tab === 'teams' ? (
            teams.length ? (
              <ul className="flex flex-col gap-3">
                {teams.map((team) => (
                  <TeamCard
                    key={team.id}
                    team={team}
                    onChange={reload}
                    canReview={
                      permissions.manageRegistrations &&
                      (t.status === 'registration_open' || t.status === 'registration_closed')
                    }
                  />
                ))}
              </ul>
            ) : (
              <Empty title="No teams yet">
                {t.status === 'registration_open' ? 'Registration is open: captains can sign up now.' : 'Teams appear here once registration opens.'}
              </Empty>
            )
          ) : null}
          {tab === 'fixtures' ? (
            <FixtureList
              tournamentId={t.id}
              matches={matches}
              knockout={knockout}
              manageFixtures={permissions.manageFixtures}
              canOverrideScores={permissions.overrideScores}
              onChange={reload}
            />
          ) : null}
          {tab === 'bracket' ? (
            matches.length ? (
              <BracketView matches={matches} champion={champion} />
            ) : (
              <Empty title="No bracket yet">It appears once the organizer generates fixtures.</Empty>
            )
          ) : null}
          {tab === 'table' ? <TableTab t={t} matches={matches} /> : null}
        </div>
      </Container>
    </Page>
  )
}

function Overview({
  t,
  matches,
  canViewManagement,
  canManageSettings,
  canManageFixtures,
  reload,
}: {
  t: Tournament
  matches: Match[]
  canViewManagement: boolean
  canManageSettings: boolean
  canManageFixtures: boolean
  reload: () => void
}) {
  const facts = [
    { label: 'Creator', value: t.organizer.name },
    { label: 'Owner', value: t.owner_organization?.name ?? t.owner_user?.name ?? 'Unknown owner' },
    { label: 'Teams', value: `${t.approved_teams} / ${t.max_teams}` },
    { label: 'Squad size', value: `${t.min_squad}–${t.max_squad}` },
    t.format === 'league'
      ? { label: 'Points W · D · L', value: `${t.points_win} · ${t.points_draw} · ${t.points_loss}` }
      : { label: 'Format', value: 'Single elimination' },
  ]
  return (
    <div className="grid gap-6 lg:grid-cols-12">
      <div className={cn('flex flex-col gap-6', canViewManagement ? 'lg:col-span-7' : 'lg:col-span-12')}>
        <dl className="grid grid-cols-2 gap-px border-2 border-foreground bg-foreground md:grid-cols-4">
          {facts.map((f) => (
            <div key={f.label} className="flex flex-col gap-1 bg-background p-4">
              <dt className="font-mono text-[10px] uppercase tracking-widest opacity-60">{f.label}</dt>
              <dd className="display text-3xl">{f.value}</dd>
            </div>
          ))}
        </dl>
        <section className="flex flex-col gap-3 border-2 border-foreground p-5">
          <span className="font-mono text-xs uppercase tracking-widest opacity-70">Rules</span>
          <p className="whitespace-pre-line leading-relaxed">{t.rules || 'No rules posted yet.'}</p>
        </section>
      </div>
      {canViewManagement ? (
        <div className="lg:col-span-5">
          <OrganizerPanel
            t={t}
            matches={matches}
            canManageSettings={canManageSettings}
            canManageFixtures={canManageFixtures}
            onChange={reload}
          />
        </div>
      ) : null}
    </div>
  )
}

function TableTab({ t, matches }: { t: Tournament; matches: Match[] }) {
  // Refetch whenever a result is entered or corrected.
  const results = matches.map((m) => `${m.id}:${m.status}:${m.home_score}-${m.away_score}`).join(',')
  const load = useCallback(() => tournamentsApi.standings(t.id), [t.id])
  const { data, error } = useLoad(load, [t.id, results])
  if (error) return <ErrorBar>{error.message}</ErrorBar>
  if (!data) return <Loading />
  return <StandingsView data={data} tournament={t} />
}
