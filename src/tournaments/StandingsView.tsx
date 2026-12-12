import { motion } from 'motion/react'
import type { Standings, Tournament } from '@/lib/api'
import { cn } from '@/lib/utils'
import { Empty } from '@/app/kit'

/** League points table + stat leaders, styled like the landing page's "The Table". */
export function StandingsView({ data, tournament }: { data: Standings; tournament: Tournament }) {
  if (!data.table.length) return <Empty title="No teams yet">The table fills in once teams are approved.</Empty>

  const unit = tournament.category === 'esports' ? 'maps' : 'goals'
  const stats = [
    { label: 'Most wins', s: data.most_wins, suffix: 'W' },
    { label: 'Best attack', s: data.best_attack, suffix: 'GF' },
    { label: 'Best defence', s: data.best_defence, suffix: 'GA' },
  ]

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <div className="flex flex-col border-2 border-foreground lg:col-span-2">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b-2 border-foreground bg-foreground px-4 py-3 text-background">
          <span className="font-mono text-xs uppercase tracking-widest">{tournament.name} · League</span>
          <span className="font-mono text-xs uppercase tracking-widest opacity-70">
            {data.matches_played}/{data.matches_total} played
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[620px] font-mono text-sm">
            <caption className="sr-only">League points table</caption>
            <thead>
              <tr className="border-b border-foreground/20 text-left text-xs uppercase tracking-widest opacity-60">
                <th scope="col" className="w-12 px-4 py-3">#</th>
                <th scope="col" className="px-4 py-3">Team</th>
                {['P', 'W', 'D', 'L', 'GF', 'GA', 'GD'].map((h) => (
                  <th key={h} scope="col" className="px-2 py-3 text-right">
                    {h}
                  </th>
                ))}
                <th scope="col" className="px-4 py-3 text-right">Pts</th>
              </tr>
            </thead>
            <tbody>
              {data.table.map((r, i) => (
                <motion.tr
                  key={r.team_id}
                  layout
                  transition={{ type: 'spring', stiffness: 380, damping: 34 }}
                  className={cn('border-b border-foreground/10', i === 0 && r.played > 0 && 'bg-primary text-primary-foreground')}
                >
                  <td className="px-4 py-3 font-bold">{String(i + 1).padStart(2, '0')}</td>
                  <td className="px-4 py-3 font-sans text-base font-bold uppercase">{r.team_name}</td>
                  <td className="px-2 py-3 text-right">{r.played}</td>
                  <td className="px-2 py-3 text-right">{r.won}</td>
                  <td className="px-2 py-3 text-right">{r.drawn}</td>
                  <td className="px-2 py-3 text-right">{r.lost}</td>
                  <td className="px-2 py-3 text-right">{r.goals_for}</td>
                  <td className="px-2 py-3 text-right">{r.goals_against}</td>
                  <td className="px-2 py-3 text-right">{r.goal_difference > 0 ? `+${r.goal_difference}` : r.goal_difference}</td>
                  <td className="px-4 py-3 text-right text-lg font-bold">{r.points}</td>
                </motion.tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="px-4 py-3 font-mono text-[10px] uppercase tracking-widest opacity-60">
          Win {tournament.points_win} · Draw {tournament.points_draw} · Loss {tournament.points_loss} · Ties: points → {unit}{' '}
          difference → {unit} scored
        </p>
      </div>

      <ul className="grid content-start gap-px border-2 border-foreground bg-foreground" aria-label="Statistics">
        {stats.map(({ label, s, suffix }) => (
          <li key={label} className="flex items-center justify-between gap-4 bg-background px-5 py-4">
            <div className="flex flex-col">
              <span className="font-mono text-xs uppercase tracking-widest opacity-60">{label}</span>
              <span className="text-xl font-bold uppercase">{s ? s.team_name : '—'}</span>
            </div>
            <span className="font-mono text-lg font-bold text-accent">{s ? `${s.value} ${suffix}` : ''}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
