// Typed client for the ArenaHub API. In dev, Vite proxies /api to the FastAPI server.
const BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? ''

export type Sport = 'football' | 'cricket' | 'esports' | 'other'

export type Role = 'admin' | 'organizer' | 'captain' | 'scorer' | 'viewer'

export type User = { id: number; name: string; email: string; role: Role; is_active: boolean }

export type UserBrief = { id: number; name: string }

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
  owner: UserBrief
  /** The signed-in user may open the studio (owner or admin). */
  can_manage: boolean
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

/* ---------------------------------------------------------------- login token */

const TOKEN_KEY = 'arenahub.token'
let memoryToken: string | null = null

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY) ?? memoryToken
  } catch {
    return memoryToken
  }
}

export function setToken(token: string | null) {
  memoryToken = token
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token)
    else localStorage.removeItem(TOKEN_KEY)
  } catch {
    /* storage blocked: stay signed in for this tab only */
  }
}

/** Called when the server rejects our token (expired / account disabled). */
let onUnauthorized: () => void = () => {}
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn
}

async function req<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (init.body) headers.set('Content-Type', 'application/json')
  const token = getToken()
  if (token) headers.set('Authorization', `Bearer ${token}`)
  let res: Response
  try {
    res = await fetch(`${BASE}/api/v1${path}`, { ...init, headers })
  } catch {
    throw new ApiError(0, 'Cannot reach the ArenaHub API. Is the backend running?')
  }
  if (!res.ok) {
    if (res.status === 401 && token) onUnauthorized()
    let msg = res.statusText
    try {
      const body = await res.json()
      msg =
        typeof body.detail === 'string'
          ? body.detail
          : Array.isArray(body.detail)
            ? body.detail
                .map((d: { loc?: string[]; msg: string }) => `${d.loc?.slice(1).join('.') || 'field'}: ${d.msg}`)
                .join('; ')
            : JSON.stringify(body.detail)
    } catch {
      /* not json */
    }
    throw new ApiError(res.status, msg)
  }
  return (res.status === 204 ? undefined : await res.json()) as T
}

export type RegisterInput = { name: string; email: string; password: string; role: 'viewer' | 'captain' }
type TokenOut = { access_token: string; user: User }

export const api = {
  // auth
  login: (email: string, password: string) =>
    req<TokenOut>('/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
  register: (body: RegisterInput) => req<TokenOut>('/auth/register', { method: 'POST', body: JSON.stringify(body) }),
  me: () => req<User>('/auth/me'),

  // streaming
  listChannels: (opts: { mine?: boolean } = {}) =>
    req<{ items: Channel[] }>(`/channels${opts.mine ? '?mine=true' : ''}`).then((r) => r.items),
  getChannel: (slug: string) => req<Channel>(`/channels/${slug}`),
  createChannel: (body: ChannelInput) =>
    req<{ channel: Channel; ingest: Ingest }>('/channels', { method: 'POST', body: JSON.stringify(body) }),
  updateChannel: (slug: string, body: ChannelPatch) =>
    req<Channel>(`/channels/${slug}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteChannel: (slug: string) => req<void>(`/channels/${slug}`, { method: 'DELETE' }),
  getIngest: (slug: string) => req<Ingest>(`/channels/${slug}/ingest`),
  rotateKey: (slug: string) => req<Ingest>(`/channels/${slug}/rotate-key`, { method: 'POST' }),
  recordings: (slug: string) => req<Recording[]>(`/channels/${slug}/recordings`),
}

/** Roles that may create and run broadcast channels (admin can do everything). */
export const canBroadcast = (u: User | null) => !!u && ['admin', 'organizer', 'scorer'].includes(u.role)

export const ROLE_LABEL: Record<Role, string> = {
  admin: 'Admin',
  organizer: 'Organizer',
  captain: 'Team Captain',
  scorer: 'Scorer',
  viewer: 'Viewer',
}
