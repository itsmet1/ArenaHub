const items = [
  'FT · CS DEPT 3 — 1 MECH',
  'LIVE 67\u2032 · EEE 1 — 1 CIVIL',
  'VALORANT · NOVA 2 — 1 HEXA',
  'CRICKET · ARTS 184/6 (20)',
  'CS2 · RIFT 13 — 9 VANTA',
  'REGISTRATION OPEN · SPRING CUP',
  'BRACKET PUBLISHED · QF DAY 1',
]

export function Ticker() {
  const loop = [...items, ...items]
  return (
    <div className="-rotate-1 overflow-hidden border-y-2 border-foreground bg-primary py-3 text-primary-foreground" aria-label="Live scores ticker">
      <div className="flex w-max animate-marquee gap-10 whitespace-nowrap font-mono text-sm font-bold uppercase tracking-widest">
        {loop.map((t, i) => (
          <span key={i} className="flex items-center gap-10" aria-hidden={i >= items.length}>
            {t}
            <span className="inline-block size-2 rotate-45 bg-foreground" aria-hidden />
          </span>
        ))}
      </div>
    </div>
  )
}
