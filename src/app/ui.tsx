import { useCallback, useEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { Check, Copy, Eye, EyeOff, LogOut, Users } from 'lucide-react'
import { cn } from '@/lib/utils'
import { ROLE_LABEL, canBroadcast, type Sport } from '@/lib/api'
import { useAuth } from '@/lib/auth'

/* ---------------------------------------------------------------- app chrome */

export function AppNav() {
  const { user, loading, logout } = useAuth()
  const { pathname, search } = useLocation()
  const next = encodeURIComponent(pathname + search)
  const link = ({ isActive }: { isActive: boolean }) =>
    cn('transition-colors hover:text-primary', isActive && 'text-primary')
  return (
    <header className="fixed inset-x-0 top-0 z-50 bg-foreground text-background">
      <nav className="mx-auto flex h-12 max-w-[1600px] items-center justify-between gap-4 px-4 md:px-8" aria-label="Main">
        <Link to="/" className="flex items-center gap-2 font-mono text-sm font-bold tracking-widest">
          <span className="inline-block size-3 rotate-45 bg-primary" aria-hidden />
          ARENAHUB
        </Link>
        <ul className="flex items-center gap-6 font-mono text-xs uppercase tracking-widest">
          <li>
            <NavLink to="/live" end className={link}>
              Watch
            </NavLink>
          </li>
          <li className="hidden sm:block">
            <Link to="/#stream" className="transition-colors hover:text-primary">
              How it works
            </Link>
          </li>
        </ul>
        <div className="flex items-center gap-3">
          {loading ? null : user ? (
            <>
              <span className="hidden flex-col items-end leading-tight md:flex">
                <span className="text-sm font-semibold">{user.name}</span>
                <span className="font-mono text-[10px] uppercase tracking-widest text-primary">{ROLE_LABEL[user.role]}</span>
              </span>
              <button
                type="button"
                onClick={logout}
                aria-label="Log out"
                className="flex items-center gap-2 border border-background/30 px-2.5 py-1.5 font-mono text-xs font-bold uppercase tracking-widest transition-colors hover:bg-background hover:text-foreground"
              >
                <LogOut className="size-3.5" aria-hidden /> <span className="hidden sm:inline">Log out</span>
              </button>
            </>
          ) : (
            <Link
              to={`/login?next=${next}`}
              className="font-mono text-xs font-bold uppercase tracking-widest transition-colors hover:text-primary"
            >
              Log in
            </Link>
          )}
          {!user || canBroadcast(user) ? (
            <Link
              to="/live/new"
              className="flex items-center gap-2 bg-primary px-3 py-1.5 font-mono text-xs font-bold uppercase tracking-widest text-primary-foreground transition-transform hover:-skew-x-12"
            >
              <span className="size-2 animate-blink rounded-full bg-foreground" aria-hidden />
              Go live
            </Link>
          ) : null}
        </div>
      </nav>
      <div className="h-0.5 bg-primary" aria-hidden />
    </header>
  )
}

export function Page({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <>
      <AppNav />
      <main className={cn('relative min-h-screen pt-12', className)}>{children}</main>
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

export function CopyField({ label, value, secret = false }: { label: string; value: string; secret?: boolean }) {
  const [shown, setShown] = useState(!secret)
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value)
      setCopied(true)
      setTimeout(() => setCopied(false), 1400)
    } catch {
      /* clipboard blocked */
    }
  }
  return (
    <div className="flex flex-col gap-2">
      <span className="font-mono text-xs uppercase tracking-widest opacity-70">{label}</span>
      <div className="flex border-2 border-foreground">
        <code className="min-w-0 flex-1 truncate px-3 py-2.5 font-mono text-sm">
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
            copied && 'bg-primary text-primary-foreground',
          )}
        >
          {copied ? <Check className="size-4" aria-hidden /> : <Copy className="size-4" aria-hidden />}
        </button>
      </div>
    </div>
  )
}

/* ---------------------------------------------------------------- badges */

export function LiveBadge({ live, className }: { live: boolean; className?: string }) {
  return (
    <span
      className={cn(
        'flex items-center gap-2 px-3 py-1.5 font-mono text-xs font-bold uppercase tracking-widest',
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
export function usePoll<T>(load: () => Promise<T>, ms: number, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<Error | null>(null)
  const loadRef = useRef(load)
  loadRef.current = load

  const refresh = useCallback(async () => {
    try {
      setData(await loadRef.current())
      setError(null)
    } catch (e) {
      setError(e as Error)
    }
  }, [])

  useEffect(() => {
    let alive = true
    let timer: ReturnType<typeof setTimeout>
    const tick = async () => {
      if (!document.hidden) await refresh()
      if (alive) timer = setTimeout(tick, ms)
    }
    tick()
    return () => {
      alive = false
      clearTimeout(timer)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ms, refresh, ...deps])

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
