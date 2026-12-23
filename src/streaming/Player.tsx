import { useEffect, useRef, useState, type ReactNode } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { Maximize, Volume2, VolumeX, Zap, ShieldCheck, X, Loader2 } from 'lucide-react'
import type { Channel, Recording, Scoreboard } from '@/lib/api'
import { whepPlay } from '@/lib/webrtc'
import { cn } from '@/lib/utils'
import { LiveBadge, SPORT_IMAGE, ViewerBadge, timeAgo } from '@/app/ui'
import { formatMatchClock, useMatchClock } from '@/lib/matchClock'

type Delivery = 'webrtc' | 'hls'
type State = 'connecting' | 'playing' | 'buffering'

const RETRY_MS = 2000
/** Low-latency attempts that may fail in a row before the player settles on HLS. */
const MAX_WEBRTC_FAILURES = 2

/* ---------------------------------------------------------------- score overlay */

function Digit({ value }: { value: number }) {
  return (
    <span className="relative inline-flex h-[1.1em] overflow-hidden">
      <AnimatePresence initial={false}>
        <motion.span
          key={value}
          initial={{ y: '100%' }}
          animate={{ y: 0 }}
          exit={{ y: '-100%', position: 'absolute' }}
          transition={{ duration: 0.4, ease: [0.16, 1, 0.3, 1] }}
        >
          {value}
        </motion.span>
      </AnimatePresence>
    </span>
  )
}

/** What the overlay's clock box shows: the running match clock, else the period or typed label. */
function useClockLabel(sb: Scoreboard): string {
  const seconds = useMatchClock(sb.clock_seconds, sb.clock_running)
  if (sb.source === 'live' && seconds !== null && (sb.clock_running || (seconds > 0 && !sb.period))) {
    return formatMatchClock(seconds)
  }
  return sb.clock
}

export function ScoreOverlay({ sb, className }: { sb: Scoreboard; className?: string }) {
  const clock = useClockLabel(sb)
  if (!sb.visible || !(sb.home_team || sb.away_team)) return null
  // Cricket: "142/6"; a side bowled out shows just its runs.
  const wickets = (w: number | null) =>
    w == null || w >= 10 ? null : <span className="self-end pb-0.5 text-[10px] sm:text-xs">/{w}</span>
  return (
    <div className={cn('flex min-w-0 flex-col items-start gap-px', className)}>
      <div className="flex min-w-0 items-stretch whitespace-nowrap font-mono text-[11px] font-bold sm:text-sm md:text-base">
        {clock ? (
          <span className="flex items-center bg-primary px-2 tabular-nums text-primary-foreground sm:px-3" data-testid="overlay-clock">
            {clock}
          </span>
        ) : null}
        <span className="flex min-w-0 items-center gap-2 bg-foreground px-2.5 py-1.5 uppercase text-background sm:gap-3 sm:px-4 sm:py-2">
          {sb.home_team || 'Home'}
          <span
            className="flex text-base text-primary-ink sm:text-xl md:text-2xl"
            aria-live="polite"
            aria-label={`Score ${sb.home_score} to ${sb.away_score}`}
          >
            <Digit value={sb.home_score} />
            {wickets(sb.home_wickets)}
            <span className="px-1">-</span>
            <Digit value={sb.away_score} />
            {wickets(sb.away_wickets)}
          </span>
          {sb.away_team || 'Away'}
        </span>
      </div>
      {sb.note ? (
        <span
          className="max-w-full truncate bg-foreground/85 px-2.5 py-1 font-mono text-[10px] font-bold uppercase tracking-wider text-background sm:px-4 sm:text-xs"
          data-testid="overlay-note"
        >
          {sb.note}
        </span>
      ) : null}
    </div>
  )
}

/* ---------------------------------------------------------------- player */

type Props = {
  channel: Channel
  vod?: Recording | null
  onExitVod?: () => void
}

export function Player({ channel, vod, onExitVod }: Props) {
  const wrapRef = useRef<HTMLDivElement>(null)
  const videoRef = useRef<HTMLVideoElement>(null)

  const audioOk = channel.status.webrtc_audio_ok
  const [picked, setPicked] = useState<Delivery | null>(null)
  const [fallback, setFallback] = useState(false)
  const delivery: Delivery = picked ?? (fallback || !audioOk ? 'hls' : 'webrtc')

  const [state, setState] = useState<State>('connecting')
  const [muted, setMuted] = useState(true)
  const [notice, setNotice] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)
  // Consecutive low-latency failures; reset once a connection is established.
  const webrtcFailures = useRef(0)

  const live = channel.status.live
  const { whep, hls } = channel.playback

  // Live playback (WHEP or HLS), reconnecting on failure.
  useEffect(() => {
    const video = videoRef.current
    if (!video || vod || !live) return
    let cancelled = false
    let cleanup = () => {}
    let retryTimer: ReturnType<typeof setTimeout> | undefined
    const retry = () => {
      if (!cancelled) retryTimer = setTimeout(() => !cancelled && setAttempt((a) => a + 1), RETRY_MS)
    }
    setState('connecting')

    if (delivery === 'webrtc') {
      // One bad attempt (a hiccup while the stream is starting, a slow network) shouldn't cost
      // viewers their low latency: retry first, fall back to HLS only after repeated failures.
      const failed = (reason: string) => {
        if (cancelled) return
        webrtcFailures.current += 1
        console.warn(`[player] low-latency attempt ${webrtcFailures.current}/${MAX_WEBRTC_FAILURES} failed: ${reason}`)
        if (webrtcFailures.current < MAX_WEBRTC_FAILURES) return retry()
        setNotice('Low-latency mode unavailable on this network. Switched to stable.')
        setFallback(true)
        setPicked(null)
      }
      whepPlay(whep, (stream) => {
        // A cancelled attempt can still deliver tracks after its replacement has started;
        // letting it win would freeze the picture on a stream that's about to close.
        if (cancelled) return
        if (video.srcObject !== stream) video.srcObject = stream
        video.play().catch(() => {})
      })
        .then((s) => {
          if (cancelled) return s.close()
          cleanup = s.close
          let connected = false
          s.pc.onconnectionstatechange = () => {
            const st = s.pc.connectionState
            if (st === 'connected') {
              connected = true
              webrtcFailures.current = 0
            }
            if (st === 'failed' || st === 'disconnected' || st === 'closed') {
              if (cancelled) return
              setState('connecting')
              s.close()
              // A working connection that dropped just reconnects; one that never connected
              // (blocked network path) counts towards falling back to HLS.
              if (connected) retry()
              else failed(`connection ${st} before media flowed`)
            }
          }
        })
        .catch((err: Error & { status?: number }) => {
          if (cancelled) return
          if (err.status === 404) return retry() // publisher just dropped; wait for it
          failed(err.message || String(err))
        })
    } else {
      ;(async () => {
        const { default: Hls } = await import('hls.js')
        if (cancelled) return
        if (Hls.isSupported()) {
          const h = new Hls({ lowLatencyMode: false, liveSyncDurationCount: 2, backBufferLength: 30 })
          h.on(Hls.Events.ERROR, (_e, d) => {
            if (!d.fatal) return
            h.destroy()
            setState('connecting')
            retry()
          })
          h.loadSource(hls)
          h.attachMedia(video)
          cleanup = () => h.destroy()
        } else if (video.canPlayType('application/vnd.apple.mpegurl')) {
          video.src = hls // Safari / iOS native HLS
          cleanup = () => {
            video.removeAttribute('src')
            video.load()
          }
        }
        video.play().catch(() => {})
      })()
    }

    return () => {
      cancelled = true
      clearTimeout(retryTimer)
      cleanup()
      video.srcObject = null
    }
  }, [delivery, live, vod, whep, hls, attempt])

  // Replay (recorded segment) playback.
  useEffect(() => {
    const video = videoRef.current
    if (!video || !vod) return
    video.srcObject = null
    video.src = vod.url
    setState('connecting')
    video.play().catch(() => {})
    return () => {
      video.removeAttribute('src')
      video.load()
    }
  }, [vod])

  useEffect(() => {
    if (!notice) return
    const t = setTimeout(() => setNotice(null), 5000)
    return () => clearTimeout(t)
  }, [notice])

  useEffect(() => {
    if (videoRef.current) videoRef.current.muted = muted
  }, [muted])

  const fullscreen = () => {
    const el = wrapRef.current
    if (!el) return
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {})
    else el.requestFullscreen?.().catch(() => {})
  }

  const showVideo = Boolean(vod) || live

  return (
    <div
      ref={wrapRef}
      className="group/player relative aspect-video w-full overflow-hidden border-2 border-foreground bg-foreground text-background"
    >
      <video
        ref={videoRef}
        className={cn('absolute inset-0 size-full bg-foreground object-contain', !showVideo && 'hidden')}
        playsInline
        autoPlay
        muted={muted}
        controls={Boolean(vod)}
        onPlaying={() => setState('playing')}
        onWaiting={() => setState('buffering')}
      />

      {!showVideo ? <OffAir channel={channel} /> : null}

      {showVideo && state !== 'playing' ? (
        <div className="absolute inset-0 grid place-items-center bg-foreground/60" aria-live="polite">
          <span className="flex items-center gap-3 font-mono text-xs uppercase tracking-widest">
            <Loader2 className="size-4 animate-spin text-primary-ink" aria-hidden />
            {state === 'buffering' ? 'Buffering' : vod ? 'Loading replay' : 'Connecting to stream'}
          </span>
        </div>
      ) : null}

      {/* top overlays */}
      <div className="pointer-events-none absolute inset-x-0 top-0 flex items-start justify-between gap-3 p-3 md:p-5">
        {vod ? (
          <span className="pointer-events-auto flex items-center gap-2 bg-accent px-3 py-1.5 font-mono text-xs font-bold uppercase tracking-widest text-accent-foreground">
            Replay · {new Date(vod.start).toLocaleString()}
            <button type="button" onClick={onExitVod} aria-label="Back to live" className="hover:text-primary-ink">
              <X className="size-4" aria-hidden />
            </button>
          </span>
        ) : (
          <ScoreOverlay sb={channel.scoreboard} />
        )}
        {!vod ? (
          <span className="flex items-center gap-2">
            <LiveBadge live={live} />
            {live ? <ViewerBadge count={channel.status.viewers} /> : null}
          </span>
        ) : null}
      </div>

      {/* tap to unmute */}
      {showVideo && !vod && muted && state === 'playing' ? (
        <button
          type="button"
          onClick={() => setMuted(false)}
          className="absolute bottom-16 left-1/2 flex -translate-x-1/2 items-center gap-2 bg-primary px-4 py-2.5 font-mono text-xs font-bold uppercase tracking-widest text-primary-foreground transition-transform hover:-skew-x-12"
        >
          <VolumeX className="size-4" aria-hidden /> Tap to unmute
        </button>
      ) : null}

      {/* bottom control bar (live only; replays use native controls) */}
      {live && !vod ? (
        <div className="absolute inset-x-0 bottom-0 flex flex-wrap items-center justify-between gap-2 bg-foreground/85 px-3 py-2 opacity-100 transition-opacity md:opacity-0 md:group-hover/player:opacity-100 md:focus-within:opacity-100">
          <div className="flex items-center gap-1">
            <IconBtn label={muted ? 'Unmute' : 'Mute'} onClick={() => setMuted((m) => !m)}>
              {muted ? <VolumeX className="size-4" aria-hidden /> : <Volume2 className="size-4" aria-hidden />}
            </IconBtn>
            <span className="ml-2 font-mono text-[10px] uppercase tracking-widest opacity-70">
              {delivery === 'webrtc' ? 'WebRTC · < 1 s delay' : 'HLS · ~3–5 s delay'}
            </span>
          </div>
          <div className="flex items-center gap-1">
            <div role="group" aria-label="Delivery mode" className="flex border border-background/30">
              <ModeBtn
                active={delivery === 'webrtc'}
                onClick={() => {
                  webrtcFailures.current = 0
                  setPicked('webrtc')
                }}
                title={audioOk ? 'Sub-second latency' : 'This stream has AAC audio — low-latency mode plays video only'}
              >
                <Zap className="size-3.5" aria-hidden /> Low latency
              </ModeBtn>
              <ModeBtn active={delivery === 'hls'} onClick={() => setPicked('hls')} title="Most compatible (incl. iPhone), ~3–5 s behind">
                <ShieldCheck className="size-3.5" aria-hidden /> Stable
              </ModeBtn>
            </div>
            <IconBtn label="Fullscreen" onClick={fullscreen}>
              <Maximize className="size-4" aria-hidden />
            </IconBtn>
          </div>
        </div>
      ) : null}

      <AnimatePresence>
        {notice ? (
          <motion.div
            role="status"
            className="absolute inset-x-0 bottom-0 bg-accent px-4 py-3 font-mono text-xs uppercase tracking-widest text-accent-foreground"
            initial={{ y: '100%' }}
            animate={{ y: 0 }}
            exit={{ y: '100%' }}
          >
            {notice}
          </motion.div>
        ) : null}
      </AnimatePresence>
    </div>
  )
}

function IconBtn({ label, onClick, children }: { label: string; onClick: () => void; children: ReactNode }) {
  return (
    <button type="button" aria-label={label} onClick={onClick} className="p-2 transition-colors hover:text-primary-ink">
      {children}
    </button>
  )
}

function ModeBtn({
  active,
  onClick,
  title,
  children,
}: {
  active: boolean
  onClick: () => void
  title: string
  children: ReactNode
}) {
  return (
    <button
      type="button"
      aria-pressed={active}
      title={title}
      onClick={onClick}
      className={cn(
        'flex items-center gap-1.5 px-2.5 py-1.5 font-mono text-[10px] font-bold uppercase tracking-widest transition-colors',
        active ? 'bg-primary text-primary-foreground' : 'hover:bg-background/10',
      )}
    >
      {children}
    </button>
  )
}

function OffAir({ channel }: { channel: Channel }) {
  const down = channel.status.media_server === 'unreachable'
  return (
    <div className="absolute inset-0">
      <img
        src={SPORT_IMAGE[channel.sport]}
        alt=""
        className="absolute inset-0 size-full object-cover grayscale contrast-125"
        aria-hidden
      />
      <div className="absolute inset-0 bg-foreground/80" aria-hidden />
      <div className="grid-lines absolute inset-0 text-background" aria-hidden />
      <div className="relative flex size-full flex-col items-center justify-center gap-4 p-6 text-center">
        <span className="display text-6xl md:text-9xl">{down ? 'No signal' : 'Off air'}</span>
        <span className="max-w-md font-mono text-xs uppercase tracking-widest opacity-70">
          {down
            ? 'The media server is unreachable. Retrying automatically.'
            : `Last live: ${timeAgo(channel.last_live_at)} · This page goes live on its own when the broadcast starts.`}
        </span>
      </div>
    </div>
  )
}
