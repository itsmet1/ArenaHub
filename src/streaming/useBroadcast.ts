import { useCallback, useEffect, useRef, useState } from 'react'
import type { Ingest } from '@/lib/api'
import { createStatsSampler, whipPublish, type OutboundStats, type WhipSession } from '@/lib/webrtc'

export type SourceKind = 'camera' | 'screen'
export type Phase = 'idle' | 'preview' | 'connecting' | 'live'

export const PRESETS = {
  '480p': { width: 854, height: 480, fps: 30, bitrate: 1_200_000 },
  '720p': { width: 1280, height: 720, fps: 30, bitrate: 2_500_000 },
  '1080p': { width: 1920, height: 1080, fps: 30, bitrate: 4_500_000 },
} as const
export type PresetKey = keyof typeof PRESETS

function stopTracks(s: MediaStream | null) {
  s?.getTracks().forEach((t) => t.stop())
}

function describe(e: unknown): string {
  const err = e as DOMException
  if (err?.name === 'NotAllowedError') return 'Permission denied. Allow camera / microphone / screen access in the browser.'
  if (err?.name === 'NotFoundError') return 'No camera or microphone found.'
  if (err?.name === 'NotReadableError') return 'The camera is in use by another app.'
  return (err as Error)?.message ?? 'Something went wrong'
}

/**
 * Why this page can't capture a camera / screen at all, or null if it can.
 * Browsers expose capture only to secure pages (https or localhost); on plain http
 * from another device (e.g. a phone opening http://192.168.x.x:3000) it is simply missing.
 */
export function captureBlocker(kind: SourceKind = 'camera'): string | null {
  if (typeof window === 'undefined') return null
  if (!window.isSecureContext) {
    return (
      `This page is on plain http (${window.location.host}), and browsers only allow camera and screen ` +
      'capture on https or localhost. Open the studio over https, or broadcast from a computer / an RTMP app (OBS tab).'
    )
  }
  if (!navigator.mediaDevices?.getUserMedia) return "This browser can't capture a camera."
  if (kind === 'screen' && !navigator.mediaDevices.getDisplayMedia) {
    return "Screen sharing isn't supported on this device. Use the camera instead."
  }
  return null
}

/** Everything needed to broadcast from this browser over WebRTC (WHIP). */
export function useBroadcast(ingest: Ingest | null) {
  const [phase, setPhase] = useState<Phase>('idle')
  const [source, setSource] = useState<SourceKind>('camera')
  const [preset, setPreset] = useState<PresetKey>('720p')
  const [cameras, setCameras] = useState<MediaDeviceInfo[]>([])
  const [mics, setMics] = useState<MediaDeviceInfo[]>([])
  const [cameraId, setCameraId] = useState<string>('')
  const [micId, setMicId] = useState<string>('')
  const [micMuted, setMicMuted] = useState(false)
  const [stream, setStream] = useState<MediaStream | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [stats, setStats] = useState<OutboundStats | null>(null)
  const [liveSince, setLiveSince] = useState<number | null>(null)

  const streamRef = useRef<MediaStream | null>(null)
  const sessionRef = useRef<WhipSession | null>(null)
  const phaseRef = useRef<Phase>('idle')
  phaseRef.current = phase

  const refreshDevices = useCallback(async () => {
    try {
      const all = await navigator.mediaDevices.enumerateDevices()
      setCameras(all.filter((d) => d.kind === 'videoinput'))
      setMics(all.filter((d) => d.kind === 'audioinput'))
    } catch {
      /* ignore */
    }
  }, [])

  /** Capture a new stream for the given source; does not touch the current one. */
  const capture = useCallback(
    async (kind: SourceKind, p: PresetKey, cam: string, mic: string): Promise<MediaStream> => {
      const q = PRESETS[p]
      const audio: MediaTrackConstraints = {
        deviceId: mic ? { exact: mic } : undefined,
        echoCancellation: true,
        noiseSuppression: true,
      }
      if (kind === 'camera') {
        return navigator.mediaDevices.getUserMedia({
          video: {
            deviceId: cam ? { exact: cam } : undefined,
            width: { ideal: q.width },
            height: { ideal: q.height },
            frameRate: { ideal: q.fps },
          },
          audio,
        })
      }
      const screen = await navigator.mediaDevices.getDisplayMedia({
        video: { width: { ideal: q.width }, height: { ideal: q.height }, frameRate: { ideal: q.fps } },
        audio: false,
      })
      try {
        const micStream = await navigator.mediaDevices.getUserMedia({ audio })
        micStream.getAudioTracks().forEach((t) => screen.addTrack(t))
      } catch {
        /* screen without commentary is fine */
      }
      return screen
    },
    [],
  )

  const adopt = useCallback(
    async (next: MediaStream) => {
      const prev = streamRef.current
      next.getAudioTracks().forEach((t) => (t.enabled = !micMuted))
      const session = sessionRef.current
      if (session) {
        // Hot-swap on the live connection: viewers never see a disconnect.
        await session.replaceTrack('video', next.getVideoTracks()[0] ?? null)
        await session.replaceTrack('audio', next.getAudioTracks()[0] ?? null)
      }
      streamRef.current = next
      setStream(next)
      stopTracks(prev)
    },
    [micMuted],
  )

  const switchTo = useCallback(
    async (kind: SourceKind, opts: { preset?: PresetKey; cameraId?: string; micId?: string } = {}) => {
      const blocked = captureBlocker(kind)
      if (blocked) {
        setError(blocked)
        return
      }
      setError(null)
      const p = opts.preset ?? preset
      const cam = opts.cameraId ?? cameraId
      const mic = opts.micId ?? micId
      try {
        const next = await capture(kind, p, cam, mic)
        const vt = next.getVideoTracks()[0]
        if (kind === 'screen' && vt) {
          // "Stop sharing" in the browser bar → fall back to the camera.
          vt.addEventListener('ended', () => {
            if (streamRef.current === next) void switchToRef.current('camera')
          })
        }
        await adopt(next)
        setSource(kind)
        setPreset(p)
        setCameraId(cam)
        setMicId(mic)
        if (phaseRef.current === 'idle') setPhase('preview')
        void refreshDevices()
      } catch (e) {
        setError(describe(e))
      }
    },
    [adopt, cameraId, capture, micId, preset, refreshDevices],
  )
  const switchToRef = useRef(switchTo)
  switchToRef.current = switchTo

  const goLive = useCallback(async () => {
    if (!ingest || !streamRef.current) return
    setError(null)
    setPhase('connecting')
    try {
      const session = await whipPublish(
        ingest.whip_url,
        { username: ingest.whip_username, password: ingest.whip_password },
        streamRef.current,
        PRESETS[preset].bitrate,
      )
      sessionRef.current = session
      session.pc.addEventListener('connectionstatechange', () => {
        const st = session.pc.connectionState
        if (st === 'connected') {
          setPhase('live')
          setLiveSince((s) => s ?? Date.now())
        }
        if ((st === 'failed' || st === 'disconnected') && sessionRef.current === session) {
          session.stop()
          sessionRef.current = null
          setPhase('preview')
          setLiveSince(null)
          setError('Connection to the media server was lost. Press Go live to reconnect.')
        }
      })
    } catch (e) {
      setPhase('preview')
      setError(describe(e))
    }
  }, [ingest, preset])

  const endLive = useCallback(() => {
    sessionRef.current?.stop()
    sessionRef.current = null
    setPhase(streamRef.current ? 'preview' : 'idle')
    setLiveSince(null)
    setStats(null)
  }, [])

  const changePreset = useCallback(
    async (p: PresetKey) => {
      setPreset(p)
      const q = PRESETS[p]
      const vt = streamRef.current?.getVideoTracks()[0]
      try {
        await vt?.applyConstraints({ width: { ideal: q.width }, height: { ideal: q.height }, frameRate: { ideal: q.fps } })
        await sessionRef.current?.setVideoBitrate(q.bitrate)
      } catch {
        /* camera can't do it: keep current */
      }
    },
    [],
  )

  const toggleMic = useCallback(() => {
    setMicMuted((m) => {
      streamRef.current?.getAudioTracks().forEach((t) => (t.enabled = m))
      return !m
    })
  }, [])

  // Outbound stats while live.
  useEffect(() => {
    if (phase !== 'live' || !sessionRef.current) return
    const sample = createStatsSampler(sessionRef.current.pc)
    const t = setInterval(() => sample().then(setStats).catch(() => {}), 1000)
    return () => clearInterval(t)
  }, [phase])

  // Warn before closing the tab mid-broadcast.
  useEffect(() => {
    if (phase !== 'live') return
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault()
      e.returnValue = ''
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [phase])

  // Full teardown on unmount.
  useEffect(
    () => () => {
      sessionRef.current?.stop()
      stopTracks(streamRef.current)
    },
    [],
  )

  return {
    /** Set when this page can't capture anything (e.g. plain http on a phone). */
    blocked: captureBlocker('camera'),
    canShareScreen: captureBlocker('screen') === null,
    phase,
    source,
    preset,
    cameras,
    mics,
    cameraId,
    micId,
    micMuted,
    stream,
    error,
    stats,
    liveSince,
    hasAudio: Boolean(stream?.getAudioTracks().length),
    switchTo,
    goLive,
    endLive,
    changePreset,
    toggleMic,
  }
}
