import { useState } from 'react'
import { ROLE_LABEL, can, usersApi, type Role, type User } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { cn } from '@/lib/utils'
import { RequireUser } from '../Gate'
import { Container, Loading, PageHeader, useLoad } from '../kit'
import { ErrorBar, Page, Segmented, inputCls } from '../ui'
import { AdminTabs } from '../admin/AdminTabs'

const ROLES = Object.keys(ROLE_LABEL) as Role[]

export function AdminUsers() {
  return (
    <RequireUser allow={can.admin} denied={{ title: 'Admins only', text: 'This page manages every account and role.' }}>
      <Users />
    </RequireUser>
  )
}

function Users() {
  const { user: me } = useAuth()
  const [filter, setFilter] = useState<'' | Role>('')
  const { data, error, reload } = useLoad(() => usersApi.list(filter || undefined), [filter])
  const [actionError, setActionError] = useState<string | null>(null)
  const [busyId, setBusyId] = useState<number | null>(null)

  const act = async (u: User, fn: () => Promise<unknown>) => {
    setBusyId(u.id)
    setActionError(null)
    try {
      await fn()
      await reload()
    } catch (err) {
      setActionError((err as Error).message)
    } finally {
      setBusyId(null)
    }
  }

  return (
    <Page>
      <Container>
        <PageHeader
          tag="Admin"
          title={
            <>
              Users & <span className="text-primary-ink">roles</span>
            </>
          }
          meta={<span className="opacity-80">Sign-up offers Viewer, Player, and Captain. Hand out Organizer and Scorer here.</span>}
        />
        <AdminTabs />
        <Segmented<'' | Role>
          label="Filter by role"
          value={filter}
          onChange={setFilter}
          options={[{ value: '', label: 'All' }, ...ROLES.map((r) => ({ value: r, label: ROLE_LABEL[r] }))]}
        />
        {error ? <ErrorBar>{error.message}</ErrorBar> : null}
        {actionError ? <ErrorBar>{actionError}</ErrorBar> : null}
        {!data && !error ? <Loading /> : null}
        {data ? (
          <div className="relative overflow-x-auto border-2 border-foreground">
            <table className="w-full min-w-[720px] text-sm">
              <caption className="sr-only">Users</caption>
              <thead className="bg-foreground text-background">
                <tr className="text-left font-mono text-xs uppercase tracking-widest">
                  <th scope="col" className="px-4 py-3">Name</th>
                  <th scope="col" className="px-4 py-3">Email</th>
                  <th scope="col" className="px-4 py-3">Role</th>
                  <th scope="col" className="px-4 py-3">Status</th>
                  <th scope="col" className="px-4 py-3 text-right">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.map((u) => {
                  const self = u.id === me?.id
                  return (
                    <tr key={u.id} className={cn('border-b border-foreground/15', !u.is_active && 'opacity-50')}>
                      <td className="px-4 py-3 font-bold uppercase">
                        {u.name}
                        {self ? <span className="ml-2 font-mono text-[10px] text-primary-ink">(you)</span> : null}
                      </td>
                      <td className="px-4 py-3 font-mono text-xs">{u.email}</td>
                      <td className="px-4 py-2">
                        <select
                          aria-label={`Role for ${u.name}`}
                          className={cn(inputCls, 'py-1.5')}
                          value={u.role}
                          disabled={self || busyId === u.id}
                          onChange={(e) => act(u, () => usersApi.setRole(u.id, e.target.value as Role))}
                        >
                          {ROLES.map((r) => (
                            <option key={r} value={r}>
                              {ROLE_LABEL[r]}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="px-4 py-3 font-mono text-xs uppercase tracking-widest">
                        {u.is_active ? 'Active' : <span className="text-primary-ink">Disabled</span>}
                      </td>
                      <td className="px-4 py-3 text-right">
                        {!self ? (
                          <button
                            type="button"
                            disabled={busyId === u.id}
                            onClick={() => act(u, () => usersApi.setActive(u.id, !u.is_active))}
                            className={cn(
                              'border-2 px-3 py-1.5 font-mono text-[10px] font-bold uppercase tracking-widest transition-colors disabled:opacity-40',
                              u.is_active
                                ? 'border-primary text-primary-ink hover:bg-primary hover:text-primary-foreground'
                                : 'border-foreground hover:bg-foreground hover:text-background',
                            )}
                          >
                            {u.is_active ? 'Disable' : 'Enable'}
                          </button>
                        ) : null}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        ) : null}
      </Container>
    </Page>
  )
}
