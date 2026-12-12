/**
 * Live updates from the API (backend/app/realtime.py).
 *
 * One WebSocket per tab, opened while any component listens. Topics:
 *   user:<id>  tournament:<id>  channel:<slug>  channels
 * Events only say *what* changed ({topic, type}); components refetch through the REST API.
 * After a reconnect every listener is called once with type "resync", because events sent while
 * the socket was down are lost. Pages keep a slow poll as a fallback for when the socket is down.
 */
import { useCallback, useEffect, useRef, useSyncExternalStore } from 'react'
import { BASE, expiresSoon, getToken, onTokenChange, renewSession } from './api'

export type RealtimeEvent = { topic: string; type: 'changed' | 'status' | 'resync' }
type Listener = (e: RealtimeEvent) => void

const PING_MS = 25_000
const MAX_BACKOFF_MS = 30_000

function socketUrl(): string {
  const origin = BASE
    ? BASE.replace(/^http/, 'ws')
    : `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}`
  return `${origin}/api/v1/ws`
}

/** The signed-in user's id from the token, so a mere renewal doesn't force a reconnect. */
function identity(token: string | null): string | null {
  if (!token) return null
  try {
    return String(JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/'))).sub)
  } catch {
    return null
  }
}

class RealtimeClient {
  private ws: WebSocket | null = null
  private listeners = new Map<string, Set<Listener>>()
  private connected = false
  private stateListeners = new Set<() => void>()
  private attempt = 0
  private retryTimer: ReturnType<typeof setTimeout> | null = null
  private pingTimer: ReturnType<typeof setInterval> | null = null
  private everConnected = false
  private who: string | null = null

  constructor() {
    onTokenChange(() => {
      // Signed in or out: re-authenticate the open socket and retry every topic (some, like
      // `user:` or draft tournaments, depend on who is asking). Renewals keep the same identity.
      if (this.connected && identity(getToken()) !== this.who) {
        this.authenticate()
        for (const topic of this.listeners.keys()) this.send({ action: 'subscribe', topic })
        this.resync()
      }
    })
    if (typeof document !== 'undefined') {
      document.addEventListener('visibilitychange', () => {
        // Phones suspend background tabs; reconnect straight away when the page is shown again.
        if (!document.hidden && !this.ws && this.listeners.size) this.connectNow()
      })
    }
  }

  isConnected = () => this.connected

  onState = (fn: () => void) => {
    this.stateListeners.add(fn)
    return () => {
      this.stateListeners.delete(fn)
    }
  }

  subscribe(topic: string, fn: Listener): () => void {
    let set = this.listeners.get(topic)
    if (!set) {
      set = new Set()
      this.listeners.set(topic, set)
      this.send({ action: 'subscribe', topic })
    }
    set.add(fn)
    if (!this.ws && !this.retryTimer) this.connectNow()
    return () => {
      const s = this.listeners.get(topic)
      if (!s) return
      s.delete(fn)
      if (!s.size) {
        this.listeners.delete(topic)
        this.send({ action: 'unsubscribe', topic })
        if (!this.listeners.size) this.close()
      }
    }
  }

  private send(msg: object) {
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify(msg))
  }

  private setConnected(v: boolean) {
    if (this.connected === v) return
    this.connected = v
    this.stateListeners.forEach((fn) => fn())
  }

  private connectNow() {
    if (this.retryTimer) clearTimeout(this.retryTimer)
    this.retryTimer = null
    void this.open()
  }

  private async open() {
    if (this.ws || !this.listeners.size || typeof WebSocket === 'undefined') return
    const token = getToken()
    if (token && expiresSoon(token)) await renewSession()
    if (this.ws || !this.listeners.size) return // raced with another open() or everyone left
    const ws = new WebSocket(socketUrl())
    this.ws = ws

    ws.onopen = () => {
      this.attempt = 0
      this.authenticate() // first message, so the token never appears in a URL or access log
      for (const topic of this.listeners.keys()) this.send({ action: 'subscribe', topic })
      this.pingTimer = setInterval(() => this.send({ action: 'ping' }), PING_MS)
      this.setConnected(true)
      if (this.everConnected) this.resync() // anything may have changed while we were away
      this.everConnected = true
    }
    ws.onmessage = (msg) => {
      let data: { topic?: string; type?: string }
      try {
        data = JSON.parse(String(msg.data))
      } catch {
        return
      }
      if (data.topic && (data.type === 'changed' || data.type === 'status')) {
        const e = { topic: data.topic, type: data.type } as RealtimeEvent
        this.listeners.get(data.topic)?.forEach((fn) => fn(e))
      }
    }
    ws.onclose = () => {
      if (this.ws !== ws) return // replaced by restart()
      this.cleanup()
      if (this.listeners.size) this.scheduleRetry()
    }
  }

  private authenticate() {
    const token = getToken()
    this.who = identity(token)
    this.send({ action: 'auth', token })
  }

  private resync() {
    for (const [topic, set] of this.listeners) set.forEach((fn) => fn({ topic, type: 'resync' }))
  }

  private scheduleRetry() {
    const delay = Math.min(MAX_BACKOFF_MS, 1000 * 2 ** this.attempt) * (0.75 + Math.random() / 2)
    this.attempt += 1
    this.retryTimer = setTimeout(() => {
      this.retryTimer = null
      void this.open()
    }, delay)
  }

  private cleanup() {
    if (this.pingTimer) clearInterval(this.pingTimer)
    this.pingTimer = null
    this.ws = null
    this.setConnected(false)
  }

  private close() {
    const ws = this.ws
    if (this.retryTimer) clearTimeout(this.retryTimer)
    this.retryTimer = null
    this.cleanup()
    this.everConnected = false
    ws?.close()
  }
}

export const realtime = new RealtimeClient()

/** True while the live-update socket is open. */
export function useRealtimeConnected(): boolean {
  return useSyncExternalStore(realtime.onState, realtime.isConnected, () => false)
}

/**
 * Call `onChange` when any of `topics` changes (bursts within 150 ms are merged into one call).
 * Pass null/empty topics to listen to nothing.
 */
export function useLiveTopics(topics: (string | null | undefined)[], onChange: () => void) {
  const fn = useRef(onChange)
  fn.current = onChange
  const key = topics.filter(Boolean).join('|')
  const fire = useDebounced(() => fn.current(), 150)

  useEffect(() => {
    if (!key) return
    const offs = key.split('|').map((t) => realtime.subscribe(t, fire))
    return () => offs.forEach((off) => off())
  }, [key, fire])
}

function useDebounced(fn: () => void, ms: number) {
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const latest = useRef(fn)
  latest.current = fn
  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current)
  }, [])
  return useCallback(() => {
    if (timer.current) clearTimeout(timer.current)
    timer.current = setTimeout(() => latest.current(), ms)
  }, [ms])
}
