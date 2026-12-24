import { useState } from 'react'
import { SectionHead } from './SectionHead'
import { cn } from '@/lib/utils'

type NodeId = 'react' | 'fastapi' | 'postgres' | 'redis' | 'ws' | 'obs' | 'stream'

const nodes: { id: NodeId; label: string; x: number; y: number }[] = [
  { id: 'react', label: 'React + TS', x: 60, y: 160 },
  { id: 'fastapi', label: 'FastAPI', x: 360, y: 160 },
  { id: 'postgres', label: 'PostgreSQL', x: 660, y: 60 },
  { id: 'redis', label: 'Redis', x: 660, y: 260 },
  { id: 'ws', label: 'WebSockets', x: 360, y: 320 },
  { id: 'obs', label: 'OBS', x: 660, y: 420 },
  { id: 'stream', label: 'MediaMTX', x: 60, y: 420 },
]

const links: { from: NodeId; to: NodeId; d: string; dur: string }[] = [
  { from: 'react', to: 'fastapi', d: 'M220 185 H360', dur: '1.6s' },
  { from: 'fastapi', to: 'postgres', d: 'M520 175 H590 V85 H660', dur: '2s' },
  { from: 'fastapi', to: 'redis', d: 'M520 195 H590 V285 H660', dur: '2s' },
  { from: 'redis', to: 'ws', d: 'M660 300 H590 V345 H520', dur: '1.8s' },
  { from: 'ws', to: 'react', d: 'M360 345 H140 V210', dur: '2.2s' },
  { from: 'obs', to: 'stream', d: 'M660 445 H220', dur: '2.4s' },
  { from: 'stream', to: 'react', d: 'M100 420 V210', dur: '1.6s' },
]

const rows: { id: NodeId; layer: string; tech: string; why: string }[] = [
  { id: 'react', layer: 'Frontend', tech: 'React + TypeScript', why: 'Dashboards, brackets, live scoreboard' },
  { id: 'fastapi', layer: 'Backend', tech: 'FastAPI', why: 'Fast, typed API with auth & roles' },
  { id: 'postgres', layer: 'Database', tech: 'PostgreSQL', why: 'Teams, fixtures, results, history' },
  { id: 'redis', layer: 'Pub/Sub', tech: 'Redis', why: 'Fan-out score updates across servers' },
  { id: 'ws', layer: 'Realtime', tech: 'WebSockets', why: 'Push scores to viewers instantly' },
  { id: 'obs', layer: 'Capture', tech: 'OBS / Browser', why: 'Camera or screen feed to the media server' },
  { id: 'stream', layer: 'Streaming', tech: 'MediaMTX', why: 'RTMP/WHIP ingest, WebRTC + HLS out, replays' },
]

export function Stack() {
  const [hover, setHover] = useState<NodeId | null>(null)
  const lit = (id: NodeId) => hover === null || hover === id

  return (
    <section id="stack" className="border-t-2 border-foreground bg-background py-28">
      <div className="mx-auto flex max-w-[1600px] flex-col gap-14 px-4 md:px-8">
        <SectionHead
          tag="Technology"
          title="The stack"
          kicker="Video runs on our own MediaMTX server: OBS or a browser pushes in, viewers pull sub-second WebRTC or HLS, and every match is recorded for replay."
        />

        <div className="grid gap-8 lg:grid-cols-12">
          <div className="relative overflow-x-auto border-2 border-foreground bg-foreground p-4 lg:col-span-7">
            <svg viewBox="0 0 840 480" className="min-w-[620px]" role="img" aria-label="Architecture diagram showing data flow between services">
              {links.map((l) => {
                const on = hover === null || hover === l.from || hover === l.to
                return (
                  <g key={l.d} opacity={on ? 1 : 0.15} className="transition-opacity">
                    <path d={l.d} fill="none" stroke="var(--color-background)" strokeOpacity={0.35} strokeWidth={2} strokeDasharray="6 6" />
                    <circle r={5} fill="var(--color-primary)">
                      <animateMotion dur={l.dur} repeatCount="indefinite" path={l.d} />
                    </circle>
                  </g>
                )
              })}
              {nodes.map((n) => (
                <g
                  key={n.id}
                  transform={`translate(${n.x} ${n.y})`}
                  opacity={lit(n.id) ? 1 : 0.25}
                  className="cursor-pointer transition-opacity"
                  onMouseEnter={() => setHover(n.id)}
                  onMouseLeave={() => setHover(null)}
                >
                  <polygon
                    points="0,0 160,0 160,38 146,50 0,50"
                    fill={hover === n.id ? 'var(--color-primary)' : 'var(--color-foreground)'}
                    stroke={n.id === 'react' || n.id === 'fastapi' ? 'var(--color-primary)' : 'var(--color-background)'}
                    strokeWidth={2}
                  />
                  <text
                    x={14}
                    y={31}
                    className={cn('text-[15px] font-bold uppercase', hover === n.id ? 'fill-foreground' : 'fill-background')}
                  >
                    {n.label}
                  </text>
                </g>
              ))}
            </svg>
          </div>

          <ul className="flex flex-col lg:col-span-5">
            {rows.map((r) => (
              <li
                key={r.id}
                onMouseEnter={() => setHover(r.id)}
                onMouseLeave={() => setHover(null)}
                data-cursor
                className={cn(
                  'grid grid-cols-[6rem_1fr] gap-4 border-b-2 border-foreground px-3 py-4 transition-colors',
                  hover === r.id && 'bg-primary',
                )}
              >
                <span className="font-mono text-xs uppercase tracking-widest opacity-70">{r.layer}</span>
                <span className="flex flex-col gap-1">
                  <span className="text-lg font-bold uppercase" style={{ fontVariationSettings: "'wdth' 75" }}>
                    {r.tech}
                  </span>
                  <span className="text-sm leading-relaxed opacity-75">{r.why}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  )
}
