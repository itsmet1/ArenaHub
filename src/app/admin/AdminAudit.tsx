import { useSearchParams } from 'react-router-dom'
import { adminApi, can } from '@/lib/api'
import { RequireUser } from '../Gate'
import { Container, PageHeader, outlineCls } from '../kit'
import { Page, Segmented } from '../ui'
import { AdminTabs } from './AdminTabs'
import { AuditList, PAGE } from './AuditList'

const GROUPS = [
  { value: '', label: 'Everything' },
  { value: 'tournament', label: 'Tournaments' },
  { value: 'fixtures', label: 'Fixtures' },
  { value: 'team', label: 'Teams' },
  { value: 'match', label: 'Matches' },
  { value: 'user', label: 'Users' },
  { value: 'channel', label: 'Streams' },
]

export function AdminAudit() {
  return (
    <RequireUser allow={can.admin} denied={{ title: 'Admins only', text: 'The audit log shows every change on the platform.' }}>
      <Log />
    </RequireUser>
  )
}

function Log() {
  const [params, setParams] = useSearchParams()
  const action = params.get('action') ?? ''
  const tournamentId = Number(params.get('tournament')) || undefined
  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    setParams(next, { replace: true })
  }
  return (
    <Page>
      <Container>
        <PageHeader
          tag="Admin"
          title={<>Audit <span className="text-primary-ink">log</span></>}
          meta={<span className="opacity-80">Who changed what, and what it was before. Entries can't be edited or deleted.</span>}
        />
        <AdminTabs />
        <div className="flex flex-col gap-3">
          <Segmented<string> label="Kind of change" value={action} onChange={(v) => set('action', v)} options={GROUPS} />
          {tournamentId ? (
            <div className="flex flex-wrap items-center gap-3 text-sm">
              <span className="font-mono text-xs uppercase tracking-widest">Showing one tournament's history</span>
              <button type="button" className={outlineCls} onClick={() => set('tournament', '')}>Show every tournament</button>
            </div>
          ) : null}
        </div>
        <AuditList
          filterKey={`${action}|${tournamentId ?? ''}`}
          load={(beforeId) => adminApi.auditLog({ action: action || undefined, tournamentId, beforeId, limit: PAGE })}
        />
      </Container>
    </Page>
  )
}
