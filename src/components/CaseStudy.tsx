import { useRef } from 'react'
import { motion, useScroll, useTransform } from 'motion/react'

const STEPS = [
  { who: 'Sports club', text: 'A university sports club creates an ArenaHub organization.' },
  { who: 'Organizer', text: 'Creates the university football tournament and opens registration.' },
  { who: 'Team managers', text: 'Department teams register and add their player lists.' },
  { who: 'Organizer', text: 'Approves the teams and generates the fixtures.' },
  { who: 'Referee', text: 'On match day, records goals and the final score.' },
  { who: 'Students', text: 'The match page updates live so everyone can follow the score.' },
  { who: 'Organizer', text: 'Goes live from OBS on the touchline. Students watch on ArenaHub.' },
  { who: 'ArenaHub', text: 'After the whistle, standings and team statistics update.' },
]

export function CaseStudy() {
  const ref = useRef<HTMLElement>(null)
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start start', 'end end'] })
  const x = useTransform(scrollYProgress, [0, 1], ['0%', '-72%'])
  const bar = useTransform(scrollYProgress, [0, 1], [0, 1])

  return (
    <section ref={ref} aria-labelledby="case-title" className="relative h-[320vh] bg-primary text-primary-foreground">
      <div className="sticky top-12 flex h-[calc(100vh-3rem)] flex-col justify-center gap-10 overflow-hidden py-10">
        <div className="mx-auto flex w-full max-w-[1600px] flex-col gap-4 px-4 md:flex-row md:items-end md:justify-between md:px-8">
          <div className="flex flex-col gap-3">
            <span className="font-mono text-xs uppercase tracking-widest opacity-70">[ Example ]</span>
            <h2 id="case-title" className="display text-6xl md:text-8xl">
              Campus Cup
            </h2>
          </div>
          <p className="max-w-sm text-pretty leading-relaxed opacity-80">
            One real university football tournament, end to end. Keep scrolling.
          </p>
        </div>

        <motion.ol className="flex gap-4 pl-4 md:pl-8" style={{ x }}>
          <li className="relative flex h-72 w-80 shrink-0 overflow-hidden border-2 border-foreground md:h-96 md:w-[28rem]">
            <img src="/images/football.png" alt="Department teams playing in the university football tournament" className="size-full object-cover" />
          </li>
          {STEPS.map((s, i) => (
            <li
              key={i}
              className="flex h-72 w-72 shrink-0 flex-col justify-between border-2 border-foreground bg-background p-6 text-foreground md:h-96 md:w-80"
            >
              <div className="flex items-center justify-between">
                <span className="font-mono text-xs uppercase tracking-widest opacity-60">{s.who}</span>
                <span className="display text-5xl text-accent">{i + 1}</span>
              </div>
              <p className="text-pretty text-xl font-bold leading-snug md:text-2xl">{s.text}</p>
            </li>
          ))}
        </motion.ol>

        <div className="mx-auto w-full max-w-[1600px] px-4 md:px-8" aria-hidden>
          <div className="h-1 w-full bg-foreground/20">
            <motion.div className="h-full origin-left bg-foreground" style={{ scaleX: bar }} />
          </div>
        </div>
      </div>
    </section>
  )
}
