import { useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { Check, RotateCcw } from 'lucide-react'
import { SectionHead } from './SectionHead'
import { cn } from '@/lib/utils'

type Row = { team: string; p: number; w: number; d: number; l: number; gf: number; ga: number }
type Fixture = { home: string; away: string; hg: number; ag: number }

const INITIAL: Row[] = [
  { team: 'CS Dept', p: 3, w: 2, d: 1, l: 0, gf: 7, ga: 3 },
  { team: 'Mech', p: 3, w: 2, d: 0, l: 1, gf: 5, ga: 4 },
  { team: 'Civil', p: 3, w: 1, d: 1, l: 1, gf: 4, ga: 4 },
  { team: 'EEE', p: 3, w: 1, d: 0, l: 2, gf: 3, ga: 5 },
  { team: 'Business', p: 3, w: 0, d: 2, l: 1, gf: 2, ga: 3 },
  { team: 'Law', p: 3, w: 0, d: 2, l: 1, gf: 1, ga: 3 },
]

const PENDING: Fixture[] = [
  { home: 'Law', away: 'CS Dept', hg: 2, ag: 1 },
  { home: 'Mech', away: 'Civil', hg: 3, ag: 0 },
  { home: 'Business', away: 'EEE', hg: 2, ag: 2 },
  { home: 'Civil', away: 'CS Dept', hg: 0, ag: 2 },
  { home: 'EEE', away: 'Law', hg: 3, ag: 1 },
  { home: 'Mech', away: 'Business', hg: 1, ag: 1 },
]

const pts = (r: Row) => r.w * 3 + r.d
const gd = (r: Row) => r.gf - r.ga
const sortRows = (rows: Row[]) => [...rows].sort((a, b) => pts(b) - pts(a) || gd(b) - gd(a) || b.gf - a.gf)

function apply(rows: Row[], f: Fixture): Row[] {
  return rows.map((r) => {
    if (r.team !== f.home && r.team !== f.away) return r
    const isHome = r.team === f.home
    const scored = isHome ? f.hg : f.ag
    const conceded = isHome ? f.ag : f.hg
    return {
      ...r,
      p: r.p + 1,
      w: r.w + (scored > conceded ? 1 : 0),
      d: r.d + (scored === conceded ? 1 : 0),
      l: r.l + (scored < conceded ? 1 : 0),
      gf: r.gf + scored,
      ga: r.ga + conceded,
    }
  })
}

export function Standings() {
  const [rows, setRows] = useState(() => sortRows(INITIAL))
  const [cursor, setCursor] = useState(0)
  const [touched, setTouched] = useState<string[]>([])

  const next = PENDING[cursor]
  const confirm = () => {
    if (!next) return
    setRows((r) => sortRows(apply(r, next)))
    setTouched([next.home, next.away])
    setCursor((c) => c + 1)
  }
  const reset = () => {
    setRows(sortRows(INITIAL))
    setCursor(0)
    setTouched([])
  }

  const bestAttack = [...rows].sort((a, b) => b.gf - a.gf)[0]
  const bestDefence = [...rows].sort((a, b) => a.ga - b.ga)[0]
  const mostWins = [...rows].sort((a, b) => b.w - a.w)[0]
  const stats = [
    { label: 'Most wins', team: mostWins.team, value: mostWins.w },
    { label: 'Best attack', team: bestAttack.team, value: `${bestAttack.gf} GF` },
    { label: 'Best defence', team: bestDefence.team, value: `${bestDefence.ga} GA` },
  ]

  return (
    <section id="table" className="border-t-2 border-foreground bg-background py-28">
      <div className="mx-auto flex max-w-[1600px] flex-col gap-14 px-4 md:px-8">
        <SectionHead
          tag="Standings + statistics"
          title="The Table"
          kicker="Confirm a result and the points table, ranking and stats recalculate on their own. No spreadsheet, no v7_FINAL(2)."
        />

        <div className="grid gap-6 lg:grid-cols-3">
          <div className="flex min-w-0 flex-col border-2 border-foreground lg:col-span-2">
            <div className="flex flex-wrap items-center justify-between gap-4 border-b-2 border-foreground bg-foreground px-4 py-3 text-background">
              <span className="font-mono text-xs uppercase tracking-widest">Campus Cup · League</span>
              <span className="font-mono text-xs uppercase tracking-widest opacity-70">
                Matchday {Math.min(cursor, PENDING.length)}/{PENDING.length} confirmed
              </span>
            </div>

            <div className="relative overflow-x-auto focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary" tabIndex={0} role="region" aria-label="League points table (scrolls sideways)">
              <table className="w-full min-w-[520px] font-mono text-sm">
                <caption className="sr-only">League points table</caption>
                <thead>
                  <tr className="border-b border-foreground/20 text-left text-xs uppercase tracking-widest opacity-60">
                    <th scope="col" className="w-12 px-4 py-3">#</th>
                    <th scope="col" className="px-4 py-3">Team</th>
                    {['P', 'W', 'D', 'L', 'GD'].map((h) => (
                      <th key={h} scope="col" className="px-2 py-3 text-right">{h}</th>
                    ))}
                    <th scope="col" className="px-4 py-3 text-right">Pts</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r, i) => {
                    const hot = touched.includes(r.team)
                    return (
                      <motion.tr
                        key={r.team}
                        layout
                        transition={{ type: 'spring', stiffness: 380, damping: 34 }}
                        className={cn(
                          'border-b border-foreground/10 transition-colors',
                          i === 0 && 'bg-primary text-primary-foreground',
                          hot && i !== 0 && 'bg-accent text-accent-foreground',
                        )}
                      >
                        <td className="px-4 py-3 font-bold">{String(i + 1).padStart(2, '0')}</td>
                        <td className="px-4 py-3 font-sans text-base font-bold uppercase">{r.team}</td>
                        <td className="px-2 py-3 text-right">{r.p}</td>
                        <td className="px-2 py-3 text-right">{r.w}</td>
                        <td className="px-2 py-3 text-right">{r.d}</td>
                        <td className="px-2 py-3 text-right">{r.l}</td>
                        <td className="px-2 py-3 text-right">{gd(r) > 0 ? `+${gd(r)}` : gd(r)}</td>
                        <td className="px-4 py-3 text-right text-lg font-bold">{pts(r)}</td>
                      </motion.tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </div>

          <div className="flex flex-col gap-6">
            <div className="flex flex-col gap-4 border-2 border-foreground bg-foreground p-6 text-background">
              <span className="font-mono text-xs uppercase tracking-widest opacity-70">Next result to confirm</span>
              <AnimatePresence mode="wait">
                {next ? (
                  <motion.div
                    key={cursor}
                    initial={{ opacity: 0, y: 12 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -12 }}
                    className="flex items-center justify-between gap-4"
                  >
                    <span className="text-lg font-bold uppercase">{next.home}</span>
                    <span className="display text-5xl text-primary-ink">
                      {next.hg}–{next.ag}
                    </span>
                    <span className="text-right text-lg font-bold uppercase">{next.away}</span>
                  </motion.div>
                ) : (
                  <motion.p key="done" initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="text-lg font-bold uppercase">
                    League complete. Summary ready.
                  </motion.p>
                )}
              </AnimatePresence>
              {next ? (
                <button
                  type="button"
                  onClick={confirm}
                  className="flex items-center justify-center gap-2 bg-primary px-4 py-3 font-mono text-xs font-bold uppercase tracking-widest text-primary-foreground transition-transform hover:-skew-x-6"
                >
                  <Check className="size-4" aria-hidden />
                  Confirm result
                </button>
              ) : (
                <button
                  type="button"
                  onClick={reset}
                  className="flex items-center justify-center gap-2 border-2 border-background px-4 py-3 font-mono text-xs font-bold uppercase tracking-widest transition-colors hover:bg-background hover:text-foreground"
                >
                  <RotateCcw className="size-4" aria-hidden />
                  Reset league
                </button>
              )}
            </div>

            <ul className="grid gap-px border-2 border-foreground bg-foreground" aria-label="Live statistics">
              {stats.map((s) => (
                <li key={s.label} className="flex items-center justify-between gap-4 bg-background px-5 py-4">
                  <div className="flex flex-col">
                    <span className="font-mono text-xs uppercase tracking-widest opacity-60">{s.label}</span>
                    <AnimatePresence mode="wait">
                      <motion.span
                        key={s.team}
                        initial={{ opacity: 0, x: -8 }}
                        animate={{ opacity: 1, x: 0 }}
                        exit={{ opacity: 0, x: 8 }}
                        className="text-xl font-bold uppercase"
                      >
                        {s.team}
                      </motion.span>
                    </AnimatePresence>
                  </div>
                  <span className="font-mono text-lg font-bold text-accent">{s.value}</span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </section>
  )
}
