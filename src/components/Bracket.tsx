import { useMemo, useState } from 'react'
import { motion } from 'motion/react'
import { RotateCcw, Play } from 'lucide-react'
import { SectionHead } from './SectionHead'
import { cn } from '@/lib/utils'

type Mode = 'football' | 'valorant'
type Score = [number, number]

const TEAMS: Record<Mode, string[]> = {
  football: ['CS Dept', 'Mech', 'EEE', 'Civil', 'Arts', 'Business', 'Law', 'Medicine'],
  valorant: ['Nova', 'Hexa', 'Rift', 'Vanta', 'Kairo', 'Ember', 'Static', 'Lumen'],
}

const BOX_W = 200
const ROW_H = 32
const COL_X = [0, 260, 520, 780]
const QF_Y = [20, 155, 290, 425]
const SF_Y = [(QF_Y[0] + QF_Y[1]) / 2, (QF_Y[2] + QF_Y[3]) / 2]
const F_Y = [(SF_Y[0] + SF_Y[1]) / 2]
const ROUND_Y = [QF_Y, SF_Y, F_Y]
const ROUND_NAMES = ['Quarter-finals', 'Semi-finals', 'Final']

function randomScore(mode: Mode): Score {
  if (mode === 'valorant') {
    const loser = Math.random() < 0.5 ? 0 : 1
    return Math.random() < 0.5 ? [2, loser] : [loser, 2]
  }
  let a = Math.floor(Math.random() * 5)
  let b = Math.floor(Math.random() * 5)
  while (a === b) b = Math.floor(Math.random() * 5)
  return [a, b]
}

function connector(round: number, match: number) {
  const x1 = COL_X[round] + BOX_W
  const y1 = ROUND_Y[round][match] + ROW_H
  const x2 = COL_X[round + 1]
  const nextY = round < 2 ? ROUND_Y[round + 1][Math.floor(match / 2)] : F_Y[0]
  const y2 = round < 2 ? nextY + (match % 2 === 0 ? ROW_H / 2 : ROW_H * 1.5) : nextY + ROW_H
  const mid = x1 + (x2 - x1) / 2
  return `M${x1} ${y1} H${mid} V${y2} H${x2}`
}

export function Bracket() {
  const [mode, setMode] = useState<Mode>('football')
  const [scores, setScores] = useState<(Score | null)[][]>([[null, null, null, null], [null, null], [null]])

  const teams = TEAMS[mode]

  const participants = useMemo(() => {
    const rounds: string[][][] = [[0, 1, 2, 3].map((m) => [teams[m * 2], teams[m * 2 + 1]])]
    for (let r = 1; r < 3; r++) {
      const prev = rounds[r - 1]
      const winners = prev.map((pair, m) => {
        const s = scores[r - 1][m]
        return s ? pair[s[0] > s[1] ? 0 : 1] : 'TBD'
      })
      const next: string[][] = []
      for (let i = 0; i < winners.length; i += 2) next.push([winners[i], winners[i + 1]])
      rounds.push(next)
    }
    return rounds
  }, [scores, teams])

  const currentRound = scores.findIndex((r) => r.some((s) => s === null))
  const champion = scores[2][0] ? participants[2][0][scores[2][0][0] > scores[2][0][1] ? 0 : 1] : null

  const playRound = () => {
    if (currentRound === -1) return
    setScores((prev) => prev.map((r, i) => (i === currentRound ? r.map(() => randomScore(mode)) : r)))
  }

  const reset = (m: Mode = mode) => {
    setMode(m)
    setScores([[null, null, null, null], [null, null], [null]])
  }

  return (
    <section id="bracket" className="bg-foreground py-28 text-background">
      <div className="mx-auto flex max-w-[1600px] flex-col gap-12 px-4 md:px-8">
        <SectionHead
          tag="Fixture generation"
          title="Bracket"
          kicker="Fixtures are generated from approved teams. Results advance winners automatically — run it yourself."
        />

        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex border-2 border-background" role="group" aria-label="Sport">
            {(['football', 'valorant'] as Mode[]).map((m) => (
              <button
                key={m}
                onClick={() => reset(m)}
                aria-pressed={mode === m}
                className={cn(
                  'px-5 py-3 font-mono text-xs font-bold uppercase tracking-widest transition-colors',
                  mode === m ? 'bg-background text-foreground' : 'hover:text-primary-ink',
                )}
              >
                {m === 'football' ? 'Football · Inter-dept cup' : 'Valorant · Campus open'}
              </button>
            ))}
          </div>
          <div className="flex gap-2">
            <button
              onClick={() => reset()}
              className="flex items-center gap-2 border-2 border-background px-5 py-3 font-mono text-xs font-bold uppercase tracking-widest transition-colors hover:bg-background hover:text-foreground"
            >
              <RotateCcw className="size-4" aria-hidden /> Reset
            </button>
            <button
              onClick={playRound}
              disabled={currentRound === -1}
              className="clip-slash flex items-center gap-2 bg-primary px-6 py-3 pr-8 font-mono text-xs font-bold uppercase tracking-widest text-primary-foreground transition-opacity disabled:opacity-40"
            >
              <Play className="size-4" aria-hidden />
              {currentRound === -1 ? 'Tournament complete' : `Play ${ROUND_NAMES[currentRound]}`}
            </button>
          </div>
        </div>

        {/* Focusable so keyboard users can scroll it sideways on small screens. */}
        <div className="relative overflow-x-auto focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-primary" tabIndex={0} role="region" aria-label="Bracket (scrolls sideways)">
          <svg viewBox="0 0 980 510" className="min-w-[760px]" role="img" aria-label="Tournament bracket">
            {[0, 1, 2].map((r) => (
              <text key={r} x={COL_X[r]} y={10} className="fill-background font-mono text-[10px] uppercase tracking-widest" opacity={0.5}>
                {ROUND_NAMES[r]}
              </text>
            ))}
            <text x={COL_X[3]} y={10} className="fill-primary font-mono text-[10px] uppercase tracking-widest">
              Champion
            </text>

            {participants.map((round, r) =>
              round.map((_, m) =>
                scores[r][m] ? (
                  <motion.path
                    key={`c-${mode}-${r}-${m}`}
                    d={connector(r, m)}
                    fill="none"
                    stroke="var(--color-primary)"
                    strokeWidth={3}
                    initial={{ pathLength: 0 }}
                    animate={{ pathLength: 1 }}
                    transition={{ duration: 0.6, delay: 0.1 * m + 0.3 }}
                  />
                ) : (
                  <path key={`c-${r}-${m}`} d={connector(r, m)} fill="none" stroke="var(--color-background)" strokeOpacity={0.15} strokeWidth={2} />
                ),
              ),
            )}

            {participants.map((round, r) =>
              round.map((pair, m) => {
                const s = scores[r][m]
                const y = ROUND_Y[r][m]
                return (
                  <g key={`${r}-${m}`} transform={`translate(${COL_X[r]} ${y})`}>
                    {pair.map((team, slot) => {
                      const won = s ? (slot === 0 ? s[0] > s[1] : s[1] > s[0]) : false
                      const tbd = team === 'TBD'
                      return (
                        <g key={slot} transform={`translate(0 ${slot * ROW_H})`}>
                          <motion.rect
                            width={BOX_W}
                            height={ROW_H - 2}
                            animate={{ fill: won ? 'var(--color-primary)' : 'var(--color-foreground)' }}
                            stroke="var(--color-background)"
                            strokeOpacity={tbd ? 0.2 : 0.6}
                            strokeDasharray={tbd ? '4 4' : undefined}
                          />
                          <text
                            x={12}
                            y={20}
                            className={cn('text-[13px] font-bold uppercase', won ? 'fill-foreground' : 'fill-background')}
                            opacity={tbd ? 0.35 : s && !won ? 0.5 : 1}
                          >
                            {team}
                          </text>
                          {s ? (
                            <motion.text
                              x={BOX_W - 14}
                              y={20}
                              textAnchor="end"
                              className={cn('font-mono text-[13px] font-bold', won ? 'fill-foreground' : 'fill-background')}
                              initial={{ opacity: 0 }}
                              animate={{ opacity: 1 }}
                            >
                              {s[slot]}
                            </motion.text>
                          ) : null}
                        </g>
                      )
                    })}
                  </g>
                )
              }),
            )}

            <g transform={`translate(${COL_X[3]} ${F_Y[0] - 10})`}>
              <motion.polygon
                points={`0,0 ${BOX_W},0 ${BOX_W},${84 - 18} ${BOX_W - 18},84 0,84`}
                animate={{ fill: champion ? 'var(--color-primary)' : 'var(--color-foreground)' }}
                stroke="var(--color-primary)"
                strokeWidth={2}
              />
              <motion.text
                key={champion ?? 'none'}
                x={14}
                y={54}
                className={cn('text-[26px] font-black uppercase', champion ? 'fill-foreground' : 'fill-background')}
                style={{ fontVariationSettings: "'wdth' 62" }}
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: champion ? 1 : 0.3, y: 0 }}
              >
                {champion ?? '???'}
              </motion.text>
            </g>
          </svg>
        </div>
      </div>
    </section>
  )
}
