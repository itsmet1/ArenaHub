import { useRef } from 'react'
import { motion, useScroll, useTransform, type MotionValue } from 'motion/react'
import { ClipboardList, FileSpreadsheet, MessageCircle, Tv, Trophy } from 'lucide-react'

const tools = [
  { icon: ClipboardList, label: 'Google Form', note: 'registrations', x: -38, y: -30, r: -14 },
  { icon: FileSpreadsheet, label: 'Spreadsheet', note: 'fixtures v7_FINAL(2)', x: 34, y: -34, r: 11 },
  { icon: MessageCircle, label: 'WhatsApp', note: '412 unread', x: -42, y: 26, r: 8 },
  { icon: Tv, label: 'Stream link', note: 'posted somewhere', x: 38, y: 28, r: -9 },
  { icon: Trophy, label: 'Results', note: 'scattered', x: 0, y: 40, r: 4 },
]

function Chip({ tool, progress }: { tool: (typeof tools)[number]; progress: MotionValue<number> }) {
  const x = useTransform(progress, [0, 0.55], [`${tool.x}vw`, '0vw'])
  const y = useTransform(progress, [0, 0.55], [`${tool.y}vh`, '0vh'])
  const rotate = useTransform(progress, [0, 0.55], [tool.r, 0])
  const opacity = useTransform(progress, [0.45, 0.6], [1, 0])
  const scale = useTransform(progress, [0.4, 0.6], [1, 0.4])
  const Icon = tool.icon
  return (
    <motion.div
      className="absolute flex items-center gap-3 border-2 border-background bg-foreground px-4 py-3 text-background"
      style={{ x, y, rotate, opacity, scale }}
    >
      <Icon className="size-5 text-primary" aria-hidden />
      <div className="flex flex-col">
        <span className="font-bold uppercase">{tool.label}</span>
        <span className="font-mono text-xs opacity-60">{tool.note}</span>
      </div>
    </motion.div>
  )
}

export function Problem() {
  const ref = useRef<HTMLDivElement>(null)
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start start', 'end end'] })
  const hubScale = useTransform(scrollYProgress, [0.5, 0.75], [0.3, 1])
  const hubOpacity = useTransform(scrollYProgress, [0.5, 0.62], [0, 1])
  const headOpacity = useTransform(scrollYProgress, [0, 0.35], [1, 0])
  const rotate = useTransform(scrollYProgress, [0.5, 0.75], [-45, 0])

  return (
    <section ref={ref} className="relative h-[260vh] bg-foreground text-background" aria-labelledby="problem-title">
      <div className="sticky top-0 flex h-screen items-center justify-center overflow-hidden">
        <div className="grid-lines pointer-events-none absolute inset-0 text-background" aria-hidden />

        <motion.div style={{ opacity: headOpacity }} className="absolute left-4 top-20 flex max-w-md flex-col gap-3 md:left-8">
          <span className="font-mono text-xs uppercase tracking-widest text-primary">[ The problem ]</span>
          <h2 id="problem-title" className="display text-5xl md:text-7xl">
            Five tools.
            <br />
            Zero sync.
          </h2>
          <p className="leading-relaxed opacity-70">
            Tournaments today are run across disconnected apps. Updates get lost, results scatter, nobody trusts the
            score. Keep scrolling.
          </p>
        </motion.div>

        {tools.map((t) => (
          <Chip key={t.label} tool={t} progress={scrollYProgress} />
        ))}

        <motion.div
          style={{ scale: hubScale, opacity: hubOpacity, rotate }}
          className="clip-slash flex flex-col items-center gap-4 bg-primary px-10 py-12 text-center text-primary-foreground md:px-20"
        >
          <span className="font-mono text-xs uppercase tracking-widest">Collapsed into</span>
          <span className="display text-7xl md:text-9xl">ArenaHub</span>
          <span className="max-w-sm text-pretty font-medium leading-relaxed">
            One source of truth for every team, match, score and stream.
          </span>
        </motion.div>
      </div>
    </section>
  )
}
