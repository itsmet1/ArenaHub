import { Link, useSearchParams } from 'react-router-dom'
import { motion } from 'motion/react'
import { Plus } from 'lucide-react'
import { tournamentsApi, type Category, type TournamentStatus } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { Container, Empty, Loading, PageHeader, ctaCls, useLoad } from '@/app/kit'
import { ErrorBar, Page, Segmented, Toggle } from '@/app/ui'
import { TournamentCard } from '../TournamentCard'
import { canCreateIndividualTournament } from '../permissions'
import { useTournamentCreationAccess } from '../useTournamentPermissions'

type StatusFilter = '' | Exclude<TournamentStatus, 'draft' | 'registration_closed'>
type CategoryFilter = '' | Category

const STATUS_FILTERS: { value: StatusFilter; label: string }[] = [
  { value: '', label: 'All' },
  { value: 'registration_open', label: 'Registering' },
  { value: 'in_progress', label: 'Live' },
  { value: 'completed', label: 'Finished' },
]

export function TournamentList() {
  const { user } = useAuth()
  const creationAccess = useTournamentCreationAccess(user)
  const canCreate = canCreateIndividualTournament(user) || creationAccess.organizations.length > 0
  const canViewMine =
    canCreateIndividualTournament(user) ||
    creationAccess.organizations.some((organization) => organization.owner_user_id === user?.id)
  const [params, setParams] = useSearchParams()
  const status = (params.get('status') ?? '') as StatusFilter
  const category = (params.get('category') ?? '') as CategoryFilter
  const mine = params.get('mine') === 'true'

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    setParams(next, { replace: true })
  }

  const { data, error } = useLoad(
    () => tournamentsApi.list({ status, category, mine: mine && canViewMine }),
    [status, category, mine, user?.id, canViewMine],
  )

  return (
    <Page>
      <div className="relative overflow-hidden border-b-2 border-foreground">
        <div className="grid-lines pointer-events-none absolute inset-0 text-foreground" aria-hidden />
        <Container className="relative">
          <PageHeader
            tag="Browse"
            title={
              <>
                Tourna<span className="text-primary">ments</span>
              </>
            }
            actions={
              canCreate ? (
                <Link to="/tournaments/new" className={ctaCls}>
                  <Plus className="size-4" aria-hidden /> New tournament
                </Link>
              ) : null
            }
          />
          <div className="flex flex-wrap items-end gap-4">
            <div className="min-w-72 flex-1 md:flex-none">
              <Segmented<StatusFilter> label="Status" value={status} onChange={(v) => set('status', v)} options={STATUS_FILTERS} />
            </div>
            <div className="min-w-60 flex-1 md:flex-none">
              <Segmented<CategoryFilter>
                label="Category"
                tone="accent"
                value={category}
                onChange={(v) => set('category', v)}
                options={[
                  { value: '', label: 'Everything' },
                  { value: 'sports', label: 'Sports' },
                  { value: 'esports', label: 'Esports' },
                ]}
              />
            </div>
            {canViewMine ? (
              <Toggle label="Only mine (incl. drafts)" checked={mine} onChange={(v) => set('mine', v ? 'true' : '')} />
            ) : null}
          </div>
        </Container>
      </div>

      <Container>
        {creationAccess.error ? (
          <ErrorBar>
            Could not verify organization access: {creationAccess.error.message} Organization-owned tournaments may be unavailable.
          </ErrorBar>
        ) : null}
        {error ? <ErrorBar>{error.message}</ErrorBar> : null}
        {!data && !error ? <Loading /> : null}
        {data && data.length === 0 ? (
          <Empty title="Nothing here yet">
            {canCreate ? 'Create the first tournament with the button above.' : 'Try another filter, or check back soon.'}
          </Empty>
        ) : null}
        {data && data.length ? (
          <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {data.map((t, i) => (
              <motion.li
                key={t.id}
                initial={{ opacity: 0, y: 24 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.5, delay: Math.min(i, 8) * 0.05, ease: [0.16, 1, 0.3, 1] }}
              >
                <TournamentCard t={t} />
              </motion.li>
            ))}
          </ul>
        ) : null}
      </Container>
    </Page>
  )
}
