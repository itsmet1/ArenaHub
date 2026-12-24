import { motion } from 'motion/react'

export function Footer() {
  return (
    <footer className="overflow-hidden bg-foreground text-background">
      <div className="mx-auto flex max-w-[1600px] flex-col gap-10 px-4 pb-8 pt-24 md:px-8">
        <p className="max-w-3xl text-balance text-3xl font-semibold leading-tight md:text-5xl" style={{ fontVariationSettings: "'wdth' 75" }}>
          Organizers run it. Captains register. Scorers update. Viewers watch.{' '}
          <span className="text-primary-ink">One place.</span>
        </p>
        <motion.div
          className="display whitespace-nowrap text-[22vw] leading-[0.78] text-primary-ink"
          initial={{ x: '-8%' }}
          whileInView={{ x: '0%' }}
          viewport={{ once: true }}
          transition={{ duration: 1.2, ease: [0.16, 1, 0.3, 1] }}
          aria-hidden
        >
          ArenaHub
        </motion.div>
        <div className="flex flex-wrap justify-between gap-4 border-t border-background/20 pt-6 font-mono text-xs uppercase tracking-widest opacity-70">
        </div>
      </div>
    </footer>
  )
}
