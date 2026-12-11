import { useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { Crown, ShieldCheck, Users, Gavel, Eye, Check } from 'lucide-react'
import { SectionHead } from './SectionHead'
import { cn } from '@/lib/utils'

const roles = [
  {
    id: 'admin',
    name: 'Admin',
    icon: ShieldCheck,
    line: 'Manages the whole platform.',
    can: ['Approve organizers', 'Moderate tournaments', 'Manage all users', 'Platform settings'],
  },
  {
    id: 'organizer',
    name: 'Organizer',
    icon: Crown,
    line: 'Creates and controls tournaments.',
    can: ['Create tournaments', 'Approve teams', 'Generate fixtures', 'Assign scorers', 'Link live streams'],
  },
  {
    id: 'captain',
    name: 'Team Captain',
    icon: Users,
    line: 'Registers a team and manages players.',
    can: ['Register team', 'Add / remove players', 'Track approval status', 'See upcoming fixtures'],
  },
  {
    id: 'scorer',
    name: 'Scorer',
    icon: Gavel,
    line: 'Updates live scores and match events.',
    can: ['Start / end matches', 'Push score updates', 'Log goals, cards, rounds', 'Only on assigned matches'],
  },
  {
    id: 'viewer',
    name: 'Viewer',
    icon: Eye,
    line: 'Watches matches and follows results.',
    can: ['Browse tournaments', 'Live scoreboard', 'Watch linked stream', 'Brackets & standings'],
  },
]

export function Roles() {
  const [active, setActive] = useState(roles[1].id)
  const role = roles.find((r) => r.id === active)!
  const Icon = role.icon

  return (
    <section id="roles" className="mx-auto flex max-w-[1600px] flex-col gap-14 px-4 py-28 md:px-8">
      <SectionHead
        tag="Who uses it"
        title="Five roles"
        kicker="Every person sees exactly what they need. Permissions are enforced server-side — a scorer can't touch a match they weren't assigned."
      />

      <div className="grid gap-4 lg:grid-cols-12">
        <div className="flex flex-col lg:col-span-5" role="tablist" aria-label="User roles">
          {roles.map((r) => {
            const RIcon = r.icon
            const selected = r.id === active
            return (
              <button
                key={r.id}
                role="tab"
                aria-selected={selected}
                aria-controls="role-panel"
                onClick={() => setActive(r.id)}
                onMouseEnter={() => setActive(r.id)}
                className={cn(
                  'group relative flex items-center justify-between overflow-hidden border-b-2 border-foreground py-5 text-left',
                )}
              >
                {selected ? (
                  <motion.span layoutId="role-bg" className="absolute inset-0 bg-foreground" transition={{ type: 'spring', stiffness: 400, damping: 35 }} />
                ) : null}
                <span
                  className={cn(
                    'relative flex items-center gap-4 px-4 transition-colors',
                    selected ? 'text-background' : 'text-foreground',
                  )}
                >
                  <RIcon className={cn('size-6', selected && 'text-primary')} aria-hidden />
                  <span className="display text-4xl md:text-5xl">{r.name}</span>
                </span>
                <span className={cn('relative px-4 font-mono text-xs', selected ? 'text-primary' : 'opacity-50')}>
                  {r.can.length} perms
                </span>
              </button>
            )
          })}
        </div>

        <div id="role-panel" role="tabpanel" className="relative min-h-[26rem] overflow-hidden bg-accent text-accent-foreground lg:col-span-7">
          <svg className="absolute -right-10 -top-10 size-80 text-accent-foreground opacity-10" viewBox="0 0 100 100" aria-hidden>
            <motion.polygon
              key={role.id}
              points="50,2 98,50 50,98 2,50"
              fill="none"
              stroke="currentColor"
              strokeWidth="1"
              initial={{ rotate: -90, scale: 0.6 }}
              animate={{ rotate: 0, scale: 1 }}
              transition={{ duration: 0.8, ease: [0.16, 1, 0.3, 1] }}
            />
          </svg>
          <AnimatePresence mode="wait">
            <motion.div
              key={role.id}
              initial={{ opacity: 0, x: 40 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: -40 }}
              transition={{ duration: 0.35 }}
              className="relative flex h-full flex-col justify-between gap-10 p-8 md:p-12"
            >
              <div className="flex flex-col gap-4">
                <Icon className="size-10" aria-hidden />
                <h3 className="display text-6xl md:text-8xl">{role.name}</h3>
                <p className="text-xl font-medium">{role.line}</p>
              </div>
              <ul className="grid gap-2 sm:grid-cols-2">
                {role.can.map((c, i) => (
                  <motion.li
                    key={c}
                    initial={{ opacity: 0, y: 12 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.08 * i }}
                    className="flex items-center gap-3 border border-accent-foreground/40 px-4 py-3 font-mono text-sm"
                  >
                    <Check className="size-4 shrink-0" aria-hidden />
                    {c}
                  </motion.li>
                ))}
              </ul>
            </motion.div>
          </AnimatePresence>
        </div>
      </div>
    </section>
  )
}
