import { useState } from 'react'
import { Link } from 'react-router-dom'
import { History } from 'lucide-react'
import { FORMAT_LABEL, adminApi, can, sportLabel, type Tournament } from '@/lib/api'
import { RequireUser } from '../Gate'
import { Container, Empty, Loading, PageHeader, StatusBadge, useLoad } from '../kit'
import { ErrorBar, Page, Segmented, inputCls, timeAgo } from '../ui'
import { AdminTabs } from './AdminTabs'
import { HideControl } from './HideControl'

type Show = 'all' | 'visible' | 'hidden'

export function AdminTournaments() {
  return (
    <RequireUser allow={can.admin} denied={{ title: 'Admins only', text: 'This page moderates every tournament.' }}>
      <List />
    </RequireUser>
  )
}

function List() {
  const [q, setQ] = useState('')
  const [show, setShow] = useState<Show>('all')
  const hidden = show === 'all' ? undefined : show === 'hidden'
  const { data, error, setData } = useLoad(() => adminApi.tournaments({ q, hidden }), [q, show])
  const update = (t: Tournament) =>
    setData((list) => list?.map((x) => (x.id === t.id ? t : x)).filter((x) => hidden === undefined || !!x.hidden_at === hidden) ?? null)

  return (
    <Page>
      <Container>
        <PageHeader
          tag="Admin"
          title={<>Moder<span className="text-primary-ink">ation</span></>}
          meta={<span className="opacity-80">Every tournament, drafts included. Hiding one takes it off the site for everyone but its organizer.</span>}
        />
        <AdminTabs />
        <div className="flex flex-col gap-3 md:flex-row md:items-center">
          <input
            type="search"
            aria-label="Search tournaments"
            placeholder="Search by name"
            className={`${inputCls} md:max-w-sm`}
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          <Segmented<Show>
            label="Show"
            value={show}
            onChange={setShow}
            options={[{ value: 'all', label: 'All' }, { value: 'visible', label: 'Visible' }, { value: 'hidden', label: 'Hidden' }]}
          />
        </div>
        {error ? <ErrorBar>{error.message}</ErrorBar> : null}
        {!data && !error ? <Loading /> : null}
        {data && !data.length ? <Empty title="No tournaments">Nothing matches that search.</Empty> : null}
        {data && data.length ? (
          <ul className="flex flex-col border-2 border-foreground">
            {data.map((t) => (
              <li key={t.id} className="flex flex-col gap-3 border-b-2 border-foreground p-4 last:border-b-0 md:flex-row md:items-start md:justify-between md:px-6">
                <div className="flex min-w-0 flex-col gap-1.5">
                  <span className="font-mono text-[10px] uppercase tracking-widest opacity-60">
                    {sportLabel(t.sport)} · {FORMAT_LABEL[t.format]} · by {t.organizer.name} · created {timeAgo(t.created_at)}
                  </span>
                  <Link to={`/tournaments/${t.id}`} className="display truncate text-2xl hover:text-primary-ink md:text-3xl">{t.name}</Link>
                  <div className="flex flex-wrap items-center gap-2 text-sm">
                    <StatusBadge status={t.status} />
                    <span className="opacity-70">{t.approved_teams} teams · {t.followers} following</span>
                  </div>
                  {t.hidden_at ? (
                    <p className="border-l-4 border-primary pl-3 text-sm">
                      <strong className="font-mono text-[10px] uppercase tracking-widest text-primary-ink">
                        Hidden {timeAgo(t.hidden_at)}{t.hidden_by ? ` by ${t.hidden_by.name}` : ''}
                      </strong>
                      <br />
                      {t.hidden_reason}
                    </p>
                  ) : null}
                </div>
                <div className="flex shrink-0 flex-wrap items-start gap-2">
                  <Link to={`/admin/audit?tournament=${t.id}`} className="inline-flex items-center gap-2 border-2 border-foreground px-3 py-1.5 font-mono text-[10px] font-bold uppercase tracking-widest hover:bg-foreground hover:text-background">
                    <History className="size-4" aria-hidden /> History
                  </Link>
                  <HideControl t={t} onChange={update} compact />
                </div>
              </li>
            ))}
          </ul>
        ) : null}
      </Container>
    </Page>
  )
}
