// Shared building blocks for the app pages (tournaments, teams, scorer, admin).
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { motion } from 'motion/react'
import { Loader2 } from 'lucide-react'
import { STATUS_LABEL, type Match, type TeamStatus, type TournamentStatus } from '@/lib/api'
import { cn } from '@/lib/utils'
import { Btn, Tag } from './ui'

/* ---------------------------------------------------------------- data loading */

/** Load once (and whenever deps change); `reload()` refetches without blanking the page. */
export function useLoad<T>(load: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<Error | null>(null)
  const loadRef = useRef(load)
  loadRef.current = load
  const seq = useRef(0)

  const reload = useCallback(async () => {
    const mine = ++seq.current
    try {
      const d = await loadRef.current()
      if (mine === seq.current) {
        setData(d)
        setError(null)
      }
    } catch (e) {
      if (mine === seq.current) setError(e as Error)
    }
  }, [])

  useEffect(() => {
    setData(null)
    setError(null)
    void reload()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)

  return { data, error, reload, setData }
}

/* ---------------------------------------------------------------- layout */

export function PageHeader({
  tag,
  title,
  meta,
  actions,
}: {
  tag: ReactNode
  title: ReactNode
  meta?: ReactNode
  actions?: ReactNode
}) {
  return (
    <div className="flex flex-col gap-6 md:flex-row md:items-end md:justify-between">
      <div className="flex min-w-0 flex-col gap-4">
        <Tag>{tag}</Tag>
        <h1 className="display overflow-hidden text-6xl md:text-8xl">
          <motion.span
            className="block"
            initial={{ y: '100%' }}
            animate={{ y: 0 }}
            transition={{ duration: 0.7, ease: [0.16, 1, 0.3, 1] }}
          >
            {title}
          </motion.span>
        </h1>
        {meta ? <div className="flex flex-wrap items-center gap-3 text-sm">{meta}</div> : null}
      </div>
      {actions ? <div className="flex flex-wrap gap-3">{actions}</div> : null}
    </div>
  )
}

export function Container({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn('mx-auto flex max-w-[1600px] flex-col gap-8 px-4 py-10 md:px-8', className)}>{children}</div>
}

export function Loading({ label = 'Loading' }: { label?: string }) {
  return (
    <div role="status" className="flex items-center gap-3 py-10 font-mono text-xs uppercase tracking-widest">
      <Loader2 className="size-4 animate-spin text-primary" aria-hidden /> {label}
    </div>
  )
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-start gap-3 border-2 border-dashed border-foreground p-8 md:p-10">
      <span className="display text-4xl md:text-6xl">{title}</span>
      {children ? <div className="max-w-xl opacity-70">{children}</div> : null}
    </div>
  )
}

export const ctaCls =
  'clip-slash inline-flex items-center gap-2 bg-foreground px-6 py-4 font-mono text-sm font-bold uppercase tracking-widest text-background transition-colors hover:bg-primary hover:text-primary-foreground disabled:pointer-events-none disabled:opacity-40'

export const outlineCls =
  'inline-flex items-center gap-2 border-2 border-foreground px-5 py-3 font-mono text-xs font-bold uppercase tracking-widest transition-colors hover:bg-foreground hover:text-background'

/* ---------------------------------------------------------------- badges */

const STATUS_STYLE: Record<TournamentStatus | TeamStatus | Match['status'], string> = {
  draft: 'border-dashed border-foreground/60',
  registration_open: 'border-accent bg-accent text-accent-foreground',
  registration_closed: 'border-foreground',
  in_progress: 'border-primary bg-primary text-primary-foreground',
  completed: 'border-foreground bg-foreground text-background',
  pending: 'border-dashed border-foreground',
  approved: 'border-foreground bg-foreground text-background',
  rejected: 'border-primary text-primary line-through',
  changes_requested: 'border-accent bg-accent text-accent-foreground',
  scheduled: 'border-foreground/40',
}

export function StatusBadge({
  status,
  children,
  className,
}: {
  status: keyof typeof STATUS_STYLE
  children?: ReactNode
  className?: string
}) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 whitespace-nowrap border-2 px-2 py-0.5 font-mono text-[10px] font-bold uppercase tracking-widest',
        STATUS_STYLE[status],
        className,
      )}
    >
      {status === 'in_progress' ? <span className="size-1.5 animate-blink rounded-full bg-foreground" aria-hidden /> : null}
      {children ?? STATUS_LABEL[status]}
    </span>
  )
}

/* ---------------------------------------------------------------- confirm */

/** Two-step button for destructive actions (no browser confirm dialogs). */
export function ConfirmButton({
  label,
  confirmLabel = 'Yes, do it',
  question,
  onConfirm,
  disabled,
  icon,
  tone = 'light',
}: {
  label: ReactNode
  confirmLabel?: string
  question: string
  onConfirm: () => void | Promise<void>
  disabled?: boolean
  icon?: ReactNode
  tone?: 'light' | 'dark'
}) {
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  if (!asking) {
    return (
      <Btn
        variant="ghost"
        disabled={disabled}
        onClick={() => setAsking(true)}
        className={cn('text-primary', tone === 'dark' ? 'hover:bg-background/10' : 'hover:bg-foreground/10')}
      >
        {icon}
        {label}
      </Btn>
    )
  }
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-sm">{question}</span>
      <Btn
        variant="primary"
        disabled={busy}
        onClick={async () => {
          setBusy(true)
          try {
            await onConfirm()
          } finally {
            setBusy(false)
            setAsking(false)
          }
        }}
      >
        {confirmLabel}
      </Btn>
      <Btn variant="ghost" className={tone === 'dark' ? 'hover:bg-background/10' : ''} onClick={() => setAsking(false)}>
        Cancel
      </Btn>
    </div>
  )
}

/* ---------------------------------------------------------------- formatting */

/** "2027-01-05 15:00" ⇄ the value a datetime-local input wants ("2027-01-05T15:00"). */
export const toInputDateTime = (s: string | null) => (s ? s.replace(' ', 'T').slice(0, 16) : '')
export const fromInputDateTime = (s: string) => (s ? s.replace('T', ' ') : null)

export function formatWhen(s: string | null): string {
  if (!s) return 'Time TBA'
  const d = new Date(s.replace(' ', 'T'))
  if (Number.isNaN(d.getTime())) return s
  return d.toLocaleString([], { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

export function formatDate(s: string | null): string {
  if (!s) return 'TBA'
  const d = new Date(`${s}T00:00`)
  if (Number.isNaN(d.getTime())) return s
  return d.toLocaleDateString([], { day: 'numeric', month: 'short', year: 'numeric' })
}
