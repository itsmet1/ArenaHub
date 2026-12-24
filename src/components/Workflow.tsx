import { useRef } from 'react'
import { motion, useScroll, useSpring } from 'motion/react'
import { SectionHead } from './SectionHead'
import { cn } from '@/lib/utils'

const steps = [
  { who: 'Organizer', what: 'Creates a tournament', detail: 'Sport, format, dates, team limits, rules.' },
  { who: 'Captains', what: 'Register their teams', detail: 'Squad list submitted in one form — no Google Forms.' },
  { who: 'Organizer', what: 'Approves teams', detail: 'Accept, reject, or request changes.' },
  { who: 'System', what: 'Generates fixtures', detail: 'Knockout brackets or league schedules, automatically.' },
  { who: 'Scorer', what: 'Updates live scores', detail: 'Assigned scorer pushes events from the touchline.' },
  { who: 'Viewers', what: 'Watch scores + stream', detail: 'Live video streamed by ArenaHub, score overlaid on top.' },
  { who: 'System', what: 'Updates results', detail: 'Bracket advances, standings recalc, history stored.' },
]

export function Workflow() {
  const ref = useRef<HTMLDivElement>(null)
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start 70%', 'end 60%'] })
  const draw = useSpring(scrollYProgress, { stiffness: 90, damping: 25 })

  return (
    <section id="flow" className="border-t-2 border-foreground bg-background py-28">
      <div className="mx-auto flex max-w-[1600px] flex-col gap-16 px-4 md:px-8">
        <SectionHead
          tag="Basic workflow"
          title="Start → Final"
          kicker="Seven steps take a tournament from an empty page to a stored result. The line draws as you scroll."
        />

        {/* clip: cards slide in from the side, which must not make the page scroll sideways */}
        <div ref={ref} className="relative overflow-x-clip">
          <svg
            className="absolute left-4 top-0 h-full w-6 md:left-1/2 md:-translate-x-1/2"
            viewBox="0 0 24 1000"
            preserveAspectRatio="none"
            aria-hidden
          >
            <path d="M12 0 L12 1000" stroke="currentColor" strokeOpacity="0.15" strokeWidth="2" fill="none" vectorEffect="non-scaling-stroke" />
            <motion.path
              d="M12 0 L12 1000"
              className="text-primary-ink"
              stroke="currentColor"
              strokeWidth="6"
              fill="none"
              vectorEffect="non-scaling-stroke"
              style={{ pathLength: draw }}
            />
          </svg>

          <ol className="relative flex flex-col gap-10 md:gap-4">
            {steps.map((s, i) => {
              const left = i % 2 === 0
              return (
                <li key={s.what} className={cn('flex pl-14 md:pl-0', left ? 'md:justify-start' : 'md:justify-end')}>
                  <motion.div
                    initial={{ opacity: 0, x: left ? -60 : 60, skewX: left ? 8 : -8 }}
                    whileInView={{ opacity: 1, x: 0, skewX: 0 }}
                    viewport={{ once: true, margin: '-15% 0px' }}
                    transition={{ duration: 0.7, ease: [0.16, 1, 0.3, 1] }}
                    className={cn(
                      'group relative flex w-full flex-col gap-2 border-2 border-foreground bg-background p-6 transition-colors hover:bg-foreground hover:text-background md:w-[calc(50%-3rem)]',
                    )}
                  >
                    <span
                      className={cn(
                        'absolute top-7 size-4 rotate-45 border-2 border-foreground bg-primary',
                        '-left-[2.6rem] md:left-auto',
                        left ? 'md:-right-[3.6rem]' : 'md:-left-[3.6rem]',
                      )}
                      aria-hidden
                    />
                    <span className="font-mono text-xs uppercase tracking-widest text-primary-ink">{s.who}</span>
                    <h3 className="display text-4xl md:text-5xl">{s.what}</h3>
                    <p className="leading-relaxed opacity-75">{s.detail}</p>
                  </motion.div>
                </li>
              )
            })}
          </ol>
        </div>
      </div>
    </section>
  )
}
