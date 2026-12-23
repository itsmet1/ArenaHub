import { motion } from 'motion/react'
import type { StandingRow, Standings, Tournament } from '@/lib/api'
import { cn } from '@/lib/utils'
import { Empty } from '@/app/kit'
import { oversText } from './cricket'

/** `wide`: only from tablet width up, so the columns that decide the order stay on a phone screen. */
type Column = { head: string; title: string; cell: (r: StandingRow) => string | number; wide?: boolean }

const signed = (n: number) => (n > 0 ? `+${n}` : String(n))
/** "320/40.0": runs and the overs they count against in net run rate. */
const runsPerOvers = (runs: number, balls: number) => (balls ? `${runs}/${oversText(balls)}` : '—')
const formatNrr = (nrr: number | null) => (nrr === null ? '—' : `${nrr > 0 ? '+' : nrr < 0 ? '−' : ''}${Math.abs(nrr).toFixed(3)}`)

const GOAL_COLUMNS: Column[] = [
  { head: 'P', title: 'Played', cell: (r) => r.played },
  { head: 'W', title: 'Won', cell: (r) => r.won },
  { head: 'D', title: 'Drawn', cell: (r) => r.drawn },
  { head: 'L', title: 'Lost', cell: (r) => r.lost },
  { head: 'GF', title: 'Scored', cell: (r) => r.goals_for, wide: true },
  { head: 'GA', title: 'Conceded', cell: (r) => r.goals_against, wide: true },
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

/**
 * One points table. `advance` (groups format): the top this many go through, so they're marked and a line
 * runs under the last qualifying place. Without it the leader is highlighted, as in a league.
 */
function PointsTable({
  title,
  status,
  rows,
  columns,
  cricket,
  advance,
}: {
  title: string
  status: string
  rows: StandingRow[]
  columns: Column[]
  cricket: boolean
  advance?: number
}) {
  return (
    <div className="flex min-w-0 flex-col border-2 border-foreground">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b-2 border-foreground bg-foreground px-4 py-3 text-background">
        <span className="font-mono text-xs uppercase tracking-widest">{title}</span>
        <span className="font-mono text-xs uppercase tracking-widest opacity-70">{status}</span>
      </div>
      <div className="relative overflow-x-auto">
        <table className="w-full font-mono text-sm md:min-w-[620px]">
          <caption className="sr-only">
            {title}
            {advance ? `: the top ${advance} go through to the knockout` : cricket ? ', ranked by points then net run rate' : ' points table'}
          </caption>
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
            {rows.map((r, i) => {
              const through = advance !== undefined && i < advance
              return (
                <motion.tr
                  key={r.team_id}
                  layout
                  transition={{ type: 'spring', stiffness: 380, damping: 34 }}
                  className={cn(
                    'border-b border-foreground/10',
                    advance === undefined && i === 0 && r.played > 0 && 'bg-primary text-primary-foreground',
                    through && 'bg-accent/15',
                    advance !== undefined && i === advance - 1 && i < rows.length - 1 && 'border-b-2 border-dashed border-b-primary',
                  )}
                >
                  <td className={cn('px-2 py-3 font-bold md:px-4', through && 'text-primary-ink')}>
                    {String(i + 1).padStart(2, '0')}
                    {through ? <span className="sr-only"> (goes through)</span> : null}
                  </td>
                  <td className="px-2 py-3 font-sans text-base font-bold uppercase md:px-4">{r.team_name}</td>
                  {columns.map((c) => (
                    <td key={c.head} className={cn('whitespace-nowrap px-1.5 py-3 text-right md:px-2', c.wide && 'hidden md:table-cell')}>
                      {c.cell(r)}
                    </td>
                  ))}
                  <td className="px-2 py-3 text-right text-lg font-bold md:px-4">{r.points}</td>
                </motion.tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}

/** League points table (or one table per group) + stat leaders, styled like the landing page's "The Table". */
export function StandingsView({ data, tournament }: { data: Standings; tournament: Tournament }) {
  const grouped = data.groups.length > 0
  if (!grouped && !data.table.length) {
    return tournament.format === 'groups' ? (
      <Empty title="No groups yet">The groups are drawn when the organizer generates the fixtures.</Empty>
    ) : (
      <Empty title="No teams yet">The table fills in once teams are approved.</Empty>
    )
  }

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
  const advance = data.groups[0]?.advance ?? 0

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <div className="flex min-w-0 flex-col gap-6 lg:col-span-2">
        {grouped ? (
          data.groups.map((g) => (
            <PointsTable
              key={g.label}
              title={`Group ${g.label}`}
              status={g.complete ? 'Final' : `${g.table.reduce((n, r) => n + r.played, 0) / 2} played`}
              rows={g.table}
              columns={columns}
              cricket={cricket}
              advance={g.advance}
            />
          ))
        ) : (
          <PointsTable
            title={`${tournament.name} · League`}
            status={`${data.matches_played}/${data.matches_total} played`}
            rows={data.table}
            columns={columns}
            cricket={cricket}
          />
        )}
        <p className="font-mono text-[10px] uppercase tracking-widest opacity-60">
          {grouped ? (
            <>
              Top {advance} of each group (shaded, above the dashed line) go through to the knockout ·{' '}
              {data.matches_played}/{data.matches_total} group matches played ·{' '}
            </>
          ) : null}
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
