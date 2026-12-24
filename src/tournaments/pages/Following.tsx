import { Link } from 'react-router-dom'
import { ArrowUpRight, Radio, Search, Trophy } from 'lucide-react'
import { FORMAT_LABEL, sportLabel, tournamentsApi, type Match, type Tournament } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { RequireUser } from '@/app/Gate'
import { Container, Empty, Loading, PageHeader, StatusBadge, formatWhen, outlineCls, useLoad } from '@/app/kit'
import { ErrorBar, Page } from '@/app/ui'
import { FollowButton } from '../FollowButton'
import { roundLabel, sideName } from '../groups'

type Row = { t: Tournament; matches: Match[] }

export function Following() {
  return (
    <RequireUser>
      <List />
    </RequireUser>
  )
}

function List() {
  const { user } = useAuth()
  const { data, error, setData } = useLoad<Row[]>(async () => {
    const followed = await tournamentsApi.list({ following: true })
    return Promise.all(followed.map(async (t) => ({ t, matches: await tournamentsApi.matches(t.id) })))
  }, [user?.id])
  // Unfollowing keeps the row (with a Follow button) until the page is left, so it can be undone.
  const update = (t: Tournament) => setData((rows) => rows?.map((r) => (r.t.id === t.id ? { ...r, t } : r)) ?? null)

  return (
    <Page>
      <Container>
        <PageHeader
          tag="Your tournaments"
          title={
            <>
              Follow<span className="text-primary-ink">ing</span>
            </>
          }
          meta={<span className="opacity-70">Fixtures, live matches, results and champions reach your notifications.</span>}
          actions={
            <Link to="/tournaments" className={outlineCls}>
              <Search className="size-4" aria-hidden /> Find tournaments
            </Link>
          }
        />
        {error ? <ErrorBar>{error.message}</ErrorBar> : null}
        {!data && !error ? <Loading /> : null}
        {data && !data.length ? (
          <Empty title="Nothing followed yet">
            Open a tournament and press Follow to hear about its fixtures, live matches, results and champion.
          </Empty>
        ) : null}
        {data && data.length ? (
          <ul className="flex flex-col border-2 border-foreground">
            {data.map(({ t, matches }) => (
              <li key={t.id} className="flex flex-col gap-4 border-b-2 border-foreground p-4 last:border-b-0 md:flex-row md:items-center md:justify-between md:px-6">
                <div className="flex min-w-0 flex-col gap-2">
                  <span className="font-mono text-[10px] uppercase tracking-widest opacity-60">
                    {t.category} · {sportLabel(t.sport)} · {FORMAT_LABEL[t.format]}
                  </span>
                  <Link to={`/tournaments/${t.id}`} className="group flex items-center gap-2 hover:text-primary-ink">
                    <span className="display truncate text-3xl md:text-4xl">{t.name}</span>
                    <ArrowUpRight className="size-5 shrink-0 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5" aria-hidden />
                  </Link>
                  <div className="flex flex-wrap items-center gap-3 text-sm">
                    <StatusBadge status={t.status} />
                    <WhatsNext t={t} matches={matches} />
                  </div>
                </div>
                <FollowButton t={t} onChange={update} className="shrink-0" />
              </li>
            ))}
          </ul>
        ) : null}
      </Container>
    </Page>
  )
}

const playable = (m: Match) => !m.is_bye && m.status !== 'completed'
const byKickoff = (a: Match, b: Match) =>
  (a.scheduled_at ?? '\uffff').localeCompare(b.scheduled_at ?? '\uffff') || a.round - b.round || a.position - b.position

/** One line on where the tournament is: a live match, the next one, or the champion. */
function WhatsNext({ t, matches }: { t: Tournament; matches: Match[] }) {
  const pair = (m: Match) => `${sideName(m, 'home')} v ${sideName(m, 'away')}`
  const live = matches.find((m) => m.status === 'live')
  if (live) {
    return (
      <Link to={`/matches/${live.id}`} className="flex items-center gap-1.5 font-semibold text-primary-ink hover:underline">
        <Radio className="size-4" aria-hidden /> Live now: {pair(live)}
      </Link>
    )
  }
  if (t.status === 'completed') {
    const champion = matches.flatMap((m) => [m.home_team, m.away_team]).find((x) => x?.id === t.champion_team_id)
    return champion ? (
      <span className="flex items-center gap-1.5">
        <Trophy className="size-4 text-primary-ink" aria-hidden /> Champion: <strong>{champion.name}</strong>
      </span>
    ) : null
  }
  const next = matches.filter(playable).sort(byKickoff)[0]
  if (next) {
    return (
      <Link to={`/matches/${next.id}`} className="hover:text-primary-ink hover:underline">
        Next: {pair(next)} · {roundLabel(next)} · {formatWhen(next.scheduled_at)}
      </Link>
    )
  }
  if (t.status === 'registration_open') return <span className="opacity-70">{t.approved_teams}/{t.max_teams} teams in</span>
  return <span className="opacity-70">Fixtures not out yet</span>
}
