import { useCallback, useEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { Bell, Check, Copy, Eye, EyeOff, LogOut, Menu, Users, X } from 'lucide-react'
import { cn } from '@/lib/utils'
import { ROLE_LABEL, can, canBroadcast, notificationsApi, type Sport, type User } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { useAiEnabled } from '@/ai/useAiEnabled'
import { useLiveTopics, useRealtimeConnected } from '@/lib/realtime'

/** How often pages still poll while live updates are connected (a safety net, not the main path). */
export const LIVE_FALLBACK_MS = 30_000

/* ---------------------------------------------------------------- app chrome */

function navLinks(user: User | null, ai: boolean) {
  return [
    { to: '/tournaments', label: 'Tournaments', show: true },
    { to: '/live', label: 'Watch', show: true },
    { to: '/following', label: 'Following', show: !!user },
    { to: '/my-teams', label: 'My teams', show: can.captain(user) },
    { to: '/my-player', label: 'My player page', show: can.player(user) },
    { to: '/scorer', label: 'My matches', show: can.score(user) },
    { to: '/assistant', label: 'Assistant', show: ai },
    { to: '/admin', label: 'Admin', show: can.admin(user) },
  ].filter((l) => l.show)
}

/** Fired after notifications are marked read so the bell updates immediately. */
export const NOTIFICATIONS_CHANGED = 'arenahub:notifications'

/** Unread notifications: pushed live, refreshed on navigation, polled only as a fallback. */
function NotificationBell({ userId }: { userId: number }) {
  const { pathname } = useLocation()
  const [count, setCount] = useState(0)
  const connected = useRealtimeConnected()
  const seq = useRef(0)
  const load = useCallback(() => {
    const mine = ++seq.current
    notificationsApi.unreadCount().then((c) => mine === seq.current && setCount(c), () => {})
  }, [])
  useLiveTopics([`user:${userId}`], load)
  useEffect(() => {
    load()
    const t = setInterval(() => !document.hidden && load(), connected ? LIVE_FALLBACK_MS * 4 : 20000)
    window.addEventListener(NOTIFICATIONS_CHANGED, load)
    return () => {
      seq.current++
      clearInterval(t)
      window.removeEventListener(NOTIFICATIONS_CHANGED, load)
    }
  }, [pathname, load, connected])
  return (
    <Link
      to="/notifications"
      aria-label={count ? `Notifications, ${count} unread` : 'Notifications'}
      className="relative flex size-8 items-center justify-center border border-background/30 transition-colors hover:bg-background hover:text-foreground"
    >
      <Bell className="size-4" aria-hidden />
      {count ? (
        <span className="absolute -right-2 -top-2 min-w-5 bg-primary px-1 text-center font-mono text-[10px] font-bold leading-5 text-primary-foreground">
          {count > 99 ? '99+' : count}
        </span>
      ) : null}
    </Link>
  )
}

export function AppNav() {
  const { user, loading, logout } = useAuth()
  const { pathname, search } = useLocation()
  const [open, setOpen] = useState(false)
  useEffect(() => setOpen(false), [pathname])
  const next = encodeURIComponent(pathname + search)
  const ai = useAiEnabled(!!user)
  const links = navLinks(user, !!user && !!ai)
  const link = ({ isActive }: { isActive: boolean }) =>
    cn('transition-colors hover:text-primary-ink', isActive && 'text-primary-ink')
  return (
    <header className="fixed inset-x-0 top-0 z-50 bg-foreground text-background">
      <nav className="mx-auto flex h-12 max-w-[1600px] items-center justify-between gap-4 px-4 md:px-8" aria-label="Main">
        <Link to="/" className="flex shrink-0 items-center gap-2 font-mono text-sm font-bold tracking-widest">
          <span className="inline-block size-3 rotate-45 bg-primary" aria-hidden />
          ARENAHUB
        </Link>
        <ul className="hidden items-center gap-6 font-mono text-xs uppercase tracking-widest xl:flex">
          {links.map((l) => (
            <li key={l.to}>
              <NavLink to={l.to} end={l.to === '/live'} className={link}>
                {l.label}
              </NavLink>
            </li>
          ))}
        </ul>
        <div className="flex items-center gap-3">
          {loading ? null : user ? (
            <>
              <NotificationBell key={user.id} userId={user.id} />
              <span className="hidden flex-col items-end leading-tight xl:flex">
                <span className="text-sm font-semibold">{user.name}</span>
                <span className="font-mono text-[10px] uppercase tracking-widest text-primary-ink">{ROLE_LABEL[user.role]}</span>
              </span>
              <button
                type="button"
                onClick={logout}
                aria-label="Log out"
                className="hidden items-center gap-2 border border-background/30 px-2.5 py-1.5 font-mono text-xs font-bold uppercase tracking-widest transition-colors hover:bg-background hover:text-foreground sm:flex"
              >
                <LogOut className="size-3.5" aria-hidden /> <span className="hidden md:inline">Log out</span>
              </button>
            </>
          ) : (
            <Link
              to={`/login?next=${next}`}
              className="hidden font-mono text-xs font-bold uppercase tracking-widest transition-colors hover:text-primary-ink sm:block"
            >
              Log in
            </Link>
          )}
          {!user || canBroadcast(user) ? (
            <Link
              to="/live/new"
              className="hidden items-center gap-2 bg-primary px-3 py-1.5 font-mono text-xs font-bold uppercase tracking-widest text-primary-foreground transition-transform hover:-skew-x-12 sm:flex"
            >
              <span className="size-2 animate-blink rounded-full bg-foreground" aria-hidden />
              Go live
            </Link>
          ) : null}
          <button
            type="button"
            onClick={() => setOpen((o) => !o)}
            aria-expanded={open}
            aria-controls="app-menu"
            aria-label={open ? 'Close menu' : 'Open menu'}
            className="flex size-8 items-center justify-center border border-background/30 xl:hidden"
          >
            {open ? <X className="size-4" aria-hidden /> : <Menu className="size-4" aria-hidden />}
          </button>
        </div>
      </nav>
      <div className="h-0.5 bg-primary" aria-hidden />
      {open ? (
        <div id="app-menu" className="border-b-2 border-primary bg-foreground xl:hidden">
          <ul className="mx-auto flex max-w-[1600px] flex-col px-4 py-2 font-mono text-sm uppercase tracking-widest md:px-8">
            {links.map((l) => (
              <li key={l.to}>
                <NavLink to={l.to} end={l.to === '/live'} className={({ isActive }) => cn('block py-3', isActive && 'text-primary-ink')}>
                  {l.label}
                </NavLink>
              </li>
            ))}
            {!user || canBroadcast(user) ? (
              <li>
                <Link to="/live/new" className="block py-3 text-primary-ink">
                  Go live
                </Link>
              </li>
            ) : null}
            <li className="border-t border-background/20">
              {user ? (
                <button type="button" onClick={logout} className="w-full py-3 text-left uppercase">
                  Log out · {user.name}
                </button>
              ) : (
                <Link to={`/login?next=${next}`} className="block py-3">
                  Log in
                </Link>
              )}
            </li>
          </ul>
        </div>
      ) : null}
    </header>
  )
}

/** The first thing the Tab key reaches: jumps past the menu to the page itself. */
export function SkipLink() {
  return (
    <a
      href="#main"
      onClick={(e) => {
        e.preventDefault()
        document.getElementById('main')?.focus()
      }}
      className="sr-only bg-primary px-4 py-2 font-mono text-xs font-bold uppercase tracking-widest text-primary-foreground focus:not-sr-only focus:fixed focus:left-4 focus:top-2 focus:z-[60]"
    >
      Skip to content
    </a>
  )
}

export function Page({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <>
      <SkipLink />
      <AppNav />
      <main id="main" tabIndex={-1} className={cn('relative min-h-screen pt-12 outline-none', className)}>
        {children}
      </main>
    </>
  )
}

export function Tag({ children, className }: { children: ReactNode; className?: string }) {
  return <span className={cn('font-mono text-xs uppercase tracking-widest opacity-70', className)}>[ {children} ]</span>
}

/* ---------------------------------------------------------------- buttons & inputs */

type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'solid' | 'outline' | 'primary' | 'ghost' }

export function Btn({ variant = 'outline', className, ...rest }: BtnProps) {
  return (
    <button
      type="button"
      {...rest}
      className={cn(
        'inline-flex items-center justify-center gap-2 px-4 py-3 font-mono text-xs font-bold uppercase tracking-widest transition-colors disabled:pointer-events-none disabled:opacity-40',
        variant === 'solid' && 'bg-foreground text-background hover:bg-primary hover:text-primary-foreground',
        variant === 'primary' && 'bg-primary text-primary-foreground hover:bg-foreground hover:text-background',
        variant === 'outline' && 'border-2 border-foreground hover:bg-foreground hover:text-background',
        variant === 'ghost' && 'hover:bg-foreground/10',
        className,
      )}
    />
  )
}

export const inputCls =
  'w-full border-2 border-foreground bg-background px-3 py-2.5 font-mono text-sm outline-none transition-colors placeholder:opacity-40 focus:bg-foreground focus:text-background'

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="flex flex-col gap-2">
      <span className="font-mono text-xs uppercase tracking-widest opacity-70">{label}</span>
      {children}
      {hint ? <span className="text-sm opacity-60">{hint}</span> : null}
    </label>
  )
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
  tone = 'dark',
}: {
  value: T
  options: { value: T; label: ReactNode }[]
  onChange: (v: T) => void
  label: string
  tone?: 'dark' | 'accent'
}) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap border-2 border-foreground">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          aria-pressed={value === o.value}
          onClick={() => onChange(o.value)}
          className={cn(
            'flex flex-1 items-center justify-center gap-2 px-4 py-2 font-mono text-xs font-bold uppercase tracking-widest transition-colors',
            value === o.value
              ? tone === 'accent'
                ? 'bg-accent text-accent-foreground'
                : 'bg-foreground text-background'
              : 'hover:bg-foreground/10',
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      onClick={() => onChange(!checked)}
      className="flex items-center justify-between gap-4 border-2 border-foreground px-3 py-2.5 text-left font-mono text-xs font-bold uppercase tracking-widest"
    >
      {label}
      <span className={cn('relative h-5 w-10 border-2 border-foreground transition-colors', checked && 'bg-primary')}>
        <span
          className={cn(
            'absolute top-0.5 size-3 bg-foreground transition-[left]',
            checked ? 'left-[calc(100%-0.875rem)]' : 'left-0.5',
          )}
        />
      </span>
    </button>
  )
}

/**
 * Copy text to the clipboard. The async Clipboard API only exists on secure pages (https / localhost),
 * so on plain http (e.g. a phone opening http://192.168.x.x:3000) fall back to a hidden textarea.
 */
export async function copyText(value: string): Promise<boolean> {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(value)
      return true
    }
  } catch {
    /* fall through to the legacy path */
  }
  const ta = document.createElement('textarea')
  ta.value = value
  ta.setAttribute('readonly', '')
  ta.style.position = 'fixed'
  ta.style.opacity = '0'
  document.body.appendChild(ta)
  ta.select()
  ta.setSelectionRange(0, value.length)
  let ok = false
  try {
    ok = document.execCommand('copy')
  } catch {
    ok = false
  }
  ta.remove()
  return ok
}

export function CopyField({ label, value, secret = false }: { label: string; value: string; secret?: boolean }) {
  const [shown, setShown] = useState(!secret)
  const [copied, setCopied] = useState<'yes' | 'failed' | null>(null)
  const copy = async () => {
    const ok = await copyText(value)
    // If even the fallback is blocked, reveal the value so it can be long-pressed and copied by hand.
    if (!ok) setShown(true)
    setCopied(ok ? 'yes' : 'failed')
    setTimeout(() => setCopied(null), ok ? 1400 : 4000)
  }
  return (
    <div className="flex flex-col gap-2">
      <span className="font-mono text-xs uppercase tracking-widest opacity-70">{label}</span>
      <div className="flex border-2 border-foreground">
        <code
          className={cn(
            'min-w-0 flex-1 select-all px-3 py-2.5 font-mono text-sm',
            copied === 'failed' ? 'break-all' : 'truncate',
          )}
        >
          {shown ? value : '•'.repeat(Math.min(28, value.length))}
        </code>
        {secret ? (
          <button
            type="button"
            onClick={() => setShown((s) => !s)}
            aria-label={shown ? `Hide ${label}` : `Show ${label}`}
            className="border-l-2 border-foreground px-3 transition-colors hover:bg-foreground hover:text-background"
          >
            {shown ? <EyeOff className="size-4" aria-hidden /> : <Eye className="size-4" aria-hidden />}
          </button>
        ) : null}
        <button
          type="button"
          onClick={copy}
          aria-label={`Copy ${label}`}
          className={cn(
            'border-l-2 border-foreground px-3 transition-colors hover:bg-foreground hover:text-background',
            copied === 'yes' && 'bg-primary text-primary-foreground',
          )}
        >
          {copied === 'yes' ? <Check className="size-4" aria-hidden /> : <Copy className="size-4" aria-hidden />}
        </button>
      </div>
      {copied === 'failed' ? (
        <span role="status" className="font-mono text-[10px] uppercase tracking-widest text-primary-ink">
          Couldn't copy automatically: long-press the text to select and copy it.
        </span>
      ) : null}
    </div>
  )
}

/* ---------------------------------------------------------------- badges */

export function LiveBadge({ live, className }: { live: boolean; className?: string }) {
  return (
    <span
      className={cn(
        'flex items-center gap-2 whitespace-nowrap px-3 py-1.5 font-mono text-xs font-bold uppercase tracking-widest',
        live ? 'bg-primary text-primary-foreground' : 'bg-foreground text-background',
        className,
      )}
    >
      <span className={cn('size-2 rounded-full', live ? 'animate-blink bg-foreground' : 'bg-muted')} aria-hidden />
      {live ? 'Live' : 'Off air'}
    </span>
  )
}

export function ViewerBadge({ count, className }: { count: number; className?: string }) {
  return (
    <span className={cn('flex items-center gap-2 bg-foreground px-3 py-1.5 font-mono text-xs text-background', className)}>
      <Users className="size-3.5" aria-hidden /> {count.toLocaleString()}
      <span className="sr-only">watching</span>
    </span>
  )
}

export function ErrorBar({ children }: { children: ReactNode }) {
  return (
    <div role="alert" className="border-2 border-foreground bg-primary px-4 py-3 font-mono text-xs font-bold uppercase tracking-widest text-primary-foreground">
      {children}
    </div>
  )
}

/* ---------------------------------------------------------------- helpers */

export const SPORT_IMAGE: Record<Sport, string> = {
  football: '/images/football.png',
  cricket: '/images/cricket.png',
  esports: '/images/esports.png',
  other: '/images/broadcast.png',
}

export const SPORTS: { value: Sport; label: string }[] = [
  { value: 'football', label: 'Football' },
  { value: 'cricket', label: 'Cricket' },
  { value: 'esports', label: 'Esports' },
  { value: 'other', label: 'Other' },
]

/** Poll an async loader on an interval; pauses while the tab is hidden. */
export function usePoll<T>(load: () => Promise<T>, ms: number, deps: unknown[] = [], live: string[] = []) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<Error | null>(null)
  const loadRef = useRef(load)
  loadRef.current = load

  const loaded = useRef(false)
  useEffect(() => {
    loaded.current = false
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)

  const refresh = useCallback(async () => {
    try {
      setData(await loadRef.current())
      loaded.current = true
      setError(null)
    } catch (e) {
      setError(e as Error)
    }
  }, [])

  // With live topics and an open socket, changes arrive as events; polling slows to a safety net.
  const connected = useRealtimeConnected()
  const every = live.length && connected ? Math.max(ms, LIVE_FALLBACK_MS) : ms
  useLiveTopics(live, refresh)

  useEffect(() => {
    let alive = true
    let timer: ReturnType<typeof setTimeout>
    let first = true
    const tick = async () => {
      // Don't refetch just because the interval changed; the data is still fresh.
      if (!document.hidden && (!first || !loaded.current)) await refresh()
      first = false
      if (alive) timer = setTimeout(tick, every)
    }
    tick()
    return () => {
      alive = false
      clearTimeout(timer)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [every, refresh, ...deps])

  return { data, error, refresh, setData }
}

export function useNow(ms = 1000) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), ms)
    return () => clearInterval(t)
  }, [ms])
  return now
}

export function formatDuration(totalSeconds: number) {
  const s = Math.max(0, Math.floor(totalSeconds))
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = s % 60
  const mm = String(m).padStart(2, '0')
  const ss = String(sec).padStart(2, '0')
  return h ? `${h}:${mm}:${ss}` : `${mm}:${ss}`
}

export function timeAgo(iso: string | null, now = Date.now()) {
  if (!iso) return 'Never'
  const sec = Math.round((now - new Date(iso).getTime()) / 1000)
  if (sec < 60) return 'Just now'
  if (sec < 3600) return `${Math.floor(sec / 60)}m ago`
  if (sec < 86400) return `${Math.floor(sec / 3600)}h ago`
  return `${Math.floor(sec / 86400)}d ago`
}
