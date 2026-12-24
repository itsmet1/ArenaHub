import { NavLink } from 'react-router-dom'
import { cn } from '@/lib/utils'

const TABS = [
  { to: '/admin/users', label: 'Users' },
  { to: '/admin/tournaments', label: 'Tournaments' },
  { to: '/admin/audit', label: 'Audit log' },
]

/** Switches between the admin pages. */
export function AdminTabs() {
  return (
    <nav aria-label="Admin" className="flex flex-wrap border-b-2 border-foreground">
      {TABS.map((t) => (
        <NavLink
          key={t.to}
          to={t.to}
          className={({ isActive }) =>
            cn(
              'px-4 py-3 font-mono text-xs font-bold uppercase tracking-widest transition-colors',
              isActive ? 'bg-foreground text-background' : 'hover:bg-foreground/10',
            )
          }
        >
          {t.label}
        </NavLink>
      ))}
    </nav>
  )
}
