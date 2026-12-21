import { motion } from 'motion/react'
import type { StandingRow, Standings, Tournament } from '@/lib/api'
import { cn } from '@/lib/utils'
import { Empty } from '@/app/kit'

/** `wide`: only from tablet width up, so the columns that decide the order stay on a phone screen. */
type Column = { head: string; title: string; cell: (r: StandingRow) => string | number; wide?: boolean }

const signed = (n: number) => (n > 0 ? `+${n}` : String(n))
const overs = (balls: number) => `${Math.floor(balls / 6)}.${balls % 6}`
/** "320/40.0": runs and the overs they count against in net run rate. */
const runsPerOvers = (runs: number, balls: number) => (balls ? `${runs}/${overs(balls)}` : '—')
const formatNrr = (nrr: number | null) => (nrr === null ? '—' : `${nrr > 0 ? '+' : nrr < 0 ? '−' : ''}${Math.abs(nrr).toFixed(3)}`)

const GOAL_COLUMNS: Column[] = [
  { head: 'P', title: 'Played', cell: (r) => r.played },
  { head: 'W', title: 'Won', cell: (r) => r.won },
  { head: 'D', title: 'Drawn', cell: (r) => r.drawn },
  { head: 'L', title: 'Lost', cell: (r) => r.lost },
  { head: 'GF', title: 'Scored', cell: (r) => r.goals_for },
  { head: 'GA', title: 'Conceded', cell: (r) => r.goals_against },
  { head: 'GD', title: 'Difference', cell: (r) => signed(r.goal_difference) },
]

const CRICKET_COLUMNS: Column[] = [
  { head: 'P', title: 'Played', cell: (r) => r.played },
  { head: 'W', title: 'Won', cell: (r) => r.won },
  { head: 'L', title: 'Lost', cell: (r) => r.lost },
  { head: 'T', title: 'Tied', cell: (r) => r.drawn, wide: true },
  { head: 'NR', title: 'No result', cell: (r) => r.no_result },
  { head: 'For', title: 'Runs scored / overs faced', cell: (r) => runsPerOvers(r.goals_for, r.balls_faced), wide: true },
  { head: 'Against', title: 'Runs conceded / overs bowled', cell: (r) => runsPerOvers(r.goals_against, r.balls_bowled), wide: true },
  { head: 'NRR', title: 'Net run rate', cell: (r) => formatNrr(r.nrr) },
]

/** League points table + stat leaders, styled like the landing page's "The Table". */
export function StandingsView({ data, tournament }: { data: Standings; tournament: Tournament }) {
  if (!data.table.length) return <Empty title="No teams yet">The table fills in once teams are approved.</Empty>

  const cricket = data.cricket
  const unit = tournament.category === 'esports' ? 'maps' : 'goals'
  const columns = cricket ? CRICKET_COLUMNS : GOAL_COLUMNS
  const stats = cricket
    ? [
        { label: 'Most wins', s: data.most_wins, suffix: 'W' },
        { label: 'Most runs', s: data.best_attack, suffix: 'runs' },
        { label: 'Fewest conceded', s: data.best_defence, suffix: 'runs' },
      ]
    : [
        { label: 'Most wins', s: data.most_wins, suffix: 'W' },
        { label: 'Best attack', s: data.best_attack, suffix: 'GF' },
        { label: 'Best defence', s: data.best_defence, suffix: 'GA' },
      ]

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <div className="flex min-w-0 flex-col border-2 border-foreground lg:col-span-2">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b-2 border-foreground bg-foreground px-4 py-3 text-background">
          <span className="font-mono text-xs uppercase tracking-widest">{tournament.name} · League</span>
          <span className="font-mono text-xs uppercase tracking-widest opacity-70">
            {data.matches_played}/{data.matches_total} played
          </span>
        </div>
        <div className="overflow-x-auto">
          <table className={cn('w-full font-mono text-sm', cricket ? 'md:min-w-[620px]' : 'min-w-[620px]')}>
            <caption className="sr-only">{cricket ? 'League table, ranked by points then net run rate' : 'League points table'}</caption>
            <thead>
              <tr className="border-b border-foreground/20 text-left text-xs uppercase tracking-widest opacity-60">
                <th scope="col" className="w-12 px-2 py-3 md:px-4">#</th>
                <th scope="col" className="px-2 py-3 md:px-4">Team</th>
                {columns.map((c) => (
                  <th key={c.head} scope="col" className={cn('px-1.5 py-3 text-right md:px-2', c.wide && 'hidden md:table-cell')}>
                    <abbr title={c.title} className="no-underline">
                      {c.head}
                    </abbr>
                  </th>
                ))}
                <th scope="col" className="px-2 py-3 text-right md:px-4">Pts</th>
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
                  <td className="px-2 py-3 font-bold md:px-4">{String(i + 1).padStart(2, '0')}</td>
                  <td className="px-2 py-3 font-sans text-base font-bold uppercase md:px-4">{r.team_name}</td>
                  {columns.map((c) => (
                    <td key={c.head} className={cn('whitespace-nowrap px-1.5 py-3 text-right md:px-2', c.wide && 'hidden md:table-cell')}>
                      {c.cell(r)}
                    </td>
                  ))}
                  <td className="px-2 py-3 text-right text-lg font-bold md:px-4">{r.points}</td>
                </motion.tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="px-4 py-3 font-mono text-[10px] uppercase tracking-widest opacity-60">
          {cricket ? (
            <>
              Win {tournament.points_win} · Tie or no result {tournament.points_draw} · Loss {tournament.points_loss} · Ties:
              points → net run rate → wins. A side bowled out counts its full {tournament.overs_per_innings ?? 20} overs.
            </>
          ) : (
            <>
              Win {tournament.points_win} · Draw {tournament.points_draw} · Loss {tournament.points_loss} · Ties: points → {unit}{' '}
              difference → {unit} scored
            </>
          )}
        </p>
      </div>

      <ul className="grid content-start gap-px self-start border-2 border-foreground bg-foreground" aria-label="Statistics">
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
