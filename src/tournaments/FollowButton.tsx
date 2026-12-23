import { useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Bell, BellRing } from 'lucide-react'
import { tournamentsApi, type Tournament } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { cn } from '@/lib/utils'
import { outlineCls } from '@/app/kit'

export const followersLabel = (n: number) => `${n} following`

/**
 * Follow / Following, with the follower count. The change shows at once and is undone if the
 * server refuses it. Signed-out visitors get a link to sign in; drafts and hidden tournaments
 * can't be followed.
 */
export function FollowButton({ t, onChange, className }: {
  t: Tournament
  onChange: (t: Tournament) => void
  className?: string
}) {
  const { user } = useAuth()
  const { pathname, search } = useLocation()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  if (t.status === 'draft' || t.hidden_at) return null // neither can be followed

  if (!user) {
    return (
      <Link
        to={`/login?next=${encodeURIComponent(pathname + search)}`}
        className={cn(outlineCls, className)}
      >
        <Bell className="size-4" aria-hidden /> Sign in to follow{' '}
        <Count n={t.followers} />
      </Link>
    )
  }

  const toggle = async () => {
    const before = t
    const want = !t.following
    setError(null)
    setBusy(true)
    onChange({ ...t, following: want, followers: Math.max(0, t.followers + (want ? 1 : -1)) })
    try {
      onChange(await tournamentsApi.setFollowing(t.id, want))
    } catch (err) {
      onChange(before)
      setError(err instanceof Error ? err.message : 'Something went wrong')
    } finally {
      setBusy(false)
    }
  }

  const Icon = t.following ? BellRing : Bell
  return (
    <span className={cn('flex flex-col gap-1', className)}>
      <button
        type="button"
        onClick={toggle}
        disabled={busy}
        aria-pressed={t.following}
        title={t.following ? 'You get its fixtures, live matches, results and champion. Click to unfollow.' : 'Get its fixtures, live matches, results and champion in your notifications.'}
        className={cn(outlineCls, 'disabled:opacity-60', t.following && 'bg-foreground text-background hover:bg-primary hover:text-primary-foreground')}
      >
        <Icon className="size-4" aria-hidden /> {t.following ? 'Following' : 'Follow'}{' '}
        <Count n={t.followers} />
      </button>
      {error ? <span role="alert" className="font-mono text-[10px] uppercase tracking-widest text-primary-ink">{error}</span> : null}
    </span>
  )
}

/** The count, read out as "3 followers": the accessible name is the visible text plus that word. */
function Count({ n }: { n: number }) {
  return (
    <span className="border-l-2 border-current pl-2 tabular-nums opacity-80">
      {n}
      <span className="sr-only"> {n === 1 ? 'follower' : 'followers'}</span>
    </span>
  )
}
