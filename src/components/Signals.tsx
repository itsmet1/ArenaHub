import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { Bell, Bot, CalendarClock, CheckCircle2, Lock, ShieldCheck, Trophy, ListChecks } from 'lucide-react'
import { SectionHead } from './SectionHead'
import { cn } from '@/lib/utils'

type Kind = 'approved' | 'fixture' | 'time' | 'result'
type Note = { id: number; kind: Kind; text: string }

const KINDS: Record<Kind, { label: string; icon: typeof Bell }> = {
  approved: { label: 'Team approved', icon: CheckCircle2 },
  fixture: { label: 'Fixture published', icon: ListChecks },
  time: { label: 'Time changed', icon: CalendarClock },
  result: { label: 'Result available', icon: Trophy },
}

const FEED: Omit<Note, 'id'>[] = [
  { kind: 'approved', text: 'Civil FC was approved for Campus Cup.' },
  { kind: 'fixture', text: 'Round 2 fixtures are live. CS Dept vs Law, Fri 16:00.' },
  { kind: 'time', text: 'Mech vs EEE moved from 14:00 to 15:30 (pitch B).' },
  { kind: 'result', text: 'Final: Business 2–2 EEE. Standings updated.' },
  { kind: 'approved', text: 'Nova Esports roster confirmed for Valorant Open.' },
  { kind: 'result', text: 'Rift won Map 2 on Ascent, 13–9.' },
]

const QA = [
  {
    q: 'What happens if a knockout match is a draw?',
    a: 'Per Campus Cup rules, section 4.2: 2 × 10 min extra time, then penalties (5 each, then sudden death).',
    guarded: false,
  },
  {
    q: 'Why does Mech have a schedule conflict?',
    a: 'Mech plays at 15:30 on pitch B, and 3 of its players are also on the Mech futsal roster at 16:00. Suggest moving futsal to 17:00.',
    guarded: false,
  },
  {
    q: 'Summarise yesterday’s matches.',
    a: 'CS Dept stayed top after a 2–0 at Civil. EEE beat Law 3–1 to climb to 4th. Business and EEE shared a 2–2 thriller.',
    guarded: false,
  },
  {
    q: 'Change the final score to 3–1.',
    a: 'I can’t change official scores. Only an authorized referee or organizer can do that. I’ve drafted a correction request for them to confirm.',
    guarded: true,
  },
]

function Typed({ text }: { text: string }) {
  const [n, setN] = useState(0)
  useEffect(() => {
    setN(0)
    const t = setInterval(() => setN((v) => (v >= text.length ? v : v + 2)), 16)
    return () => clearInterval(t)
  }, [text])
  return (
    <span>
      {text.slice(0, n)}
      {n < text.length ? <span className="animate-blink">▍</span> : null}
    </span>
  )
}

export function Signals() {
  const [enabled, setEnabled] = useState<Record<Kind, boolean>>({ approved: true, fixture: true, time: true, result: true })
  const [notes, setNotes] = useState<Note[]>([{ id: 0, ...FEED[0] }])
  const idx = useRef(1)
  const [active, setActive] = useState<number | null>(null)

  useEffect(() => {
    const t = setInterval(() => {
      const item = FEED[idx.current % FEED.length]
      idx.current += 1
      setNotes((n) => [{ id: idx.current, ...item }, ...n].slice(0, 8))
    }, 3200)
    return () => clearInterval(t)
  }, [])

  const visible = notes.filter((n) => enabled[n.kind]).slice(0, 4)
  const answer = active === null ? null : QA[active]

  return (
    <section id="signals" className="bg-foreground py-28 text-background">
      <div className="mx-auto flex max-w-[1600px] flex-col gap-14 px-4 md:px-8">
        <SectionHead
          tag="Notifications + AI helper"
          title="Signals"
          kicker="Official updates reach the right people. A future AI helper answers questions using ArenaHub data, and never changes a score on its own."
        />

        <div className="grid gap-6 lg:grid-cols-2">
          <div className="flex flex-col gap-6 border-2 border-background/30 p-6">
            <div className="flex items-center gap-3">
              <Bell className="size-5 text-primary-ink" aria-hidden />
              <span className="font-mono text-xs uppercase tracking-widest">Your notifications</span>
            </div>

            <div className="flex flex-wrap gap-2" role="group" aria-label="Notification types">
              {(Object.keys(KINDS) as Kind[]).map((k) => (
                <button
                  key={k}
                  type="button"
                  aria-pressed={enabled[k]}
                  onClick={() => setEnabled((e) => ({ ...e, [k]: !e[k] }))}
                  className={cn(
                    'border-2 px-3 py-1.5 font-mono text-xs uppercase tracking-widest transition-colors',
                    enabled[k] ? 'border-primary bg-primary text-primary-foreground' : 'border-background/30 opacity-60 hover:opacity-100',
                  )}
                >
                  {KINDS[k].label}
                </button>
              ))}
            </div>

            <ul className="flex min-h-80 flex-col gap-3" aria-live="polite">
              <AnimatePresence initial={false}>
                {visible.map((n) => {
                  const Icon = KINDS[n.kind].icon
                  return (
                    <motion.li
                      key={n.id}
                      layout
                      initial={{ opacity: 0, x: -40, skewX: -8 }}
                      animate={{ opacity: 1, x: 0, skewX: 0 }}
                      exit={{ opacity: 0, x: 40 }}
                      transition={{ duration: 0.45, ease: [0.16, 1, 0.3, 1] }}
                      className="flex items-start gap-4 bg-background p-4 text-foreground"
                    >
                      <Icon className="mt-0.5 size-5 shrink-0 text-accent" aria-hidden />
                      <div className="flex flex-col gap-1">
                        <span className="font-mono text-xs uppercase tracking-widest opacity-60">{KINDS[n.kind].label}</span>
                        <span className="leading-relaxed">{n.text}</span>
                      </div>
                    </motion.li>
                  )
                })}
              </AnimatePresence>
              {visible.length === 0 ? (
                <li className="font-mono text-xs uppercase tracking-widest opacity-60">All types muted.</li>
              ) : null}
            </ul>
          </div>

          <div className="flex flex-col gap-6 border-2 border-background/30 p-6">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <Bot className="size-5 text-primary-ink" aria-hidden />
                <span className="font-mono text-xs uppercase tracking-widest">Arena helper</span>
              </div>
              <span className="border border-background/30 px-2 py-1 font-mono text-[10px] uppercase tracking-widest opacity-70">
                Future feature
              </span>
            </div>

            <div className="flex flex-col gap-2">
              {QA.map((item, i) => (
                <button
                  key={item.q}
                  type="button"
                  onClick={() => setActive(i)}
                  aria-pressed={active === i}
                  className={cn(
                    'flex items-center justify-between gap-3 border-2 px-4 py-3 text-left transition-colors',
                    active === i ? 'border-background bg-background text-foreground' : 'border-background/30 hover:border-background',
                  )}
                >
                  <span className="leading-snug">{item.q}</span>
                  {item.guarded ? <Lock className="size-4 shrink-0 text-primary-ink" aria-label="Protected action" /> : null}
                </button>
              ))}
            </div>

            <div className="flex min-h-36 flex-col gap-3 bg-accent p-5 text-accent-foreground" aria-live="polite">
              {answer ? (
                <>
                  <p className="leading-relaxed">
                    <Typed text={answer.a} />
                  </p>
                  {answer.guarded ? (
                    <span className="flex items-center gap-2 self-start bg-primary px-3 py-1.5 font-mono text-xs font-bold uppercase tracking-widest text-primary-foreground">
                      <ShieldCheck className="size-4" aria-hidden />
                      Needs organizer confirmation
                    </span>
                  ) : null}
                </>
              ) : (
                <p className="font-mono text-xs uppercase tracking-widest">Pick a question to ask the helper.</p>
              )}
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
