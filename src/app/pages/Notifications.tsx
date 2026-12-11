import { useNavigate } from 'react-router-dom'
import {
  Bell,
  CalendarClock,
  CheckCircle2,
  CircleX,
  CornerUpLeft,
  Crosshair,
  KeyRound,
  ListChecks,
  PencilLine,
  Trophy,
  UserPlus,
  type LucideIcon,
} from 'lucide-react'
import { notificationsApi, type Notification } from '@/lib/api'
import { cn } from '@/lib/utils'
import { RequireUser } from '../Gate'
import { Container, Empty, Loading, PageHeader, outlineCls, useLoad } from '../kit'
import { ErrorBar, NOTIFICATIONS_CHANGED, Page, timeAgo } from '../ui'

const KINDS: Record<string, { label: string; icon: LucideIcon }> = {
  team_registered: { label: 'Team registered', icon: UserPlus },
  team_updated: { label: 'Team updated', icon: PencilLine },
  team_approved: { label: 'Team approved', icon: CheckCircle2 },
  team_rejected: { label: 'Team rejected', icon: CircleX },
  changes_requested: { label: 'Changes requested', icon: CornerUpLeft },
  fixture_published: { label: 'Fixtures published', icon: ListChecks },
  time_changed: { label: 'Time changed', icon: CalendarClock },
  scorer_assigned: { label: 'Scorer assigned', icon: Crosshair },
  result_available: { label: 'Result available', icon: Trophy },
  role_changed: { label: 'Role changed', icon: KeyRound },
}

export function Notifications() {
  return (
    <RequireUser>
      <List />
    </RequireUser>
  )
}

function List() {
  const nav = useNavigate()
  const { data, error, reload, setData } = useLoad(() => notificationsApi.list(), [])
  const unread = data?.filter((n) => !n.is_read).length ?? 0

  const open = async (n: Notification) => {
    if (!n.is_read) {
      setData((list) => list?.map((x) => (x.id === n.id ? { ...x, is_read: true } : x)) ?? null)
      await notificationsApi.read(n.id).catch(() => {})
      window.dispatchEvent(new Event(NOTIFICATIONS_CHANGED))
    }
    if (n.link) nav(n.link)
  }

  return (
    <Page>
      <Container>
        <PageHeader
          tag="Signals"
          title={
            <>
              Notifi<span className="text-primary">cations</span>
            </>
          }
          meta={<span className="font-mono text-xs uppercase tracking-widest">{unread} unread</span>}
          actions={
            unread ? (
              <button type="button" className={outlineCls} onClick={() =>
                  notificationsApi.readAll().then(() => {
                    window.dispatchEvent(new Event(NOTIFICATIONS_CHANGED))
                    return reload()
                  }, () => {})
                }>
                Mark all as read
              </button>
            ) : null
          }
        />
        {error ? <ErrorBar>{error.message}</ErrorBar> : null}
        {!data && !error ? <Loading /> : null}
        {data && !data.length ? <Empty title="Quiet for now">Approvals, fixtures, time changes and results land here.</Empty> : null}
        {data && data.length ? (
          <ul className="flex flex-col border-2 border-foreground">
            {data.map((n) => {
              const kind = KINDS[n.type] ?? { label: n.type.replaceAll('_', ' '), icon: Bell }
              const Icon = kind.icon
              return (
                <li key={n.id} className="border-b-2 border-foreground last:border-b-0">
                  <button
                    type="button"
                    onClick={() => open(n)}
                    className={cn(
                      'flex w-full items-start gap-4 px-4 py-4 text-left transition-colors hover:bg-foreground hover:text-background md:px-6',
                      !n.is_read && 'bg-primary/10',
                    )}
                  >
                    <Icon className={cn('mt-0.5 size-5 shrink-0', !n.is_read && 'text-primary')} aria-hidden />
                    <span className="flex min-w-0 flex-1 flex-col gap-1">
                      <span className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-widest opacity-70">
                        {!n.is_read ? <span className="size-2 rounded-full bg-primary" aria-label="Unread" /> : null}
                        {kind.label} · {timeAgo(n.created_at)}
                      </span>
                      <span className={cn(!n.is_read && 'font-semibold')}>{n.message}</span>
                    </span>
                  </button>
                </li>
              )
            })}
          </ul>
        ) : null}
      </Container>
    </Page>
  )
}
