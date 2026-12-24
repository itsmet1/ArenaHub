import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { Radio, Users, Goal, Square, Flag } from 'lucide-react'
import { SectionHead } from './SectionHead'
import { cn } from '@/lib/utils'

type Side = 'home' | 'away'
type EventKind = 'goal' | 'yellow' | 'red'
type MatchEvent = { id: number; minute: number; side: Side; kind: EventKind }

const TEAM = { home: 'CS Dept', away: 'Mech' }
const KIND_LABEL: Record<EventKind, string> = { goal: 'Goal', yellow: 'Yellow card', red: 'Red card' }

function ScoreDigit({ value }: { value: number }) {
  return (
    <span className="relative inline-flex h-[1em] w-[0.7em] justify-center overflow-hidden">
      <AnimatePresence initial={false}>
        <motion.span
          key={value}
          className="absolute"
          initial={{ y: '100%' }}
          animate={{ y: 0 }}
          exit={{ y: '-100%' }}
          transition={{ duration: 0.4, ease: [0.16, 1, 0.3, 1] }}
        >
          {value}
        </motion.span>
      </AnimatePresence>
    </span>
  )
}

export function LiveMatch() {
  const [minute, setMinute] = useState(63)
  const [score, setScore] = useState({ home: 2, away: 1 })
  const [events, setEvents] = useState<MatchEvent[]>([
    { id: 3, minute: 58, side: 'away', kind: 'yellow' },
    { id: 2, minute: 41, side: 'away', kind: 'goal' },
    { id: 1, minute: 22, side: 'home', kind: 'goal' },
  ])
  const [viewers, setViewers] = useState(2481)
  const [pulse, setPulse] = useState(0)
  const nextId = useRef(10)

  useEffect(() => {
    const t = setInterval(() => {
      setMinute((m) => (m >= 90 ? 90 : m + 1))
      setViewers((v) => v + Math.floor(Math.random() * 9) - 3)
    }, 2500)
    return () => clearInterval(t)
  }, [])

  const push = (side: Side, kind: EventKind) => {
    if (kind === 'goal') setScore((s) => ({ ...s, [side]: s[side] + 1 }))
    setEvents((e) => [{ id: nextId.current++, minute, side, kind }, ...e].slice(0, 6))
    setPulse((p) => p + 1)
  }

  return (
    <section id="live" className="mx-auto flex max-w-[1600px] flex-col gap-12 px-4 py-28 md:px-8">
      <SectionHead
        tag="Live scores + streaming"
        title="Matchday"
        kicker="Scorers push events from the console. Every viewer's scoreboard updates instantly over WebSockets, on top of the live stream. Try it."
      />

      <div className="grid gap-4 lg:grid-cols-12">
        <div className="relative overflow-hidden bg-foreground lg:col-span-8">
          <img
            src="/images/broadcast.png"
            alt="Broadcast camera view of a live university football match"
            className="aspect-video h-full w-full object-cover"
          />
          <div className="absolute inset-0 bg-foreground/20" aria-hidden />

          <div className="absolute left-4 top-4 flex items-stretch font-mono text-sm font-bold md:left-6 md:top-6 md:text-base">
            <span className="flex items-center bg-primary px-3 text-primary-foreground">{minute}&prime;</span>
            <span className="flex items-center gap-3 bg-foreground px-4 py-2 uppercase text-background">
              {TEAM.home}
              <span className="flex text-xl text-primary-ink md:text-2xl" aria-live="polite" aria-label={`Score ${score.home} to ${score.away}`}>
                <ScoreDigit value={score.home} />
                <span className="px-1">-</span>
                <ScoreDigit value={score.away} />
              </span>
              {TEAM.away}
            </span>
          </div>

          <div className="absolute right-4 top-4 flex items-center gap-2 md:right-6 md:top-6">
            <span className="flex items-center gap-2 bg-primary px-3 py-1.5 font-mono text-xs font-bold uppercase text-primary-foreground">
              <span className="size-2 animate-blink rounded-full bg-foreground" aria-hidden /> Live
            </span>
            <span className="flex items-center gap-2 bg-foreground px-3 py-1.5 font-mono text-xs text-background">
              <Users className="size-3.5" aria-hidden /> {viewers.toLocaleString()}
            </span>
          </div>

          <AnimatePresence>
            {pulse > 0 ? (
              <motion.div
                key={pulse}
                className="absolute inset-x-0 bottom-0 flex items-center gap-3 bg-accent px-6 py-3 font-mono text-xs uppercase tracking-widest text-accent-foreground"
                initial={{ y: '100%' }}
                animate={{ y: 0 }}
                exit={{ y: '100%' }}
                transition={{ duration: 0.35 }}
              >
                <Radio className="size-4" aria-hidden />
                Broadcast via WebSocket → {viewers.toLocaleString()} viewers in under 100ms
              </motion.div>
            ) : null}
          </AnimatePresence>

          <span className="absolute bottom-4 right-6 hidden font-mono text-[10px] uppercase tracking-widest text-background/70 md:block">
            OBS → ArenaHub Media · WebRTC
          </span>
        </div>

        <div className="flex flex-col gap-4 lg:col-span-4">
          <div className="flex flex-col gap-4 border-2 border-foreground p-5">
            <div className="flex items-center justify-between font-mono text-xs uppercase tracking-widest">
              <span>Scorer console</span>
              <span className="text-primary-ink">Assigned · QF 2</span>
            </div>
            {(['home', 'away'] as Side[]).map((side) => (
              <div key={side} className="flex flex-col gap-2">
                <span className="display text-3xl">{TEAM[side]}</span>
                <div className="grid grid-cols-3 gap-2">
                  <button
                    onClick={() => push(side, 'goal')}
                    aria-label={`Goal ${TEAM[side]}`}
                    className="flex items-center justify-center gap-2 bg-foreground py-3 font-mono text-xs font-bold uppercase text-background transition-colors hover:bg-primary hover:text-primary-foreground"
                  >
                    <Goal className="size-4" aria-hidden /> Goal
                  </button>
                  <button
                    onClick={() => push(side, 'yellow')}
                    aria-label={`Yellow card ${TEAM[side]}`}
                    className="flex items-center justify-center gap-2 border-2 border-foreground py-3 font-mono text-xs font-bold uppercase transition-colors hover:bg-foreground hover:text-background"
                  >
                    <Square className="size-4 fill-current text-primary-ink" aria-hidden /> Yellow
                  </button>
                  <button
                    onClick={() => push(side, 'red')}
                    aria-label={`Red card ${TEAM[side]}`}
                    className="flex items-center justify-center gap-2 border-2 border-foreground py-3 font-mono text-xs font-bold uppercase transition-colors hover:bg-foreground hover:text-background"
                  >
                    <Flag className="size-4" aria-hidden /> Red
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div className="flex flex-1 flex-col gap-3 bg-foreground p-5 text-background">
            <span className="font-mono text-xs uppercase tracking-widest opacity-60">Event feed</span>
            <ul className="flex flex-col" aria-live="polite">
              <AnimatePresence initial={false}>
                {events.map((e) => (
                  <motion.li
                    key={e.id}
                    layout
                    initial={{ opacity: 0, x: 30, backgroundColor: 'var(--color-primary)' }}
                    animate={{ opacity: 1, x: 0, backgroundColor: 'var(--color-foreground)' }}
                    exit={{ opacity: 0 }}
                    transition={{ duration: 0.5 }}
                    className="flex items-center justify-between border-b border-background/15 px-2 py-2.5 font-mono text-sm"
                  >
                    <span className="flex items-center gap-3">
                      <span className="w-8 text-primary-ink">{e.minute}&prime;</span>
                      <span className={cn(e.kind === 'goal' && 'font-bold')}>{KIND_LABEL[e.kind]}</span>
                    </span>
                    <span className="uppercase opacity-70">{TEAM[e.side]}</span>
                  </motion.li>
                ))}
              </AnimatePresence>
            </ul>
          </div>
        </div>
      </div>
    </section>
  )
}
