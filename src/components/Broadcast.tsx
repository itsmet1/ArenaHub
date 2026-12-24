import { useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, Camera, Gamepad2, Globe, MonitorPlay, Radio, Server, Video } from 'lucide-react'
import { SectionHead } from './SectionHead'
import { cn } from '@/lib/utils'

type Source = 'physical' | 'esports'
type Encoder = 'OBS · RTMP' | 'Browser · WebRTC'

const SOURCES: Record<Source, { label: string; icon: typeof Camera; capture: string; img: string; alt: string; match: string }> = {
  physical: {
    label: 'Physical sport',
    icon: Camera,
    capture: 'Camera records the pitch',
    img: '/images/football.png',
    alt: 'University football match seen from the touchline camera',
    match: 'CS Dept 2–1 Mech',
  },
  esports: {
    label: 'Esports',
    icon: Gamepad2,
    capture: 'Game screen is captured',
    img: '/images/esports.png',
    alt: 'Esports players competing on stage',
    match: 'Nova 1–0 Rift · Map 2',
  },
}

function Pipe() {
  return (
    <div className="relative flex h-10 w-0.5 items-center justify-center self-center bg-foreground/20 md:h-0.5 md:w-auto md:flex-1" aria-hidden>
      <motion.span
        className="absolute left-1/2 size-2 -translate-x-1/2 bg-primary md:hidden"
        animate={{ top: ['0%', '100%'] }}
        transition={{ duration: 1.1, repeat: Infinity, ease: 'linear' }}
      />
      <motion.span
        className="absolute top-1/2 hidden size-2 -translate-y-1/2 bg-primary md:block"
        animate={{ left: ['0%', '100%'] }}
        transition={{ duration: 1.1, repeat: Infinity, ease: 'linear' }}
      />
    </div>
  )
}

function Node({ icon: Icon, title, note, active }: { icon: typeof Camera; title: string; note: string; active?: boolean }) {
  return (
    <div
      className={cn(
        'flex flex-col gap-2 border-2 border-foreground p-4 md:w-48',
        active ? 'bg-primary text-primary-foreground' : 'bg-background',
      )}
    >
      <Icon className="size-5" aria-hidden />
      <span className="text-lg font-bold uppercase leading-tight">{title}</span>
      <span className={cn('font-mono text-xs leading-relaxed', !active && 'opacity-70')}>{note}</span>
    </div>
  )
}

export function Broadcast() {
  const [source, setSource] = useState<Source>('physical')
  const [encoder, setEncoder] = useState<Encoder>('OBS · RTMP')
  const s = SOURCES[source]

  return (
    <section id="stream" className="border-t-2 border-foreground bg-background py-28">
      <div className="mx-auto flex max-w-[1600px] flex-col gap-14 px-4 md:px-8">
        <SectionHead
          tag="Live streaming"
          title="On Air"
          kicker="ArenaHub streams the match itself. Push from OBS or straight from a browser tab. Viewers watch under a second behind the pitch, with the official score on top and a replay afterwards."
        />

        <div className="flex flex-wrap gap-6">
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-2 font-mono text-xs uppercase tracking-widest opacity-60">Source</legend>
            <div className="flex border-2 border-foreground">
              {(Object.keys(SOURCES) as Source[]).map((k) => (
                <button
                  key={k}
                  type="button"
                  aria-pressed={source === k}
                  onClick={() => setSource(k)}
                  className={cn(
                    'px-4 py-2 font-mono text-xs font-bold uppercase tracking-widest transition-colors',
                    source === k ? 'bg-foreground text-background' : 'hover:bg-foreground/10',
                  )}
                >
                  {SOURCES[k].label}
                </button>
              ))}
            </div>
          </fieldset>
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-2 font-mono text-xs uppercase tracking-widest opacity-60">Encoder</legend>
            <div className="flex border-2 border-foreground">
              {(['OBS · RTMP', 'Browser · WebRTC'] as Encoder[]).map((p) => (
                <button
                  key={p}
                  type="button"
                  aria-pressed={encoder === p}
                  onClick={() => setEncoder(p)}
                  className={cn(
                    'px-4 py-2 font-mono text-xs font-bold uppercase tracking-widest transition-colors',
                    encoder === p ? 'bg-accent text-accent-foreground' : 'hover:bg-foreground/10',
                  )}
                >
                  {p}
                </button>
              ))}
            </div>
          </fieldset>
        </div>

        <div className="flex flex-col items-stretch md:flex-row md:items-center">
          <Node icon={s.icon} title={s.label} note={s.capture} />
          <Pipe />
          {encoder === 'OBS · RTMP' ? (
            <Node icon={Video} title="OBS Studio" note="Encodes, pushes RTMP / WHIP" />
          ) : (
            <Node icon={Globe} title="Browser" note="Camera or screen, no install" />
          )}
          <Pipe />
          <Node icon={Server} title="ArenaHub Media" note="Ingests, records, repackages" />
          <Pipe />
          <Node icon={MonitorPlay} title="Viewers" note="WebRTC < 1 s · HLS fallback" active />
        </div>

        <div className="relative aspect-video w-full overflow-hidden border-2 border-foreground bg-foreground md:aspect-[21/9]">
          <AnimatePresence mode="wait">
            <motion.img
              key={s.img}
              src={s.img}
              alt={s.alt}
              className="absolute inset-0 size-full object-cover"
              initial={{ opacity: 0, scale: 1.08 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.6, ease: [0.16, 1, 0.3, 1] }}
            />
          </AnimatePresence>
          <div className="absolute left-4 top-4 flex items-center gap-2 bg-primary px-3 py-1.5 font-mono text-xs font-bold uppercase tracking-widest text-primary-foreground">
            <span className="size-2 animate-blink rounded-full bg-foreground" aria-hidden />
            Live · {encoder === 'OBS · RTMP' ? 'from OBS' : 'from browser'}
          </div>
          <div className="absolute inset-x-0 bottom-0 flex flex-wrap items-end justify-between gap-4 bg-foreground/85 px-4 py-3 text-background md:px-6">
            <span className="font-mono text-xs uppercase tracking-widest opacity-70">ArenaHub match page</span>
            <span className="display text-3xl md:text-5xl">{s.match}</span>
          </div>
        </div>

        <div className="flex flex-wrap gap-3">
          <Link
            to="/live"
            className="clip-slash flex items-center gap-2 bg-foreground px-6 py-4 font-mono text-sm font-bold uppercase tracking-widest text-background transition-colors hover:bg-primary hover:text-primary-foreground"
          >
            Watch live <ArrowUpRight className="size-4" aria-hidden />
          </Link>
          <Link
            to="/live/new"
            className="flex items-center gap-2 border-2 border-foreground px-6 py-4 font-mono text-sm font-bold uppercase tracking-widest transition-colors hover:bg-foreground hover:text-background"
          >
            <Radio className="size-4" aria-hidden /> Go live
          </Link>
        </div>
      </div>
    </section>
  )
}
