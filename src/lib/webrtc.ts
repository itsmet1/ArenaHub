// Minimal WHIP (publish) and WHEP (play) clients for MediaMTX.
// Both use non-trickle ICE: gather candidates first, then exchange one offer/answer.

const ICE_GATHER_TIMEOUT = 2500
const SIGNALLING_TIMEOUT = 10_000

function waitForIce(pc: RTCPeerConnection): Promise<void> {
  if (pc.iceGatheringState === 'complete') return Promise.resolve()
  return new Promise((resolve) => {
    const done = () => {
      pc.removeEventListener('icegatheringstatechange', check)
      clearTimeout(timer)
      resolve()
    }
    const check = () => pc.iceGatheringState === 'complete' && done()
    const timer = setTimeout(done, ICE_GATHER_TIMEOUT)
    pc.addEventListener('icegatheringstatechange', check)
  })
}

/**
 * Where the session lives (for ending it). MediaMTX answers with a root-relative Location such as
 * `/live/x/whep/<id>`; when it is reached through a path prefix (`/media/webrtc/live/x/whep` via the
 * app's proxy) the prefix must be kept, or the DELETE would hit the app instead of MediaMTX.
 */
export function sessionUrl(location: string, endpoint: string): string {
  const base = new URL(endpoint, globalThis.location?.href)
  const resolved = new URL(location, base)
  if (location.startsWith('/')) {
    const parent = location.slice(0, location.lastIndexOf('/'))
    if (parent && base.pathname !== parent && base.pathname.endsWith(parent)) {
      resolved.pathname = base.pathname.slice(0, -parent.length) + location
    }
  }
  return resolved.toString()
}

async function exchange(pc: RTCPeerConnection, url: string, headers: Record<string, string> = {}) {
  const offer = await pc.createOffer()
  await pc.setLocalDescription(offer)
  await waitForIce(pc)
  // An unreachable media server (wrong address, server not running) would otherwise leave the
  // request, and the page, waiting forever.
  let res: Response
  try {
    res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/sdp', ...headers },
      body: pc.localDescription!.sdp,
      signal: AbortSignal.timeout(SIGNALLING_TIMEOUT),
    })
  } catch {
    const host = new URL(url, globalThis.location?.href).host
    throw new Error(`Can't reach the media server (${host}). Check that MediaMTX is running and reachable from this device.`)
  }
  if (!res.ok) {
    const err = new Error(
      res.status === 401 ? 'Stream key rejected' : res.status === 404 ? 'Stream is not live' : `Media server error ${res.status}`,
    )
    ;(err as Error & { status?: number }).status = res.status
    throw err
  }
  const answer = await res.text()
  await pc.setRemoteDescription({ type: 'answer', sdp: answer })
  const loc = res.headers.get('Location')
  return loc ? sessionUrl(loc, url) : null
}

/**
 * End a WHIP/WHEP session, then close the peer connection. Closing first would make the server
 * drop the session on its own and answer the DELETE with 404, so wait for the reply (max 1 s).
 */
function endSession(pc: RTCPeerConnection, sessionUrl: string | null, headers: Record<string, string> = {}) {
  if (!sessionUrl) return pc.close()
  const timeout = new Promise((resolve) => setTimeout(resolve, 1000))
  const del = fetch(sessionUrl, { method: 'DELETE', headers }).catch(() => {})
  void Promise.race([del, timeout]).then(() => pc.close())
}

/* ------------------------------------------------------------------ WHEP (viewer) */

export type WhepSession = { pc: RTCPeerConnection; stream: MediaStream; close: () => void }

export async function whepPlay(url: string, onTrack: (stream: MediaStream) => void): Promise<WhepSession> {
  const pc = new RTCPeerConnection()
  const stream = new MediaStream()
  pc.addTransceiver('video', { direction: 'recvonly' })
  pc.addTransceiver('audio', { direction: 'recvonly' })
  pc.ontrack = (e) => {
    stream.addTrack(e.track)
    onTrack(stream)
  }
  try {
    const session = await exchange(pc, url)
    return {
      pc,
      stream,
      close: () => endSession(pc, session),
    }
  } catch (e) {
    pc.close()
    throw e
  }
}

/* ------------------------------------------------------------------ WHIP (broadcaster) */

export type WhipSession = {
  pc: RTCPeerConnection
  /** Swap camera <-> screen (or change mic) without dropping the broadcast. */
  replaceTrack: (kind: 'audio' | 'video', track: MediaStreamTrack | null) => Promise<void>
  setVideoBitrate: (bps: number) => Promise<void>
  stop: () => void
}

function preferCodec(tr: RTCRtpTransceiver, kind: 'audio' | 'video', mime: string) {
  // H.264 keeps the stream playable everywhere (incl. Safari HLS + recordings); Opus is WebRTC-native.
  const caps = RTCRtpReceiver.getCapabilities?.(kind)
  if (!caps || !tr.setCodecPreferences) return
  const preferred = caps.codecs.filter((c) => c.mimeType.toLowerCase() === mime)
  if (!preferred.length) return
  const rest = caps.codecs.filter((c) => c.mimeType.toLowerCase() !== mime)
  try {
    tr.setCodecPreferences([...preferred, ...rest])
  } catch {
    /* browser refused: keep defaults */
  }
}

export async function whipPublish(
  url: string,
  creds: { username: string; password: string },
  stream: MediaStream,
  videoBitrate: number,
): Promise<WhipSession> {
  const pc = new RTCPeerConnection()
  const auth = { Authorization: 'Basic ' + btoa(`${creds.username}:${creds.password}`) }

  const video = stream.getVideoTracks()[0] ?? null
  const audio = stream.getAudioTracks()[0] ?? null

  // Always negotiate both kinds so tracks can be added/replaced later without renegotiation.
  const vt = pc.addTransceiver(video ?? 'video', {
    direction: 'sendonly',
    streams: [stream],
    sendEncodings: [{ maxBitrate: videoBitrate }],
  })
  const at = pc.addTransceiver(audio ?? 'audio', { direction: 'sendonly', streams: [stream] })
  preferCodec(vt, 'video', 'video/h264')
  preferCodec(at, 'audio', 'audio/opus')

  let session: string | null
  try {
    session = await exchange(pc, url, auth)
  } catch (e) {
    pc.close()
    throw e
  }

  return {
    pc,
    replaceTrack: async (kind, track) => {
      const sender = (kind === 'video' ? vt : at).sender
      await sender.replaceTrack(track)
    },
    setVideoBitrate: async (bps) => {
      const p = vt.sender.getParameters()
      if (!p.encodings?.length) return
      p.encodings[0].maxBitrate = bps
      await vt.sender.setParameters(p)
    },
    stop: () => endSession(pc, session, auth),
  }
}

/* ------------------------------------------------------------------ stats */

export type OutboundStats = { kbps: number; fps: number; width: number; height: number }

export function createStatsSampler(pc: RTCPeerConnection) {
  let lastBytes = 0
  let lastTs = 0
  return async (): Promise<OutboundStats | null> => {
    const report = await pc.getStats()
    let out: OutboundStats | null = null
    report.forEach((s) => {
      if (s.type === 'outbound-rtp' && s.kind === 'video') {
        const bytes = s.bytesSent as number
        const ts = s.timestamp as number
        const kbps = lastTs ? Math.max(0, ((bytes - lastBytes) * 8) / (ts - lastTs)) : 0
        lastBytes = bytes
        lastTs = ts
        out = {
          kbps: Math.round(kbps),
          fps: Math.round((s.framesPerSecond as number) ?? 0),
          width: (s.frameWidth as number) ?? 0,
          height: (s.frameHeight as number) ?? 0,
        }
      }
    })
    return out
  }
}
