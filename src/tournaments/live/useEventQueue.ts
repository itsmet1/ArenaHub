import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError, matchesApi, type EventInput, type MatchLive } from '@/lib/api'

/** An event tapped on this device that the server hasn't stored yet. */
export type PendingEvent = EventInput & { client_id: string; queued_at: number }

const RETRY_MS = 5000
const storageKey = (matchId: number) => `arenahub:scorer-queue:match:${matchId}`

function read(matchId: number): PendingEvent[] {
  try {
    const raw = localStorage.getItem(storageKey(matchId))
    return raw ? (JSON.parse(raw) as PendingEvent[]) : []
  } catch {
    return []
  }
}

function write(matchId: number, queue: PendingEvent[]) {
  try {
    if (queue.length) localStorage.setItem(storageKey(matchId), JSON.stringify(queue))
    else localStorage.removeItem(storageKey(matchId))
  } catch {
    /* private mode or full storage: the queue still works for this page */
  }
}

function newId(): string {
  return typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
}

/**
 * Events go through a queue kept in this browser's storage, so a goal tapped with no signal is
 * not lost: it is sent, in order, as soon as the connection is back (also after a reload).
 * Each event carries a client_id, so re-sending one the server already stored is harmless.
 * The server refusing an event (e.g. the match was finished meanwhile) drops it with a message.
 */
export function useEventQueue(matchId: number, onSaved: (m: MatchLive) => void) {
  const queue = useRef<PendingEvent[]>(read(matchId))
  const [pending, setPending] = useState<PendingEvent[]>(queue.current)
  const [offline, setOffline] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const flushing = useRef(false)
  const saved = useRef(onSaved)
  saved.current = onSaved

  const sync = useCallback(() => {
    write(matchId, queue.current)
    setPending([...queue.current])
  }, [matchId])

  const flush = useCallback(async () => {
    if (flushing.current) return
    flushing.current = true
    try {
      while (queue.current.length) {
        const head = queue.current[0]
        try {
          const { queued_at: _queuedAt, ...body } = head
          saved.current(await matchesApi.addEvent(matchId, body))
          setOffline(false)
        } catch (e) {
          if (e instanceof ApiError && e.status === 0) {
            setOffline(true) // keep it; try again when the connection is back
            return
          }
          setError(`Not saved: ${e instanceof Error ? e.message : String(e)}`)
        }
        queue.current = queue.current.filter((p) => p.client_id !== head.client_id)
        sync()
      }
    } finally {
      flushing.current = false
    }
  }, [matchId, sync])

  // Send what an earlier visit left behind; retry while offline and when the browser reconnects.
  useEffect(() => {
    queue.current = read(matchId)
    setPending([...queue.current])
    void flush()
    const again = () => void flush()
    window.addEventListener('online', again)
    const timer = setInterval(() => queue.current.length && again(), RETRY_MS)
    return () => {
      window.removeEventListener('online', again)
      clearInterval(timer)
    }
  }, [matchId, flush])

  const enqueue = useCallback(
    (event: EventInput) => {
      setError(null)
      queue.current = [...queue.current, { ...event, client_id: newId(), queued_at: Date.now() }]
      sync()
      void flush()
    },
    [flush, sync],
  )

  /** Take back the newest event that hasn't been sent yet. Returns false if there is none. */
  const dropLast = useCallback(() => {
    // While sending, the oldest event is already on its way and can only be undone once stored.
    if (!queue.current.length || (flushing.current && queue.current.length === 1)) return false
    queue.current = queue.current.slice(0, -1)
    sync()
    return true
  }, [sync])

  return { pending, offline, error, clearError: () => setError(null), enqueue, dropLast }
}
