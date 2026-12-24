import { Link } from 'react-router-dom'
import { motion, useScroll, useSpring } from 'motion/react'

const links = [
  { href: '#roles', label: 'Roles' },
  { href: '#flow', label: 'Flow' },
  { href: '#bracket', label: 'Bracket' },
  { href: '#table', label: 'Table' },
  { href: '#live', label: 'Live' },
  { href: '#stream', label: 'Stream' },
  { href: '#signals', label: 'Signals' },
]

export function Nav() {
  const { scrollYProgress } = useScroll()
  const progress = useSpring(scrollYProgress, { stiffness: 120, damping: 30 })

  return (
    <header className="fixed inset-x-0 top-0 z-50 bg-foreground text-background">
      <nav className="mx-auto flex h-12 max-w-[1600px] items-center justify-between px-4 md:px-8" aria-label="Main">
        <a href="#top" className="flex items-center gap-2 font-mono text-sm font-bold tracking-widest">
          <span className="inline-block size-3 rotate-45 bg-primary" aria-hidden />
          ARENAHUB
        </a>
        <ul className="hidden items-center gap-6 font-mono text-xs uppercase tracking-widest md:flex">
          {links.map((l) => (
            <li key={l.href}>
              <a href={l.href} className="transition-colors hover:text-primary-ink">
                {l.label}
              </a>
            </li>
          ))}
        </ul>
        <div className="flex items-center gap-4">
          <Link
            to="/tournaments"
            className="font-mono text-xs font-bold uppercase tracking-widest transition-colors hover:text-primary-ink"
          >
            Tournaments
          </Link>
          <Link
            to="/live"
            className="flex items-center gap-2 bg-primary px-3 py-1.5 font-mono text-xs font-bold uppercase tracking-widest text-primary-foreground transition-transform hover:-skew-x-12"
          >
            <span className="size-2 animate-blink rounded-full bg-foreground" aria-hidden />
            Watch live
          </Link>
        </div>
      </nav>
      <motion.div className="h-0.5 origin-left bg-primary" style={{ scaleX: progress }} aria-hidden />
    </header>
  )
}
