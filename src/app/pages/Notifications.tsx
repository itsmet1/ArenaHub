import { useNavigate } from 'react-router-dom'
import {
  Bell,
  CalendarClock,
  Crown,
  Eye,
  EyeOff,
  GitBranch,
  Radio,
  CheckCircle2,
  CircleX,
  CornerUpLeft,
  Crosshair,
  Flag,
  KeyRound,
  ListChecks,
  PencilLine,
  Trophy,
  UserPlus,
  type LucideIcon,
} from 'lucide-react'
import { notificationsApi, teamsApi, type Notification } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { useLiveTopics } from '@/lib/realtime'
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
  match_finished: { label: 'Full time', icon: Flag },
  result_available: { label: 'Result available', icon: Trophy },
  match_live: { label: 'Live now', icon: Radio },
  knockout_draw: { label: 'Knockout draw', icon: GitBranch },
  champion: { label: 'Champion', icon: Crown },
  tournament_hidden: { label: 'Tournament hidden', icon: EyeOff },
  tournament_unhidden: { label: 'Tournament visible again', icon: Eye },
  role_changed: { label: 'Role changed', icon: KeyRound },
  team_invitation: { label: 'Team invitation', icon: UserPlus },
  team_invitation_accepted: { label: 'Invitation accepted', icon: CheckCircle2 },
  team_invitation_declined: { label: 'Invitation declined', icon: CircleX },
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
  const { user, refreshUser } = useAuth()
  const { data, error, reload, setData } = useLoad(() => notificationsApi.list(), [])
  useLiveTopics([user && `user:${user.id}`], reload)
  const unread = data?.filter((n) => !n.is_read).length ?? 0

  const open = async (n: Notification) => {
    if (!n.is_read) {
      setData((list) => list?.map((x) => (x.id === n.id ? { ...x, is_read: true } : x)) ?? null)
      await notificationsApi.read(n.id).catch(() => {})
      window.dispatchEvent(new Event(NOTIFICATIONS_CHANGED))
    }
    // Invitation links only identify the invitation (answered with the buttons); there's no page.
    if (n.link && !n.link.startsWith('/teams/invitations/')) nav(n.link)
  }

  return (
    <Page>
      <Container>
        <PageHeader
          tag="Signals"
          title={
            <>
              Notifi<span className="text-primary-ink">cations</span>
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
        {data && !data.length ? <Empty title="Quiet for now">Approvals, fixtures, time changes and results land here, and the news of tournaments you follow.</Empty> : null}
        {data && data.length ? (
          <ul className="flex flex-col border-2 border-foreground">
            {data.map((n) => {
              const kind = KINDS[n.type] ?? { label: n.type.replaceAll('_', ' '), icon: Bell }
              const Icon = kind.icon
              const invitationPlayerId =
                n.type === 'team_invitation' && n.link?.startsWith('/teams/invitations/')
                  ? Number(n.link.split('/')[3])
                  : null
              return (
                <li key={n.id} className="border-b-2 border-foreground last:border-b-0">
                  {invitationPlayerId ? (
                    <div className={cn('flex flex-col gap-3 px-4 py-4 md:px-6', !n.is_read && 'bg-primary/10')}>
                      <div className="flex items-start gap-4">
                        <Icon className={cn('mt-0.5 size-5 shrink-0', !n.is_read && 'text-primary-ink')} aria-hidden />
                        <span className="flex min-w-0 flex-1 flex-col gap-1">
                          <span className="font-mono text-[10px] uppercase tracking-widest opacity-70">{kind.label} · {timeAgo(n.created_at)}</span>
                          <span className={cn(!n.is_read && 'font-semibold')}>{n.message}</span>
                        </span>
                      </div>
                      <div className="flex gap-2 pl-9">
                        <button type="button" className={outlineCls} onClick={async () => {
                          try {
                            const team = await teamsApi.acceptInvitation(invitationPlayerId)
                            setData((list) => list?.map((item) =>
                              item.id === n.id
                                ? {
                                    ...item,
                                    type: 'team_invitation_accepted',
                                    message: `You accepted the invitation to join ${team.name}.`,
                                    link: null,
                                    is_read: true,
                                  }
                                : item
                            ) ?? null)
                            window.dispatchEvent(new Event(NOTIFICATIONS_CHANGED))
                            // Accepting can turn a viewer into a player: pick up the new role so the
                            // "My player page" link appears without a reload.
                            await refreshUser()
                          } catch (err) {
                            setData((list) => list ?? null)
                          }
                        }}>Accept</button>
                        <button type="button" className={outlineCls} onClick={async () => {
                          try {
                            const result = await teamsApi.declineInvitation(invitationPlayerId)
                            setData((list) => list?.map((item) =>
                              item.id === n.id
                                ? {
                                    ...item,
                                    type: 'team_invitation_declined',
                                    message: `You declined the invitation to join ${result.team_name}.`,
                                    link: null,
                                    is_read: true,
                                  }
                                : item
                            ) ?? null)
                            window.dispatchEvent(new Event(NOTIFICATIONS_CHANGED))
                          } catch (err) {
                            setData((list) => list ?? null)
                          }
                        }}>Decline</button>
                      </div>
                    </div>
                  ) : (
                    <button
                      type="button"
                      onClick={() => open(n)}
                      className={cn(
                        'flex w-full items-start gap-4 px-4 py-4 text-left transition-colors hover:bg-foreground hover:text-background md:px-6',
                        !n.is_read && 'bg-primary/10',
                      )}
                    >
                      <Icon className={cn('mt-0.5 size-5 shrink-0', !n.is_read && 'text-primary-ink')} aria-hidden />
                      <span className="flex min-w-0 flex-1 flex-col gap-1">
                        <span className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-widest opacity-70">
                          {!n.is_read ? <span className="size-2 rounded-full bg-primary" aria-label="Unread" /> : null}
                          {kind.label} · {timeAgo(n.created_at)}
                        </span>
                        <span className={cn(!n.is_read && 'font-semibold')}>{n.message}</span>
                      </span>
                    </button>
                  )}
                </li>
              )
            })}
          </ul>
        ) : null}
      </Container>
    </Page>
  )
}
