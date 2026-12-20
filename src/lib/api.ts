// Typed client for the ArenaHub API. In dev, Vite proxies /api to the FastAPI server.
const BASE = (import.meta.env?.VITE_API_URL as string | undefined) ?? ''

export type Sport = 'football' | 'cricket' | 'esports' | 'other'

export type Role = 'admin' | 'organizer' | 'captain' | 'player' | 'scorer' | 'viewer'

export type User = { id: number; name: string; username: string; email: string; role: Role; is_active: boolean }

export type UserBrief = { id: number; name: string; username: string }

export type ScorerOption = { id: number; name: string; role: Role }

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
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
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

export type RegisterInput = { name: string; username: string; email: string; password: string; role: 'viewer' | 'player' | 'captain' }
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
  player: 'Player',
  scorer: 'Scorer',
  viewer: 'Viewer',
}

/* ================================================================ tournaments */

export type TournamentStatus = 'draft' | 'registration_open' | 'registration_closed' | 'in_progress' | 'completed'
export type TeamStatus = 'pending' | 'approved' | 'rejected' | 'changes_requested'
export type Format = 'knockout' | 'league'
export type Category = 'sports' | 'esports'
export type OrganizationStatus = 'active' | 'suspended'
export type OrganizationMemberRole = 'admin' | 'manager' | 'staff'
export type OrganizationMemberStatus = 'active' | 'invited' | 'suspended'

export type Organization = {
  id: number
  name: string
  slug: string
  description: string | null
  logo_url: string | null
  owner_user_id: number
  status: OrganizationStatus
  created_at: string
}

export type OrganizationBrief = Pick<Organization, 'id' | 'name' | 'slug'>

export type OrganizationMember = {
  id: number
  user_id: number
  name: string
  username: string
  email: string
  role: OrganizationMemberRole
  status: OrganizationMemberStatus
  joined_at: string | null
}

export type Tournament = {
  id: number
  name: string
  sport: string
  category: Category
  format: Format
  status: TournamentStatus
  start_date: string | null
  end_date: string | null
  venue: string | null
  max_teams: number
  min_squad: number
  max_squad: number
  rules: string | null
  points_win: number
  points_draw: number
  points_loss: number
  organizer: UserBrief
  owner_user: UserBrief | null
  owner_organization: OrganizationBrief | null
  champion_team_id: number | null
  approved_teams: number
  pending_teams: number
  created_at: string
}

export type TournamentInput = {
  name: string
  sport: string
  category: Category
  format: Format
  start_date: string | null
  end_date: string | null
  venue: string | null
  max_teams: number
  min_squad: number
  max_squad: number
  rules: string | null
  points_win: number
  points_draw: number
  points_loss: number
  owner_organization_id?: number
}

export type Player = { id: number; name: string; username: string | null; jersey_number: number | null; position: string | null; member_status: 'pending' | 'accepted' | 'declined' }
export type PlayerInput = { username?: string | null; name?: string | null; jersey_number: number | null; position: string | null }

export type Team = {
  id: number
  tournament_id: number | null
  source_team_id: number | null
  name: string
  status: TeamStatus
  review_note: string | null
  captain: UserBrief
  players: Player[]
  created_at: string
}

export type TeamBrief = { id: number; name: string }

export type Match = {
  id: number
  tournament_id: number
  round: number
  round_name: string
  position: number
  home_team: TeamBrief | null
  away_team: TeamBrief | null
  home_score: number | null
  away_score: number | null
  winner_team_id: number | null
  status: 'scheduled' | 'completed'
  is_bye: boolean
  scheduled_at: string | null
  venue: string | null
  scorer: UserBrief | null
  next_match_id: number | null
}

export type AssignedMatch = Match & { tournament_name: string }

export type StandingRow = {
  team_id: number
  team_name: string
  played: number
  won: number
  drawn: number
  lost: number
  goals_for: number
  goals_against: number
  goal_difference: number
  points: number
}

export type StatLeader = { team_name: string; value: number }

export type Standings = {
  table: StandingRow[]
  most_wins: StatLeader | null
  best_attack: StatLeader | null
  best_defence: StatLeader | null
  matches_played: number
  matches_total: number
}

export type Notification = {
  id: number
  type: string
  message: string
  link: string | null
  is_read: boolean
  created_at: string
}

const AI_CONTEXT_CATEGORIES = [
  'public_tournaments',
  'owned_tournaments',
  'registration_management',
  'assigned_scorer_matches',
  'organization_profiles',
] as const

export type AIContextCategory = (typeof AI_CONTEXT_CATEGORIES)[number]

export type AIContextSelection = {
  categories?: AIContextCategory[]
  public_tournament_ids?: number[]
  owned_tournament_ids?: number[]
  registration_tournament_ids?: number[]
  assigned_match_ids?: number[]
  organization_ids?: number[]
}

export type AIChatRequest = {
  message: string
  context?: AIContextSelection
}

export type AIChatResponse = {
  reply: string
  provider: string
  model: string
}

const AI_CONTEXT_ID_FIELDS = [
  ['public_tournament_ids', 'public_tournaments'],
  ['owned_tournament_ids', 'owned_tournaments'],
  ['registration_tournament_ids', 'registration_management'],
  ['assigned_match_ids', 'assigned_scorer_matches'],
  ['organization_ids', 'organization_profiles'],
] as const satisfies readonly (readonly [keyof AIContextSelection, AIContextCategory])[]

function assertOnlyKeys(value: object, allowed: readonly string[], label: string) {
  if (Object.keys(value).some((key) => !allowed.includes(key))) {
    throw new TypeError(`${label} contains an unsupported field`)
  }
}

function validateAIChatRequest(request: AIChatRequest) {
  if (!request || typeof request !== 'object' || Array.isArray(request)) {
    throw new TypeError('AI chat request must be an object')
  }
  assertOnlyKeys(request, ['message', 'context'], 'AI chat request')

  if (typeof request.message !== 'string' || !request.message.trim()) {
    throw new TypeError('AI chat message must not be blank')
  }
  if (Array.from(request.message).length > 4000) {
    throw new RangeError('AI chat message exceeds 4000 characters')
  }
  if (request.context === undefined) return
  if (!request.context || typeof request.context !== 'object' || Array.isArray(request.context)) {
    throw new TypeError('AI context selection must be an object')
  }

  const selection = request.context
  assertOnlyKeys(
    selection,
    [
      'categories',
      'public_tournament_ids',
      'owned_tournament_ids',
      'registration_tournament_ids',
      'assigned_match_ids',
      'organization_ids',
    ],
    'AI context selection',
  )

  const categories = selection.categories === undefined ? [] : selection.categories
  if (!Array.isArray(categories) || categories.length > 5) {
    throw new RangeError('AI context supports at most five categories')
  }
  const knownCategories = new Set<string>(AI_CONTEXT_CATEGORIES)
  if (
    Array.from(categories).some((category) => !knownCategories.has(category)) ||
    new Set(categories).size !== categories.length
  ) {
    throw new TypeError('AI context categories must be valid and unique')
  }

  let totalIds = 0
  for (const [field, category] of AI_CONTEXT_ID_FIELDS) {
    const ids = selection[field] === undefined ? [] : selection[field]
    if (!Array.isArray(ids) || ids.length > 4) {
      throw new RangeError('AI context supports at most four IDs per selector')
    }
    if (
      Array.from(ids).some((id) => !Number.isInteger(id) || id < 1) ||
      new Set(ids).size !== ids.length
    ) {
      throw new TypeError('AI context IDs must be positive, unique integers')
    }
    if (ids.length > 0 && !categories.includes(category)) {
      throw new TypeError('AI context IDs require their matching category')
    }
    totalIds += ids.length
  }
  if (totalIds > 20) {
    throw new RangeError('AI context supports at most twenty IDs total')
  }
}

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  body: body === undefined ? undefined : JSON.stringify(body),
})

export const tournamentsApi = {
  list: (f: { status?: TournamentStatus | ''; category?: Category | ''; mine?: boolean } = {}) => {
    const q = new URLSearchParams()
    if (f.status) q.set('status', f.status)
    if (f.category) q.set('category', f.category)
    if (f.mine) q.set('mine', 'true')
    const qs = q.toString()
    return req<Tournament[]>(`/tournaments${qs ? `?${qs}` : ''}`)
  },
  get: (id: number | string) => req<Tournament>(`/tournaments/${id}`),
  create: (body: TournamentInput) => req<Tournament>('/tournaments', json('POST', body)),
  setStatus: (id: number, status: TournamentStatus) => req<Tournament>(`/tournaments/${id}/status`, json('PATCH', { status })),
  remove: (id: number) => req<void>(`/tournaments/${id}`, json('DELETE')),
  teams: (id: number | string) => req<Team[]>(`/tournaments/${id}/teams`),
  matches: (id: number | string) => req<Match[]>(`/tournaments/${id}/matches`),
  scorers: (id: number | string) => req<ScorerOption[]>(`/tournaments/${id}/scorers`),
  standings: (id: number | string) => req<Standings>(`/tournaments/${id}/standings`),
  generateFixtures: (id: number, opts: { shuffle: boolean; double_round_robin: boolean }) =>
    req<Match[]>(`/tournaments/${id}/fixtures`, json('POST', opts)),
  resetFixtures: (id: number) => req<void>(`/tournaments/${id}/fixtures`, json('DELETE')),
  registerTeam: (id: number, body: { team_id: number } | { name: string; players: PlayerInput[] }) =>
    req<Team>(`/tournaments/${id}/teams`, json('POST', body)),
}

export const organizationsApi = {
  list: () => req<Organization[]>('/organizations'),
  members: (id: number) => req<OrganizationMember[]>(`/organizations/${id}/members`),
}

export const teamsApi = {
  mine: () => req<Team[]>('/teams/mine'),
  memberships: () => req<Team[]>('/teams/memberships'),
  create: (body: { name: string; players: PlayerInput[] }) => req<Team>('/teams', json('POST', body)),
  get: (id: number | string) => req<Team>(`/teams/${id}`),
  update: (id: number | string, body: { name: string; players: PlayerInput[] }) => req<Team>(`/teams/${id}`, json('PUT', body)),
  acceptInvitation: (playerId: number) => req<Team>(`/teams/invitations/${playerId}/accept`, json('POST')),
  declineInvitation: (playerId: number) => req<{ ok: boolean; team_name: string }>(`/teams/invitations/${playerId}/decline`, json('POST')),
  review: (id: number, decision: 'approved' | 'rejected' | 'changes_requested', note: string | null) =>
    req<Team>(`/teams/${id}/review`, json('POST', { decision, note })),
  withdraw: (id: number) => req<void>(`/teams/${id}`, json('DELETE')),
}

export const matchesApi = {
  assigned: () => req<AssignedMatch[]>('/matches/assigned'),
  playerSchedule: () => req<AssignedMatch[]>('/matches/player-schedule'),
  update: (id: number, body: { scheduled_at?: string | null; venue?: string | null; scorer_id?: number | null }) =>
    req<Match>(`/matches/${id}`, json('PATCH', body)),
  result: (id: number, body: { home_score: number; away_score: number; winner_team_id?: number | null }) =>
    req<Match>(`/matches/${id}/result`, json('POST', body)),
}

export const usersApi = {
  list: (role?: Role) => req<User[]>(`/users${role ? `?role=${role}` : ''}`),
  lookup: (username: string) => req<UserBrief[]>(`/users/lookup?username=${encodeURIComponent(username)}`),
  setRole: (id: number, role: Role) => req<User>(`/users/${id}/role`, json('PATCH', { role })),
  setActive: (id: number, active: boolean) => req<User>(`/users/${id}/active?active=${active}`, json('PATCH')),
}

export const notificationsApi = {
  list: () => req<Notification[]>('/notifications'),
  unreadCount: () => req<{ count: number }>('/notifications/unread-count').then((r) => r.count),
  read: (id: number) => req<Notification>(`/notifications/${id}/read`, json('POST')),
  readAll: () => req<{ ok: boolean }>('/notifications/read-all', json('POST')),
}

export const aiApi = {
  chat: async (request: AIChatRequest): Promise<AIChatResponse> => {
    validateAIChatRequest(request)
    return req<AIChatResponse>('/ai/chat', json('POST', request))
  },
}

/* ---------------------------------------------------------------- permissions (UX only; server enforces) */

export const can = {
  organize: (u: User | null) => !!u && (u.role === 'organizer' || u.role === 'admin'),
  captain: (u: User | null) => !!u && (u.role === 'captain' || u.role === 'admin'),
  player: (u: User | null) => !!u && (u.role === 'player' || u.role === 'admin'),
  score: (u: User | null) => !!u && u.role === 'scorer',
  admin: (u: User | null) => !!u && u.role === 'admin',
}

export const STATUS_LABEL: Record<TournamentStatus | TeamStatus | Match['status'], string> = {
  draft: 'Draft',
  registration_open: 'Registration open',
  registration_closed: 'Registration closed',
  in_progress: 'In progress',
  completed: 'Completed',
  pending: 'Pending review',
  approved: 'Approved',
  rejected: 'Rejected',
  changes_requested: 'Changes requested',
  scheduled: 'Scheduled',
}

export const sportLabel = (s: string) => s.replace(/\b\w/g, (c) => c.toUpperCase())
