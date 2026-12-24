import { motion } from 'motion/react'
import { Sparkles } from 'lucide-react'
import { SectionHead } from './SectionHead'

const v1 = [
  'User accounts & roles',
  'Tournament creation',
  'Team registration',
  'Team approval',
  'Fixture generation',
  'Live score updates',
  'Live stream link / embed',
  'Results & standings',
]

const later = ['Player tracking', 'Ball tracking', 'Automatic highlights', 'Advanced video analytics']

const ai = ['Tournament summaries', 'Match recaps', 'Social media captions', 'Announcement drafts']

export function Roadmap() {
  return (
    <section className="bg-accent py-28 text-accent-foreground">
      <div className="mx-auto flex max-w-[1600px] flex-col gap-14 px-4 md:px-8">
        <SectionHead
          tag="Scope"
          title="Ship v1"
          kicker="Start simple and useful. The heavy, expensive features stay out until the core platform is proven."
        />

        <div className="grid gap-4 lg:grid-cols-3">
          <div className="flex flex-col gap-4 bg-background p-6 text-foreground lg:col-span-2 md:p-10">
            <span className="font-mono text-xs uppercase tracking-widest">Version 1 · in scope</span>
            <ul className="grid gap-x-8 sm:grid-cols-2">
              {v1.map((item, i) => (
                <motion.li
                  key={item}
                  initial={{ opacity: 0, x: -20 }}
                  whileInView={{ opacity: 1, x: 0 }}
                  viewport={{ once: true }}
                  transition={{ delay: i * 0.06 }}
                  className="flex items-center gap-4 border-b-2 border-foreground py-4"
                >
                  <span className="size-3 rotate-45 bg-primary" aria-hidden />
                  <span className="text-xl font-bold uppercase" style={{ fontVariationSettings: "'wdth' 75" }}>
                    {item}
                  </span>
                </motion.li>
              ))}
            </ul>
          </div>

          <div className="flex flex-col gap-4">
            <div className="flex flex-col gap-4 border-2 border-accent-foreground p-6">
              <span className="font-mono text-xs uppercase tracking-widest">Not in v1</span>
              <ul className="flex flex-col gap-2">
                {later.map((item) => (
                  <li key={item} className="display relative w-fit text-3xl opacity-80">
                    {item}
                    <motion.span
                      className="absolute left-0 top-1/2 h-1 w-full origin-left bg-primary"
                      initial={{ scaleX: 0 }}
                      whileInView={{ scaleX: 1 }}
                      viewport={{ once: true }}
                      transition={{ duration: 0.5, delay: 0.3 }}
                      aria-hidden
                    />
                  </li>
                ))}
              </ul>
            </div>

            <div className="flex flex-1 flex-col gap-4 bg-foreground p-6 text-background">
              <span className="flex items-center gap-2 font-mono text-xs uppercase tracking-widest text-primary-ink">
                <Sparkles className="size-4" aria-hidden /> Small AI helper
              </span>
              <div className="flex flex-wrap gap-2">
                {ai.map((a) => (
                  <span key={a} className="border border-background/30 px-3 py-1.5 font-mono text-xs">
                    {a}
                  </span>
                ))}
              </div>
              <p className="text-sm leading-relaxed opacity-75">
                Writing only. AI never controls official scores or tournament results.
              </p>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
