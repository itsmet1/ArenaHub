import type { ReactNode } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Loader2 } from 'lucide-react'
import type { User } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { Page, Tag } from './ui'

/** Full-page message used for "sign in first" / "not allowed" states. */
export function GateMessage({ tag, title, children }: { tag: string; title: ReactNode; children?: ReactNode }) {
  return (
    <Page>
      <div className="mx-auto flex max-w-[1600px] flex-col items-start gap-6 px-4 py-20 md:px-8">
        <Tag>{tag}</Tag>
        <h1 className="display max-w-5xl text-6xl md:text-8xl">{title}</h1>
        {children}
      </div>
    </Page>
  )
}

const linkCls =
  'border-2 border-foreground px-6 py-3 font-mono text-xs font-bold uppercase tracking-widest transition-colors hover:bg-foreground hover:text-background'

/**
 * Renders children only for a signed-in user that passes `allow`.
 * UX only: the API enforces the same rules on the server.
 */
export function RequireUser({
  allow,
  denied,
  children,
}: {
  allow?: (u: User) => boolean
  denied?: { title: ReactNode; text: ReactNode }
  children: ReactNode
}) {
  const { user, loading } = useAuth()
  const { pathname, search } = useLocation()

  if (loading) {
    return (
      <Page>
        <div className="mx-auto flex max-w-[1600px] items-center gap-3 px-4 py-20 font-mono text-xs uppercase tracking-widest md:px-8">
          <Loader2 className="size-4 animate-spin text-primary-ink" aria-hidden /> Checking your account
        </div>
      </Page>
    )
  }
  if (!user) {
    const next = encodeURIComponent(pathname + search)
    return (
      <GateMessage tag="Sign in required" title="Sign in to continue">
        <div className="flex flex-wrap gap-3">
          <Link
            to={`/login?next=${next}`}
            className="clip-slash bg-foreground px-6 py-4 font-mono text-sm font-bold uppercase tracking-widest text-background transition-colors hover:bg-primary hover:text-primary-foreground"
          >
            Sign in
          </Link>
          <Link to={`/register?next=${next}`} className={linkCls}>
            Create account
          </Link>
        </div>
      </GateMessage>
    )
  }
  if (allow && !allow(user)) {
    return (
      <GateMessage tag="Not allowed" title={denied?.title ?? "Your role can't open this page"}>
        {denied?.text ? <p className="max-w-xl leading-relaxed opacity-80">{denied.text}</p> : null}
        <Link to="/live" className={linkCls}>
          Back to streams
        </Link>
      </GateMessage>
    )
  }
  return <>{children}</>
}
