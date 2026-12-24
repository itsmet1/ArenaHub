import { useEffect, useRef } from 'react'
import { animate, motion, useMotionValue, useSpring, useTransform, type MotionValue } from 'motion/react'
import { ArrowDownRight } from 'lucide-react'

const word = ['A', 'R', 'E', 'N', 'A', 'H', 'U', 'B']

function Letter({ char, pointerX, accent }: { char: string; pointerX: MotionValue<number>; accent: boolean }) {
  const ref = useRef<HTMLSpanElement>(null)
  const distance = useTransform(pointerX, (px) => {
    const r = ref.current?.getBoundingClientRect()
    if (!r) return 1
    return Math.min(Math.abs(px - (r.left + r.width / 2)) / 380, 1)
  })
  const width = useSpring(useTransform(distance, [0, 1], [125, 62]), { stiffness: 200, damping: 28 })
  const weight = useSpring(useTransform(distance, [0, 1], [900, 500]), { stiffness: 200, damping: 28 })
  const settings = useTransform([width, weight], ([w, g]) => `'wdth' ${w}, 'wght' ${g}`)
  const lift = useTransform(distance, [0, 1], [-12, 0])

  return (
    <motion.span
      ref={ref}
      aria-hidden
      className={accent ? 'inline-block text-primary-ink' : 'inline-block'}
      style={{ fontVariationSettings: settings, y: lift }}
    >
      {char}
    </motion.span>
  )
}

const slabs = [
  { src: '/images/football.png', alt: 'Floodlit football match at night', label: 'FOOTBALL', meta: 'FIXTURE 14 · QF' },
  { src: '/images/esports.png', alt: 'Esports players competing on a lit stage', label: 'ESPORTS', meta: 'BO3 · GRAND FINAL' },
  { src: '/images/cricket.png', alt: 'Cricket batter mid-shot under lights', label: 'CRICKET', meta: 'T20 · GROUP B' },
]

const restClip = 'polygon(12% 0%, 100% 0%, 88% 100%, 0% 100%)'
const hoverClip = 'polygon(0% 0%, 100% 0%, 100% 100%, 0% 100%)'

export function Hero() {
  const pointerX = useMotionValue(0)
  const sweep = useRef<ReturnType<typeof animate> | null>(null)

  useEffect(() => {
    sweep.current = animate(pointerX, [0, window.innerWidth], {
      duration: 3.6,
      repeat: Infinity,
      repeatType: 'mirror',
      ease: 'easeInOut',
    })
    return () => sweep.current?.stop()
  }, [pointerX])

  const onMove = (e: React.PointerEvent) => {
    if (e.pointerType !== 'mouse') return
    sweep.current?.stop()
    pointerX.set(e.clientX)
  }

  const onLeave = () => {
    sweep.current?.stop()
    animate(pointerX, window.innerWidth + 380, {
      duration: 0.35,
      ease: [0.16, 1, 0.3, 1],
    })
  }

  return (
    <section id="top" className="relative overflow-hidden pt-12">
      <div className="grid-lines pointer-events-none absolute inset-0 text-foreground" aria-hidden />

      <div className="relative mx-auto flex max-w-[1600px] flex-col gap-8 px-4 pb-16 pt-10 md:px-8">
        <div className="flex flex-wrap items-center justify-between gap-4 font-mono text-xs uppercase tracking-widest">
          <span>Sports + Esports Tournament OS</span>
          <span className="flex items-center gap-2">
            <span className="size-2 animate-blink rounded-full bg-primary" aria-hidden />
            Registration → Final result
          </span>
        </div>

        <h1 className="relative">
          <span className="sr-only">ArenaHub</span>
          <span
            onPointerMove={onMove}
            onPointerLeave={onLeave}
            className="display inline-block max-w-full whitespace-nowrap text-[13vw] leading-[0.8] sm:text-[14vw] md:text-[15.5vw]"
          >
            {word.map((c, i) => (
              <Letter key={i} char={c} pointerX={pointerX} accent={i >= 5} />
            ))}
          </span>
          <svg
            className="pointer-events-none absolute -bottom-4 left-0 h-10 w-full text-primary-ink md:h-16"
            viewBox="0 0 1000 60"
            preserveAspectRatio="none"
            aria-hidden
          >
            <motion.path
              d="M0 50 L280 50 L320 10 L1000 10"
              fill="none"
              stroke="currentColor"
              strokeWidth="6"
              initial={{ pathLength: 0 }}
              animate={{ pathLength: 1 }}
              transition={{ duration: 1.4, delay: 0.3, ease: [0.65, 0, 0.35, 1] }}
            />
          </svg>
        </h1>

        <div className="mt-6 grid gap-10 lg:grid-cols-12">
          <div className="flex flex-col gap-6 lg:col-span-4">
            <p className="text-balance text-2xl font-semibold leading-tight md:text-3xl" style={{ fontVariationSettings: "'wdth' 80" }}>
              One platform to run the whole tournament. Teams, fixtures, brackets, live scores and the stream — together.
            </p>
            <p className="max-w-md text-pretty leading-relaxed opacity-80">
              No more Google Forms, WhatsApp groups and spreadsheets stitched together. Organizers run it, captains
              register, scorers update, everyone watches.
            </p>
            <div className="flex flex-wrap gap-3">
              <a
                href="#bracket"
                className="clip-slash flex items-center gap-2 bg-foreground px-6 py-4 font-mono text-sm font-bold uppercase tracking-widest text-background transition-colors hover:bg-primary hover:text-primary-foreground"
              >
                Play the bracket <ArrowDownRight className="size-4" aria-hidden />
              </a>
              <a
                href="#flow"
                className="border-2 border-foreground px-6 py-4 font-mono text-sm font-bold uppercase tracking-widest transition-colors hover:bg-foreground hover:text-background"
              >
                See the flow
              </a>
            </div>
          </div>

          <div className="grid grid-cols-3 gap-2 lg:col-span-8">
            {slabs.map((s, i) => (
              <motion.figure
                key={s.label}
                data-cursor
                className="group relative h-72 overflow-hidden bg-foreground md:h-[26rem]"
                initial={{ clipPath: 'polygon(12% 100%, 100% 100%, 88% 100%, 0% 100%)' }}
                animate={{ clipPath: restClip }}
                whileHover={{ clipPath: hoverClip }}
                transition={{ duration: 0.7, delay: 0.15 * i, ease: [0.16, 1, 0.3, 1] }}
              >
                <img
                  src={s.src}
                  alt={s.alt}
                  className="h-full w-full object-cover grayscale contrast-125 transition duration-700 group-hover:scale-110 group-hover:grayscale-0"
                />
                <div className="absolute inset-0 bg-primary opacity-0 mix-blend-multiply transition-opacity duration-500 group-hover:opacity-40" aria-hidden />
                <figcaption className="absolute inset-x-0 bottom-0 flex flex-col gap-1 p-4 text-background md:p-8">
                  <span className="font-mono text-[10px] tracking-widest md:text-xs">{s.meta}</span>
                  <span className="display text-3xl md:text-6xl">{s.label}</span>
                </figcaption>
              </motion.figure>
            ))}
          </div>
        </div>
      </div>
    </section>
  )
}
