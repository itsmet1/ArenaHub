// Typed client for the ArenaHub API. In dev, Vite proxies /api to the FastAPI server.
const BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? ''

export type Sport = 'football' | 'cricket' | 'esports' | 'other'

export type Scoreboard = {
  visible: boolean
  home_team: string
  away_team: string
  home_score: number
  away_score: number
  clock: string
}

export type LiveStatus = {
  media_server: 'ok' | 'unreachable'
  live: boolean
  since: string | null
  viewers: number
  recording: boolean
  video_codec: string | null
  audio_codec: string | null
  webrtc_audio_ok: boolean
}

export type Channel = {
  slug: string
  title: string
  sport: Sport
  description: string
  record: boolean
  created_at: string
  last_live_at: string | null
  scoreboard: Scoreboard
  playback: { whep: string; hls: string }
  status: LiveStatus
}

export type Ingest = {
  stream_key: string
  rtmp_server: string
  rtmp_stream_key: string
  srt_url: string
  whip_url: string
  whip_username: string
  whip_password: string
}

export type Recording = { start: string; duration: number; url: string }

export type ChannelInput = {
  title: string
  sport: Sport
  description?: string
  home_team?: string
  away_team?: string
  record?: boolean
}

export type ChannelPatch = Partial<{
  title: string
  sport: Sport
  description: string
  home_team: string
  away_team: string
  home_score: number
  away_score: number
  clock_label: string
  scoreboard_visible: boolean
  record: boolean
}>

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message)
  }
}

async function req<T>(path: string, init: RequestInit & { token?: string } = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (init.body) headers.set('Content-Type', 'application/json')
  if (init.token) headers.set('X-Manage-Token', init.token)
  let res: Response
  try {
    res = await fetch(`${BASE}/api/v1${path}`, { ...init, headers })
  } catch {
    throw new ApiError(0, 'Cannot reach the ArenaHub API. Is the backend running?')
  }
  if (!res.ok) {
    let msg = res.statusText
    try {
      const body = await res.json()
      msg = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
    } catch {
      /* not json */
    }
    throw new ApiError(res.status, msg)
  }
  return (res.status === 204 ? undefined : await res.json()) as T
}

export const api = {
  listChannels: () => req<{ items: Channel[] }>('/channels').then((r) => r.items),
  getChannel: (slug: string) => req<Channel>(`/channels/${slug}`),
  createChannel: (body: ChannelInput) =>
    req<{ channel: Channel; manage_token: string; ingest: Ingest }>('/channels', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  updateChannel: (slug: string, token: string, body: ChannelPatch) =>
    req<Channel>(`/channels/${slug}`, { method: 'PATCH', body: JSON.stringify(body), token }),
  deleteChannel: (slug: string, token: string) => req<void>(`/channels/${slug}`, { method: 'DELETE', token }),
  getIngest: (slug: string, token: string) => req<Ingest>(`/channels/${slug}/ingest`, { token }),
  rotateKey: (slug: string, token: string) => req<Ingest>(`/channels/${slug}/rotate-key`, { method: 'POST', token }),
  recordings: (slug: string) => req<Recording[]>(`/channels/${slug}/recordings`),
}
