import { useMemo } from 'react'
import { useNow } from '@/app/ui'

/**
 * The match clock as it stands now. The server sends a snapshot (seconds at response time and
 * whether it runs); between updates the clock runs on locally, so it needs no message per second.
 */
export function useMatchClock(seconds: number | null | undefined, running: boolean): number | null {
  // A new snapshot (new seconds or running state) restarts the local count from it.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const base = useMemo(() => ({ seconds: seconds ?? 0, at: Date.now() }), [seconds, running])
  const now = useNow(running ? 1000 : 60_000)
  if (seconds == null) return null
  return running ? base.seconds + Math.max(0, Math.floor((now - base.at) / 1000)) : seconds
}

/** 754 → "12:34"; minutes keep counting past 99 rather than rolling into hours. */
export function formatMatchClock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds))
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
}
