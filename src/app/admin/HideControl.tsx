import { useId, useState } from 'react'
import { Eye, EyeOff } from 'lucide-react'
import { adminApi, type Tournament } from '@/lib/api'
import { cn } from '@/lib/utils'
import { outlineCls } from '../kit'
import { inputCls } from '../ui'

const MIN = 5
const MAX = 300

/** Admins: hide a tournament (with a reason the organizer is shown), or unhide it. */
export function HideControl({ t, onChange, compact = false }: {
  t: Tournament
  onChange: (t: Tournament) => void
  compact?: boolean
}) {
  const [open, setOpen] = useState(false)
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const id = useId()
  const trimmed = reason.trim().replace(/\s+/g, ' ')
  const btn = cn(outlineCls, compact && 'px-3 py-1.5 text-[10px]')

  const run = async (fn: () => Promise<Tournament>) => {
    setBusy(true)
    setError(null)
    try {
      onChange(await fn())
      setOpen(false)
      setReason('')
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  if (t.hidden_at) {
    return (
      <span className="flex flex-col gap-1">
        <button type="button" className={btn} disabled={busy} onClick={() => run(() => adminApi.unhide(t.id))}>
          <Eye className="size-4" aria-hidden /> Unhide
        </button>
        {error ? <span role="alert" className="font-mono text-[10px] uppercase tracking-widest text-primary-ink">{error}</span> : null}
      </span>
    )
  }
  if (!open) {
    return (
      <button type="button" className={cn(btn, 'border-primary text-primary-ink hover:bg-primary hover:text-primary-foreground')}
              onClick={() => setOpen(true)}>
        <EyeOff className="size-4" aria-hidden /> Hide
      </button>
    )
  }
  return (
    <form
      className="flex w-full max-w-md flex-col gap-2 border-2 border-primary bg-background p-3 text-left text-foreground"
      onSubmit={(e) => {
        e.preventDefault()
        if (trimmed.length >= MIN) void run(() => adminApi.hide(t.id, trimmed))
      }}
    >
      <label htmlFor={id} className="font-mono text-xs uppercase tracking-widest">
        Why hide {t.name}?
      </label>
      <textarea
        id={id}
        autoFocus
        className={cn(inputCls, 'min-h-20 resize-y')}
        maxLength={MAX}
        value={reason}
        onChange={(e) => setReason(e.target.value)}
        placeholder="e.g. Spam: not a real tournament."
      />
      <span className="text-xs opacity-70">
        The organizer sees this. Only they and the admins can see the tournament until it's unhidden. {trimmed.length}/{MAX}
      </span>
      {error ? <span role="alert" className="font-mono text-[10px] uppercase tracking-widest text-primary-ink">{error}</span> : null}
      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={busy || trimmed.length < MIN}
                className={cn(outlineCls, 'border-primary bg-primary text-primary-foreground hover:bg-foreground disabled:opacity-40')}>
          Hide tournament
        </button>
        <button type="button" className={outlineCls} onClick={() => { setOpen(false); setError(null) }}>
          Cancel
        </button>
      </div>
    </form>
  )
}
