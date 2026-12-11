import { motion } from 'motion/react'
import { cn } from '@/lib/utils'

type Props = {
  tag: string
  title: string
  kicker?: string
  className?: string
}

export function SectionHead({ tag, title, kicker, className }: Props) {
  return (
    <div className={cn('flex flex-col gap-6 md:flex-row md:items-end md:justify-between', className)}>
      <div className="flex flex-col gap-4">
        <span className="font-mono text-xs uppercase tracking-widest opacity-70">[ {tag} ]</span>
        <h2 className="display overflow-hidden text-6xl md:text-8xl lg:text-9xl">
          <motion.span
            className="block"
            initial={{ y: '100%' }}
            whileInView={{ y: 0 }}
            viewport={{ once: true, margin: '-80px' }}
            transition={{ duration: 0.8, ease: [0.16, 1, 0.3, 1] }}
          >
            {title}
          </motion.span>
        </h2>
      </div>
      {kicker ? <p className="max-w-sm text-pretty text-base leading-relaxed opacity-80">{kicker}</p> : null}
    </div>
  )
}
