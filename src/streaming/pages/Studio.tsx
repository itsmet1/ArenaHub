import { useEffect, useRef, useState, type ChangeEvent, type KeyboardEvent, type ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { AnimatePresence, motion } from 'motion/react'
import {
  Camera,
  ExternalLink,
  Mic,
  MicOff,
  Minus,
  MonitorUp,
  QrCode,
  Plus,
  Radio,
  RefreshCw,
  Square,
  Trash2,
  Video,
} from 'lucide-react'
import { api, ApiError, type Channel, type ChannelPatch, type Ingest, type MatchLink } from '@/lib/api'
import { useLiveTopics } from '@/lib/realtime'
import { useAuth } from '@/lib/auth'
import { GateMessage, RequireUser } from '@/app/Gate'
import { cn } from '@/lib/utils'
import { Player, ScoreOverlay } from '../Player'
import { PRESETS, useBroadcast, type PresetKey, type SourceKind } from '../useBroadcast'
import {
  Btn,
  CopyField,
  ErrorBar,
  Field,
  LiveBadge,
  Page,
  Segmented,
  Tag,
  Toggle,
  ViewerBadge,
  formatDuration,
  inputCls,
  timeAgo,
  useNow,
  usePoll,
} from '@/app/ui'
import { ConfirmButton } from '@/app/kit'

type Mode = 'browser' | 'encoder'

export function Studio() {
  return (
    <RequireUser>
      <StudioAccess />
    </RequireUser>
  )
}

/* ======================================================================= access */

type Access = 'loading' | 'ok' | 'forbidden' | 'missing' | 'error'

/** Fetching the stream key doubles as the permission check: only the owner or an admin gets it. */
function StudioAccess() {
  const { slug = '' } = useParams()
  const { user } = useAuth()
  const [access, setAccess] = useState<Access>('loading')
  const [ingest, setIngest] = useState<Ingest | null>(null)
  const [message, setMessage] = useState('')

  useEffect(() => {
    let alive = true
    setAccess('loading')
    api.getIngest(slug).then(
      (i) => {
        if (!alive) return
        setIngest(i)
        setAccess('ok')
      },
      (e: ApiError) => {
        if (!alive) return
        setMessage(e.message)
        setAccess(e.status === 403 ? 'forbidden' : e.status === 404 ? 'missing' : 'error')
      },
    )
    return () => {
      alive = false
    }
  }, [slug, user?.id])

  if (access === 'loading') return <Page>{null}</Page>
  if (access === 'missing') return <GateMessage tag="404" title="No such channel" />
  if (access === 'forbidden') {
    return (
      <GateMessage tag="Studio · not yours" title="Only the channel owner can broadcast here">
        <p className="max-w-xl leading-relaxed opacity-80">
          You're signed in as {user?.name}. Channels are run by the organizer or scorer who created them (and admins).
        </p>
        <Link
          to={`/live/${slug}`}
          className="border-2 border-foreground px-6 py-3 font-mono text-xs font-bold uppercase tracking-widest transition-colors hover:bg-foreground hover:text-background"
        >
          Watch this stream
        </Link>
      </GateMessage>
    )
  }
  if (access === 'error' || !ingest) {
    return (
      <GateMessage tag="Studio" title="Couldn't open the studio">
        <ErrorBar>{message}</ErrorBar>
      </GateMessage>
    )
  }
  return <StudioInner slug={slug} ingest={ingest} onIngest={setIngest} />
}

/* ======================================================================= studio */

function StudioInner({ slug, ingest, onIngest }: { slug: string; ingest: Ingest; onIngest: (i: Ingest) => void }) {
  const nav = useNavigate()
  const { data: channel, error, setData, refresh } = usePoll(() => api.getChannel(slug), 3000, [slug], [`channel:${slug}`])
  // A linked fixture's result shows on the overlay as soon as it is confirmed.
  useLiveTopics([channel?.match && `tournament:${channel.match.tournament_id}`], refresh)
  const [mode, setMode] = useState<Mode>('browser')
  const bc = useBroadcast(ingest)
  const now = useNow(1000)

  const patch = async (body: ChannelPatch) => {
    if (channel && body.match_id === undefined) {
      // optimistic: reflect the change immediately
      const sb = { ...channel.scoreboard }
      if (body.home_team !== undefined) sb.home_team = body.home_team
      if (body.away_team !== undefined) sb.away_team = body.away_team
      if (body.home_score !== undefined) sb.home_score = body.home_score
      if (body.away_score !== undefined) sb.away_score = body.away_score
      if (body.clock_label !== undefined) sb.clock = body.clock_label
      if (body.scoreboard_visible !== undefined) sb.visible = body.scoreboard_visible
      setData({ ...channel, ...(body.record !== undefined ? { record: body.record } : {}), scoreboard: sb })
    }
    try {
      setData(await api.updateChannel(slug, body))
    } catch (e) {
      if (body.match_id !== undefined) throw e // the match picker shows why
      /* next poll restores server state */
    }
  }

  if (error instanceof ApiError && error.status === 404) {
    return (
      <Page>
        <div className="mx-auto max-w-[1600px] px-4 py-20 md:px-8">
          <h1 className="display text-7xl">Channel deleted</h1>
        </div>
      </Page>
    )
  }

  const serverLive = Boolean(channel?.status.live)
  const browserLive = bc.phase === 'live'
  const uptime = channel?.status.since ? formatDuration((now - new Date(channel.status.since).getTime()) / 1000) : '00:00'

  return (
    <Page>
      {/* status strip */}
      <div className={cn('border-b-2 border-foreground transition-colors', serverLive ? 'bg-primary' : 'bg-background')}>
        <div className="mx-auto flex max-w-[1600px] flex-wrap items-center justify-between gap-4 px-4 py-3 md:px-8">
          <div className="flex items-center gap-3">
            <LiveBadge live={serverLive} className={serverLive ? 'bg-foreground text-background' : ''} />
            {serverLive ? <ViewerBadge count={channel!.status.viewers} /> : null}
            <span className="font-mono text-xs font-bold uppercase tracking-widest">
              {serverLive ? uptime : bc.phase === 'connecting' ? 'Connecting…' : 'Ready'}
            </span>
          </div>
          <Link
            to={`/live/${slug}`}
            target="_blank"
            className="flex items-center gap-2 font-mono text-xs font-bold uppercase tracking-widest underline-offset-4 hover:underline"
          >
            Viewer page <ExternalLink className="size-3.5" aria-hidden />
          </Link>
        </div>
      </div>

      <div className="mx-auto flex max-w-[1600px] flex-col gap-6 px-4 py-8 md:px-8">
        <div className="flex flex-col gap-3">
          <Tag>Studio</Tag>
          <h1 className="display text-5xl md:text-7xl">{channel?.title ?? '—'}</h1>
        </div>

        {channel?.status.media_server === 'unreachable' ? (
          <ErrorBar>Media server unreachable. Start MediaMTX (see backend/README.md) to go live.</ErrorBar>
        ) : null}

        {channel ? (
          <StopControl
            channel={channel}
            onStop={async () => {
              if (browserLive || bc.phase === 'connecting') bc.endLive()
              setData((await api.stopChannel(slug)).channel)
            }}
            onResume={async () => setData(await api.resumeChannel(slug))}
          />
        ) : null}

        <div className="grid gap-6 lg:grid-cols-12">
          {/* ---------------------------------------------------- left: source */}
          <div className="flex flex-col gap-4 lg:col-span-8">
            <Segmented<Mode>
              label="Broadcast from"
              value={mode}
              onChange={(m) => !browserLive && setMode(m)}
              tone="accent"
              options={[
                { value: 'browser', label: <><Camera className="size-4" aria-hidden /> This browser</> },
                { value: 'encoder', label: <><Video className="size-4" aria-hidden /> OBS / encoder</> },
              ]}
            />

            {mode === 'browser' ? (
              <BrowserPanel bc={bc} channel={channel} ready={!channel?.stopped_at} />
            ) : (
              <EncoderPanel channel={channel} ingest={ingest} slug={slug} onRotated={onIngest} />
            )}
          </div>

          {/* ---------------------------------------------------- right: control */}
          <div className="flex flex-col gap-4 lg:col-span-4">
            {channel ? <ScoreboardPanel channel={channel} onPatch={patch} /> : null}
            {channel ? (
              <SettingsPanel
                channel={channel}
                onPatch={patch}
                onDelete={async () => {
                  bc.endLive()
                  await api.deleteChannel(slug)
                  nav('/live')
                }}
              />
            ) : null}
          </div>
        </div>
      </div>
    </Page>
  )
}

/* ======================================================================= stop */

/** End a broadcast from any source (this browser, OBS, a phone app) so it can't simply reconnect. */
function StopControl({ channel, onStop, onResume }: { channel: Channel; onStop: () => Promise<void>; onResume: () => Promise<void> }) {
  const [error, setError] = useState<string | null>(null)
  const act = (fn: () => Promise<void>) => async () => {
    setError(null)
    try {
      await fn()
    } catch (e) {
      setError((e as Error).message)
    }
  }
  if (channel.stopped_at) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-3 border-2 border-foreground bg-foreground/5 p-4" role="status">
        <p className="text-sm">
          <strong>Stream stopped</strong> {timeAgo(channel.stopped_at)}. Encoders can't connect until you allow it again; the
          stream key stays the same.
        </p>
        {channel.can_manage ? (
          <Btn variant="solid" onClick={act(onResume)}>
            <Radio className="size-4" aria-hidden /> Allow streaming again
          </Btn>
        ) : null}
        {error ? <ErrorBar>{error}</ErrorBar> : null}
      </div>
    )
  }
  if (!channel.status.live || !channel.can_stop) return null
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-2 border-primary p-4">
      <p className="text-sm">
        On air. <strong>Stop stream</strong> disconnects whatever is broadcasting (OBS, a phone app or this browser) and keeps it
        from reconnecting.
      </p>
      <ConfirmButton
        label="Stop stream"
        icon={<Square className="size-4 fill-current" aria-hidden />}
        question="Stop the broadcast for every viewer?"
        confirmLabel="Yes, stop it"
        onConfirm={act(onStop)}
      />
      {error ? <ErrorBar>{error}</ErrorBar> : null}
    </div>
  )
}

/* ======================================================================= browser */

function BrowserPanel({
  bc,
  channel,
  ready,
}: {
  bc: ReturnType<typeof useBroadcast>
  channel: Channel | null
  ready: boolean
}) {
  const videoRef = useRef<HTMLVideoElement>(null)
  const now = useNow(1000)

  useEffect(() => {
    if (videoRef.current) videoRef.current.srcObject = bc.stream
  }, [bc.stream])

  const live = bc.phase === 'live'
  const pick = (k: SourceKind) => bc.switchTo(k)

  return (
    <div className="flex flex-col gap-4">
      <div className="relative aspect-video w-full overflow-hidden border-2 border-foreground bg-foreground text-background">
        <video
          ref={videoRef}
          autoPlay
          muted
          playsInline
          className={cn('absolute inset-0 size-full object-contain', bc.source === 'camera' && '-scale-x-100', !bc.stream && 'hidden')}
        />
        {!bc.stream ? (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-6 p-6 text-center">
            <div className="grid-lines absolute inset-0 text-background" aria-hidden />
            {bc.blocked ? (
              <>
                <span className="display relative text-4xl md:text-6xl">Camera blocked here</span>
                <p className="relative max-w-lg text-sm leading-relaxed opacity-80">{bc.blocked}</p>
              </>
            ) : (
              <>
                <span className="display relative text-5xl md:text-7xl">Pick a source</span>
                <div className="relative flex flex-wrap justify-center gap-3">
                  <Btn variant="primary" onClick={() => pick('camera')}>
                    <Camera className="size-4" aria-hidden /> Camera
                  </Btn>
                  {bc.canShareScreen ? (
                    <Btn className="border-2 border-background hover:bg-background hover:text-foreground" onClick={() => pick('screen')}>
                      <MonitorUp className="size-4" aria-hidden /> Screen / game
                    </Btn>
                  ) : null}
                </div>
                <span className="relative max-w-md font-mono text-[10px] uppercase tracking-widest opacity-60">
                  Esports: share the game window. Physical sport: use a phone or webcam on the touchline.
                </span>
              </>
            )}
          </div>
        ) : null}

        {bc.stream ? (
          <>
            <div className="absolute left-3 top-3 md:left-5 md:top-5">{channel ? <ScoreOverlay sb={channel.scoreboard} /> : null}</div>
            <div className="absolute right-3 top-3 flex gap-2 md:right-5 md:top-5">
              <span
                className={cn(
                  'flex items-center gap-2 px-3 py-1.5 font-mono text-xs font-bold uppercase tracking-widest',
                  live ? 'bg-primary text-primary-foreground' : 'bg-foreground text-background',
                )}
              >
                <span className={cn('size-2 rounded-full', live ? 'animate-blink bg-foreground' : 'bg-muted')} aria-hidden />
                {live ? `On air · ${formatDuration((now - (bc.liveSince ?? now)) / 1000)}` : bc.phase === 'connecting' ? 'Connecting' : 'Preview'}
              </span>
            </div>
            {bc.stats && live ? (
              <div className="absolute inset-x-0 bottom-0 flex flex-wrap gap-x-6 gap-y-1 bg-foreground/85 px-4 py-2 font-mono text-[10px] uppercase tracking-widest">
                <span>{bc.stats.width}×{bc.stats.height}</span>
                <span>{bc.stats.fps} fps</span>
                <span className={cn(bc.stats.kbps < 300 && 'text-primary-ink')}>{bc.stats.kbps.toLocaleString()} kbps</span>
                <span className="opacity-60">WebRTC · WHIP</span>
              </div>
            ) : null}
          </>
        ) : null}
      </div>

      {bc.error ? <ErrorBar>{bc.error}</ErrorBar> : null}

      {bc.stream ? (
        <div className="grid gap-4 border-2 border-foreground p-4 md:grid-cols-2 md:p-5">
          <div className="flex flex-col gap-2">
            <span className="font-mono text-xs uppercase tracking-widest opacity-70">Source {live ? '· swaps without dropping viewers' : ''}</span>
            <Segmented<SourceKind>
              label="Source"
              value={bc.source}
              onChange={pick}
              options={[
                { value: 'camera' as const, label: <><Camera className="size-4" aria-hidden /> Camera</> },
                ...(bc.canShareScreen
                  ? [{ value: 'screen' as const, label: <><MonitorUp className="size-4" aria-hidden /> Screen</> }]
                  : []),
              ]}
            />
          </div>
          <div className="flex flex-col gap-2">
            <span className="font-mono text-xs uppercase tracking-widest opacity-70">Quality</span>
            <Segmented<PresetKey>
              label="Quality"
              value={bc.preset}
              onChange={(p) => bc.changePreset(p)}
              options={(Object.keys(PRESETS) as PresetKey[]).map((k) => ({ value: k, label: k }))}
            />
          </div>
          {bc.source === 'camera' && bc.cameras.length > 1 ? (
            <Field label="Camera">
              <select className={inputCls} value={bc.cameraId} onChange={(e) => bc.switchTo('camera', { cameraId: e.target.value })}>
                {bc.cameras.map((d, i) => (
                  <option key={d.deviceId} value={d.deviceId}>
                    {d.label || `Camera ${i + 1}`}
                  </option>
                ))}
              </select>
            </Field>
          ) : null}
          {bc.mics.length > 1 ? (
            <Field label="Microphone">
              <select className={inputCls} value={bc.micId} onChange={(e) => bc.switchTo(bc.source, { micId: e.target.value })}>
                {bc.mics.map((d, i) => (
                  <option key={d.deviceId} value={d.deviceId}>
                    {d.label || `Microphone ${i + 1}`}
                  </option>
                ))}
              </select>
            </Field>
          ) : null}

          <div className="flex flex-wrap gap-3 md:col-span-2">
            {live || bc.phase === 'connecting' ? (
              <Btn variant="solid" onClick={bc.endLive} className="flex-1 py-5 text-sm">
                <Square className="size-4 fill-current" aria-hidden /> End broadcast
              </Btn>
            ) : (
              <button
                type="button"
                disabled={!ready}
                onClick={bc.goLive}
                className="clip-slash flex flex-1 items-center justify-center gap-2 bg-primary px-6 py-5 font-mono text-sm font-bold uppercase tracking-widest text-primary-foreground transition-colors hover:bg-foreground hover:text-background disabled:opacity-40"
              >
                <Radio className="size-4" aria-hidden /> Go live
              </button>
            )}
            <Btn onClick={bc.toggleMic} disabled={!bc.hasAudio} aria-pressed={bc.micMuted} className={cn(bc.micMuted && 'bg-foreground text-background')}>
              {bc.micMuted ? <MicOff className="size-4" aria-hidden /> : <Mic className="size-4" aria-hidden />}
              {bc.micMuted ? 'Mic off' : 'Mic on'}
            </Btn>
          </div>
        </div>
      ) : null}
    </div>
  )
}

/* ======================================================================= encoder */

function EncoderPanel({
  channel,
  ingest,
  slug,
  onRotated,
}: {
  channel: Channel | null
  ingest: Ingest | null
  slug: string
  onRotated: (i: Ingest) => void
}) {
  const [confirm, setConfirm] = useState(false)
  const rotate = async () => {
    onRotated(await api.rotateKey(slug))
    setConfirm(false)
  }
  return (
    <div className="flex flex-col gap-4">
      {channel?.status.live ? (
        <Player channel={channel} />
      ) : (
        <div className="relative flex aspect-[21/9] flex-col items-center justify-center gap-3 overflow-hidden border-2 border-foreground bg-foreground p-6 text-center text-background">
          <div className="grid-lines absolute inset-0 text-background" aria-hidden />
          <span className="display relative text-5xl md:text-7xl">Waiting for signal</span>
          <span className="relative font-mono text-xs uppercase tracking-widest opacity-60">
            Press “Start streaming” in OBS. This preview appears within a few seconds.
          </span>
        </div>
      )}

      {ingest ? (
        <div className="grid gap-6 border-2 border-foreground p-4 md:p-6 xl:grid-cols-2">
          <Block n="01" title="RTMP" note="OBS, Streamlabs, vMix, Larix (phone). Most compatible.">
            <CopyField label="Server" value={ingest.rtmp_server} />
            <CopyField label="Stream key" value={ingest.rtmp_stream_key} secret />
            <CopyField label="Full URL · phone apps (Larix, etc.)" value={`${ingest.rtmp_server}/${ingest.rtmp_stream_key}`} secret />
            <PhoneQr url={`${ingest.rtmp_server}/${ingest.rtmp_stream_key}`} name={channel?.title ?? slug} />
            {/localhost|127\.0\.0\.1/.test(ingest.rtmp_server) ? (
              <p className="text-xs text-primary-ink">
                This address only works on this computer. To stream from a phone, open this page using the
                computer's network address (e.g. http://192.168.x.x:3000) and this address will follow it.
              </p>
            ) : null}
          </Block>
          <Block n="02" title="WHIP" note="OBS 30+: Service “WHIP”. Sub-second for viewers, with sound.">
            <CopyField label="Server" value={new URL(ingest.whip_url, window.location.href).toString()} />
            <CopyField label="Bearer token" value={ingest.stream_key} secret />
          </Block>
          <Block n="03" title="SRT" note="Unstable networks (mobile data). Paste as the full URL.">
            <CopyField label="SRT URL" value={ingest.srt_url} secret />
          </Block>
          <Block n="04" title="Encoder settings" note="Recommended for a smooth stream.">
            <ul className="grid grid-cols-2 gap-px bg-foreground/15 font-mono text-xs uppercase">
              {[
                ['Video', 'H.264 (x264 / NVENC)'],
                ['Rate control', 'CBR'],
                ['Bitrate', '2500–4500 kbps'],
                ['Keyframe', '1 s'],
                ['Profile', 'Baseline / Main'],
                ['Audio', 'RTMP: AAC 128k · WHIP: Opus'],
              ].map(([k, v]) => (
                <li key={k} className="flex flex-col gap-1 bg-background p-3">
                  <span className="text-[10px] tracking-widest opacity-60">{k}</span>
                  <span className="font-bold normal-case">{v}</span>
                </li>
              ))}
            </ul>
          </Block>
          <div className="flex flex-wrap items-center justify-between gap-3 border-t-2 border-foreground pt-4 xl:col-span-2">
            <span className="text-sm opacity-70">Key leaked? Rotate it. Encoders using the old key are refused on their next connect.</span>
            {confirm ? (
              <span className="flex gap-2">
                <Btn variant="primary" onClick={rotate}>
                  <RefreshCw className="size-4" aria-hidden /> Yes, rotate
                </Btn>
                <Btn variant="ghost" onClick={() => setConfirm(false)}>
                  Cancel
                </Btn>
              </span>
            ) : (
              <Btn onClick={() => setConfirm(true)}>
                <RefreshCw className="size-4" aria-hidden /> Rotate key
              </Btn>
            )}
          </div>
        </div>
      ) : (
        <div className="h-40 animate-pulse border-2 border-foreground bg-foreground/10" />
      )}
      {channel && !channel.status.webrtc_audio_ok && channel.status.live ? (
        <p className="border-l-4 border-accent pl-4 text-sm opacity-80">
          This stream carries AAC audio (RTMP). Viewers get it over HLS (~3–5 s) so they keep sound. Use WHIP
          with Opus for sub-second latency with audio.
        </p>
      ) : null}
    </div>
  )
}

/** Larix Broadcaster "Grove" link: opening it (e.g. by scanning) adds the connection in Larix. */
function larixLink(url: string, name: string) {
  const q = [
    ['conn[][url]', url],
    ['conn[][name]', `ArenaHub · ${name}`.slice(0, 60)],
    ['conn[][overwrite]', 'on'],
  ]
  return `larix://set/v1?${q.map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join('&')}`
}

/**
 * Scan-to-connect for phone encoders. The code contains the stream key, so it stays hidden until
 * asked for, and is drawn locally (nothing is sent to a QR service).
 */
function PhoneQr({ url, name }: { url: string; name: string }) {
  const [kind, setKind] = useState<'larix' | 'url'>('larix')
  const [shown, setShown] = useState(false)
  const [src, setSrc] = useState<string | null>(null)
  const text = kind === 'larix' ? larixLink(url, name) : url

  useEffect(() => {
    if (!shown) return
    let alive = true
    import('qrcode')
      .then((qr) => qr.toDataURL(text, { margin: 2, width: 264, errorCorrectionLevel: 'M' }))
      .then(
        (data) => alive && setSrc(data),
        () => alive && setSrc(null),
      )
    return () => {
      alive = false
    }
  }, [shown, text])

  if (!shown) {
    return (
      <Btn variant="outline" onClick={() => setShown(true)}>
        <QrCode className="size-4" aria-hidden /> Show QR for phone
      </Btn>
    )
  }
  return (
    <div className="flex flex-col gap-3 border-2 border-foreground p-3">
      <Segmented
        label="QR code contents"
        value={kind}
        onChange={setKind}
        options={[
          { value: 'larix', label: 'Larix' },
          { value: 'url', label: 'Plain URL' },
        ]}
      />
      <div className="flex flex-wrap items-start gap-4">
        {src ? (
          <img src={src} alt={kind === 'larix' ? 'QR code that adds this channel to Larix Broadcaster' : 'QR code of the RTMP URL'} className="size-44 bg-white [image-rendering:pixelated]" />
        ) : (
          <div className="size-44 animate-pulse bg-foreground/10" />
        )}
        <p className="min-w-40 flex-1 text-sm opacity-80">
          {kind === 'larix'
            ? 'Scan with the phone camera: Larix Broadcaster opens and adds this connection. Then tap the record button to go live.'
            : 'For other apps: scan, then paste the copied URL into the app’s RTMP connection.'}{' '}
          <strong>Contains your stream key.</strong> Don’t show it on stream.
        </p>
      </div>
      <Btn variant="ghost" onClick={() => setShown(false)}>
        Hide QR
      </Btn>
    </div>
  )
}

function Block({ n, title, note, children }: { n: string; title: string; note: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-3">
      <div className="flex items-baseline gap-3">
        <span className="font-mono text-xs text-primary-ink">{n}</span>
        <h3 className="display text-4xl">{title}</h3>
      </div>
      <p className="text-sm opacity-70">{note}</p>
      {children}
    </section>
  )
}

/* ======================================================================= scoreboard */

const CLOCK_PRESETS: Record<Channel['sport'], string[]> = {
  football: ['1H', 'HT', '2H', 'ET', 'PENS', 'FT'],
  cricket: ['1st inn', '2nd inn', 'Break', 'Result'],
  esports: ['Map 1', 'Map 2', 'Map 3', 'Final'],
  other: ['Live', 'Break', 'Final'],
}

function matchLabel(m: MatchLink) {
  return `${m.home_team} vs ${m.away_team} · ${m.round_name} · ${m.tournament_name}`
}

/** Put a fixture on this stream: its teams (and, once confirmed, its result) drive the overlay. */
function MatchPicker({ channel, onPatch }: { channel: Channel; onPatch: (b: ChannelPatch) => Promise<void> }) {
  const [options, setOptions] = useState<MatchLink[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    api.linkableMatches().then(setOptions, () => setOptions([]))
  }, [])
  const linked = channel.match
  const list = options ?? []
  const all = linked && !list.some((m) => m.id === linked.id) ? [linked, ...list] : list

  const choose = async (value: string) => {
    setBusy(true)
    setError('')
    try {
      await onPatch({ match_id: value ? Number(value) : null })
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <Field label="Fixture on this stream">
        <select
          className={inputCls}
          value={linked?.id ?? ''}
          disabled={busy || options === null}
          onChange={(e) => void choose(e.target.value)}
        >
          <option value="">Not linked: type the team names</option>
          {all.map((m) => (
            <option key={m.id} value={m.id}>
              {matchLabel(m)}
            </option>
          ))}
        </select>
      </Field>
      {linked ? (
        <Link
          to={`/tournaments/${linked.tournament_id}?tab=fixtures`}
          className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-widest opacity-70 hover:text-primary-ink hover:opacity-100"
        >
          <ExternalLink className="size-3" aria-hidden /> Open {linked.tournament_name} fixtures
        </Link>
      ) : options && !options.length ? (
        <p className="text-xs opacity-60">No upcoming fixtures you organize or score.</p>
      ) : null}
      {error ? <ErrorBar>{error}</ErrorBar> : null}
    </div>
  )
}

function ScoreboardPanel({ channel, onPatch }: { channel: Channel; onPatch: (b: ChannelPatch) => Promise<void> }) {
  const sb = channel.scoreboard
  const linked = Boolean(channel.match)
  // The linked match's scorer (or its confirmed result) drives the score; the studio can't override it.
  const driven = sb.source !== 'studio'
  const [home, setHome] = useState(sb.home_team)
  const [away, setAway] = useState(sb.away_team)
  const [clock, setClock] = useState(sb.clock)
  const editing = useRef<string | null>(null)

  // keep inputs in sync with server unless the user is typing in them
  useEffect(() => {
    if (editing.current !== 'home') setHome(sb.home_team)
    if (editing.current !== 'away') setAway(sb.away_team)
    if (editing.current !== 'clock') setClock(sb.clock)
  }, [sb.home_team, sb.away_team, sb.clock])

  const bind = (key: 'home' | 'away' | 'clock', value: string, set: (v: string) => void, commit: (v: string) => void) => ({
    value,
    onFocus: () => (editing.current = key),
    onChange: (e: ChangeEvent<HTMLInputElement>) => set(e.target.value),
    onBlur: () => {
      editing.current = null
      commit(value.trim())
    },
    onKeyDown: (e: KeyboardEvent<HTMLInputElement>) => e.key === 'Enter' && (e.target as HTMLInputElement).blur(),
  })

  return (
    <section className="flex flex-col gap-4 border-2 border-foreground p-5">
      <div className="flex items-center justify-between font-mono text-xs uppercase tracking-widest">
        <span>Scoreboard overlay</span>
        <span className="text-primary-ink">Updates viewers instantly</span>
      </div>

      <MatchPicker channel={channel} onPatch={onPatch} />
      {sb.official ? (
        <p className="border-2 border-primary bg-primary/10 px-3 py-2 text-sm">
          Showing the <strong>official result</strong> confirmed for this fixture.
        </p>
      ) : sb.source === 'live' ? (
        <p className="border-2 border-primary bg-primary/10 px-3 py-2 text-sm">
          Showing the <strong>live score</strong> from this fixture's scorer. The score, period and clock follow
          their console.
        </p>
      ) : null}

      {(['home', 'away'] as const).map((side) => {
        const score = side === 'home' ? sb.home_score : sb.away_score
        const key = side === 'home' ? 'home_score' : 'away_score'
        return (
          <div key={side} className="flex flex-col gap-2">
            <input
              aria-label={`${side} team name`}
              maxLength={40}
              readOnly={linked}
              title={linked ? 'Set by the linked fixture' : undefined}
              placeholder={side === 'home' ? 'Home team' : 'Away team'}
              className="display w-full border-b-2 border-foreground bg-transparent py-1 text-3xl outline-none placeholder:opacity-30 focus:border-primary read-only:border-dashed read-only:opacity-80"
              {...bind(side, side === 'home' ? home : away, side === 'home' ? setHome : setAway, (v) => {
                if (!linked) void onPatch(side === 'home' ? { home_team: v } : { away_team: v })
              })}
            />
            <div className="grid grid-cols-[1fr_auto_1fr] items-stretch gap-2">
              <Btn variant="outline" aria-label={`Decrease ${side} score`} disabled={score === 0 || driven} onClick={() => onPatch({ [key]: score - 1 })}>
                <Minus className="size-4" aria-hidden />
              </Btn>
              <span className="display grid min-w-16 place-items-center bg-foreground px-4 text-5xl text-primary-ink" aria-live="polite">
                {score}
              </span>
              <Btn variant="solid" aria-label={`Increase ${side} score`} disabled={driven} onClick={() => onPatch({ [key]: score + 1 })}>
                <Plus className="size-4" aria-hidden />
              </Btn>
            </div>
          </div>
        )
      })}

      {driven ? null : (
        <>
          <Field label="Clock / period">
            <input className={inputCls} maxLength={20} placeholder="63′" {...bind('clock', clock, setClock, (v) => onPatch({ clock_label: v }))} />
          </Field>
          <div className="flex flex-wrap gap-2">
            {CLOCK_PRESETS[channel.sport].map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => onPatch({ clock_label: p })}
                className={cn(
                  'border-2 border-foreground px-2.5 py-1 font-mono text-[10px] font-bold uppercase tracking-widest transition-colors hover:bg-foreground hover:text-background',
                  sb.clock === p && 'bg-primary',
                )}
              >
                {p}
              </button>
            ))}
          </div>
        </>
      )}
      <Toggle label="Show on stream" checked={sb.visible} onChange={(v) => onPatch({ scoreboard_visible: v })} />
      <Btn variant="ghost" disabled={driven} onClick={() => onPatch({ home_score: 0, away_score: 0, clock_label: '' })}>
        Reset score
      </Btn>
    </section>
  )
}

/* ======================================================================= settings */

function SettingsPanel({
  channel,
  onPatch,
  onDelete,
}: {
  channel: Channel
  onPatch: (b: ChannelPatch) => void
  onDelete: () => Promise<void>
}) {
  const [confirm, setConfirm] = useState(false)
  return (
    <section className="flex flex-col gap-4 bg-foreground p-5 text-background">
      <span className="font-mono text-xs uppercase tracking-widest opacity-60">Channel</span>
      <button
        type="button"
        role="switch"
        aria-checked={channel.record}
        onClick={() => onPatch({ record: !channel.record })}
        className="flex items-center justify-between border-2 border-background/30 px-3 py-2.5 font-mono text-xs font-bold uppercase tracking-widest"
      >
        Record for replays
        <span className={cn('px-2 py-0.5', channel.record ? 'bg-primary text-primary-foreground' : 'bg-background/15')}>
          {channel.record ? 'On' : 'Off'}
        </span>
      </button>
      <p className="text-xs opacity-60">Takes effect from the next broadcast. Replays are kept for 7 days.</p>
      <p className="text-xs opacity-60">
        Owned by {channel.owner.name}. Sign in with that account (or an admin) on any device to open this studio.
      </p>
      <AnimatePresence mode="wait" initial={false}>
        {confirm ? (
          <motion.div key="c" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="flex flex-col gap-2">
            <span className="text-sm">Delete this channel? Viewers lose the page; replays stay on disk.</span>
            <div className="flex gap-2">
              <Btn variant="primary" onClick={onDelete}>
                <Trash2 className="size-4" aria-hidden /> Delete
              </Btn>
              <Btn variant="ghost" className="hover:bg-background/10" onClick={() => setConfirm(false)}>
                Cancel
              </Btn>
            </div>
          </motion.div>
        ) : (
          <motion.div key="d" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <Btn variant="ghost" className="w-full justify-start text-primary-ink hover:bg-background/10" onClick={() => setConfirm(true)}>
              <Trash2 className="size-4" aria-hidden /> Delete channel
            </Btn>
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  )
}
