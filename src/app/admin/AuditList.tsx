import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChevronDown } from 'lucide-react'
import type { AuditEntry } from '@/lib/api'
import { cn } from '@/lib/utils'
import { Empty, Loading, outlineCls } from '../kit'
import { ErrorBar, timeAgo } from '../ui'

export const PAGE = 30

const ACTION_LABEL: Record<string, string> = {
  'tournament.created': 'Created',
  'tournament.updated': 'Settings changed',
  'tournament.status_changed': 'Status changed',
  'tournament.deleted': 'Deleted',
  'tournament.hidden': 'Hidden',
  'tournament.unhidden': 'Unhidden',
  'fixtures.generated': 'Fixtures generated',
  'fixtures.reset': 'Fixtures reset',
  'team.reviewed': 'Team reviewed',
  'match.updated': 'Match changed',
  'match.result_entered': 'Result entered',
  'match.result_corrected': 'Result corrected',
  'match.result_confirmed': 'Result confirmed',
  'user.role_changed': 'Role changed',
  'user.disabled': 'Account disabled',
  'user.enabled': 'Account enabled',
  'channel.stopped': 'Stream stopped',
  'channel.resumed': 'Stream allowed again',
}

export const actionLabel = (a: string) => ACTION_LABEL[a] ?? a.replace(/[._]/g, ' ')

const fieldLabel = (k: string) => k.replace(/_id$/, '').replaceAll('_', ' ')

function show(v: unknown): string {
  if (v === null || v === undefined || v === '') return '—'
  if (typeof v === 'boolean') return v ? 'yes' : 'no'
  if (typeof v === 'string') return v.replaceAll('_', ' ')
  return typeof v === 'object' ? JSON.stringify(v) : String(v)
}

/**
 * The audit log, newest first, with "Load more". `load(beforeId)` fetches one page; change `filterKey`
 * to start again from the top.
 */
export function AuditList({ load, filterKey, showTournament = true }: {
  load: (beforeId?: number) => Promise<AuditEntry[]>
  filterKey: string
  showTournament?: boolean
}) {
  const [entries, setEntries] = useState<AuditEntry[] | null>(null)
  const [more, setMore] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const loadRef = useRef(load)
  loadRef.current = load
  const seq = useRef(0)

  const fetchPage = useCallback(async (beforeId?: number) => {
    const mine = ++seq.current
    setBusy(true)
    setError(null)
    try {
      const page = await loadRef.current(beforeId)
      if (mine !== seq.current) return
      setEntries((old) => (beforeId && old ? [...old, ...page] : page))
      setMore(page.length === PAGE)
    } catch (err) {
      if (mine === seq.current) setError((err as Error).message)
    } finally {
      if (mine === seq.current) setBusy(false)
    }
  }, [])

  useEffect(() => {
    setEntries(null)
    void fetchPage()
  }, [filterKey, fetchPage])

  if (error && !entries) return <ErrorBar>{error}</ErrorBar>
  if (!entries) return <Loading />
  if (!entries.length) return <Empty title="Nothing yet">Changes show up here as they're made.</Empty>
  return (
    <div className="flex flex-col gap-4">
      <ol className="flex flex-col border-2 border-foreground" aria-label="Audit log">
        {entries.map((e) => (
          <Entry key={e.id} e={e} showTournament={showTournament} />
        ))}
      </ol>
      {error ? <ErrorBar>{error}</ErrorBar> : null}
      {more ? (
        <button type="button" className={cn(outlineCls, 'self-start')} disabled={busy}
                onClick={() => fetchPage(entries[entries.length - 1].id)}>
          {busy ? 'Loading…' : 'Load more'}
        </button>
      ) : null}
    </div>
  )
}

function Entry({ e, showTournament }: { e: AuditEntry; showTournament: boolean }) {
  const keys = [...new Set([...Object.keys(e.before ?? {}), ...Object.keys(e.after ?? {})])]
  return (
    <li className="flex flex-col gap-1.5 border-b-2 border-foreground px-4 py-3 last:border-b-0 md:px-6">
      <span className="flex flex-wrap items-center gap-x-2 gap-y-1 font-mono text-[10px] uppercase tracking-widest opacity-70">
        <span className="bg-foreground px-1.5 py-0.5 text-background">{actionLabel(e.action)}</span>
        <span>{e.actor ? `${e.actor.name} (@${e.actor.username})` : 'A deleted account'}</span>
        <span aria-hidden>·</span>
        <time dateTime={e.created_at} title={new Date(e.created_at).toLocaleString()}>{timeAgo(e.created_at)}</time>
        {showTournament && e.tournament ? (
          <>
            <span aria-hidden>·</span>
            <Link to={`/tournaments/${e.tournament.id}`} className="underline-offset-2 hover:text-primary-ink hover:underline">
              {e.tournament.name}
            </Link>
          </>
        ) : null}
      </span>
      <span className="break-words">{e.summary}</span>
      {keys.length ? (
        <details className="group">
          <summary className="flex w-fit cursor-pointer list-none items-center gap-1 font-mono text-[10px] uppercase tracking-widest opacity-70 hover:opacity-100">
            <ChevronDown className="size-3 transition-transform group-open:rotate-180" aria-hidden /> Before and after
          </summary>
          <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
            {keys.map((k) => (
              <div key={k} className="contents">
                <dt className="font-mono text-xs uppercase tracking-widest opacity-60">{fieldLabel(k)}</dt>
                <dd className="break-words">
                  <span className="opacity-60 line-through decoration-1">{show(e.before?.[k])}</span>
                  {' → '}
                  <strong>{show(e.after?.[k])}</strong>
                </dd>
              </div>
            ))}
          </dl>
        </details>
      ) : null}
    </li>
  )
}
