// Typed client for the ArenaHub API. In dev, Vite proxies /api to the FastAPI server.
export const BASE = (import.meta.env.VITE_API_URL as string | undefined) ?? ''

export type Sport = 'football' | 'cricket' | 'esports' | 'other'

export type Role = 'admin' | 'organizer' | 'captain' | 'player' | 'scorer' | 'viewer'

export type User = { id: number; name: string; username: string; email: string; role: Role; is_active: boolean }

export type UserBrief = { id: number; name: string; username: string }

export type Scoreboard = {
  visible: boolean
  home_team: string
  away_team: string
  home_score: number
  away_score: number
  clock: string
  /** The score is the linked fixture's confirmed result (not typed in the studio). */
  official: boolean
  /** studio: typed in the studio · live: the linked match's scorer · official: the confirmed result */
  source: 'studio' | 'live' | 'official'
  /** Live matches: the period, and a clock snapshot that runs on locally (null: no clock). */
  period: string | null
  clock_seconds: number | null
  clock_running: boolean
  /** Cricket only: wickets next to the runs, and one line about the match ("need 5 from 9 balls", the result). */
  home_wickets: number | null
  away_wickets: number | null
  note: string | null
}

/** The fixture a stream shows. */
export type MatchLink = {
  id: number
  tournament_id: number
  tournament_name: string
  round_name: string
  home_team: string
  away_team: string
  status: Match['status']
  scheduled_at: string | null
  home_score: number | null
  away_score: number | null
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
  match: MatchLink | null
  playback: { whep: string; hls: string }
  status: LiveStatus
  /** Set by "Stop stream": encoders are refused until the owner allows streaming again. */
  stopped_at: string | null
  /** The owner/admin, or the organizer of the linked fixture's tournament. */
  can_stop: boolean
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
  match_id?: number | null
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
  match_id: number | null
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

const tokenListeners = new Set<() => void>()

/** Run `fn` whenever the access token changes (sign-in, renewal, sign-out). Returns an unsubscribe. */
export function onTokenChange(fn: () => void): () => void {
  tokenListeners.add(fn)
  return () => tokenListeners.delete(fn)
}

export function setToken(token: string | null) {
  const changed = token !== getToken()
  memoryToken = token
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token)
    else localStorage.removeItem(TOKEN_KEY)
  } catch {
    /* storage blocked: stay signed in for this tab only */
  }
  if (changed) tokenListeners.forEach((fn) => fn())
}

/** Called when the session can't be renewed (signed out elsewhere, disabled, expired). */
let onUnauthorized: () => void = () => {}
export function setUnauthorizedHandler(fn: () => void) {
  onUnauthorized = fn
}

// Auth calls never trigger an automatic renewal (that would loop or hide a real failure).
const NO_RENEW = ['/auth/login', '/auth/register', '/auth/refresh', '/auth/logout', '/auth/forgot-password', '/auth/reset-password']

let renewing: Promise<string | null> | null = null

/**
 * Swap the httpOnly refresh cookie for a new access token. Concurrent callers share one request,
 * so a burst of expired calls renews once. Resolves to null when the session is gone.
 */
export function renewSession(): Promise<string | null> {
  renewing ??= (async () => {
    try {
      const res = await fetch(`${BASE}/api/v1/auth/refresh`, { method: 'POST', credentials: 'include' })
      if (!res.ok) return null
      const body = (await res.json()) as { access_token: string }
      setToken(body.access_token)
      return body.access_token
    } catch {
      return null
    } finally {
      renewing = null
    }
  })()
  return renewing
}

async function send(path: string, init: RequestInit, token: string | null): Promise<Response> {
  const headers = new Headers(init.headers)
  if (init.body) headers.set('Content-Type', 'application/json')
  if (token) headers.set('Authorization', `Bearer ${token}`)
  try {
    return await fetch(`${BASE}/api/v1${path}`, { ...init, headers, credentials: 'include' })
  } catch {
    throw new ApiError(0, 'Cannot reach the ArenaHub API. Is the backend running?')
  }
}

/** True when the access token is unreadable or expires within 30 s (the payload's `exp` claim). */
export function expiresSoon(token: string): boolean {
  try {
    const payload = JSON.parse(atob(token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/'))) as { exp?: number }
    return !payload.exp || payload.exp * 1000 - Date.now() < 30_000
  } catch {
    return true
  }
}

async function req<T>(path: string, init: RequestInit = {}): Promise<T> {
  let token = getToken()
  // Renew before the token runs out instead of letting the request fail with a 401 first.
  if (token && !NO_RENEW.includes(path) && expiresSoon(token)) {
    token = (await renewSession()) ?? token
  }
  let res = await send(path, init, token)
  if (res.status === 401 && token && !NO_RENEW.includes(path)) {
    // Access tokens are short-lived: renew once with the refresh cookie and retry.
    const fresh = await renewSession()
    if (fresh) res = await send(path, init, fresh)
    else onUnauthorized()
  }
  if (!res.ok) {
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
  logout: () => req<void>('/auth/logout', { method: 'POST' }),
  forgotPassword: (email: string) =>
    req<{ detail: string }>('/auth/forgot-password', { method: 'POST', body: JSON.stringify({ email }) }),
  resetPassword: (token: string, password: string) =>
    req<void>('/auth/reset-password', { method: 'POST', body: JSON.stringify({ token, password }) }),

  // streaming
  listChannels: (opts: { mine?: boolean; tournamentId?: number } = {}) => {
    const q = new URLSearchParams()
    if (opts.mine) q.set('mine', 'true')
    if (opts.tournamentId != null) q.set('tournament_id', String(opts.tournamentId))
    return req<{ items: Channel[] }>(`/channels${q.size ? `?${q}` : ''}`).then((r) => r.items)
  },
  linkableMatches: () => req<MatchLink[]>('/channels/linkable-matches'),
  getChannel: (slug: string) => req<Channel>(`/channels/${slug}`),
  createChannel: (body: ChannelInput) =>
    req<{ channel: Channel; ingest: Ingest }>('/channels', { method: 'POST', body: JSON.stringify(body) }),
  updateChannel: (slug: string, body: ChannelPatch) =>
    req<Channel>(`/channels/${slug}`, { method: 'PATCH', body: JSON.stringify(body) }),
  deleteChannel: (slug: string) => req<void>(`/channels/${slug}`, { method: 'DELETE' }),
  getIngest: (slug: string) => req<Ingest>(`/channels/${slug}/ingest`),
  rotateKey: (slug: string) => req<Ingest>(`/channels/${slug}/rotate-key`, { method: 'POST' }),
  /** Disconnect the encoder and refuse it until resumed. kicked: null when the media server is down. */
  stopChannel: (slug: string) => req<{ channel: Channel; kicked: boolean | null }>(`/channels/${slug}/stop`, { method: 'POST' }),
  resumeChannel: (slug: string) => req<Channel>(`/channels/${slug}/resume`, { method: 'POST' }),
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
// scheduled → live (being scored) → finished (waiting for the organizer) → completed (confirmed)
export type MatchStatus = 'scheduled' | 'live' | 'finished' | 'completed'
export type TeamStatus = 'pending' | 'approved' | 'rejected' | 'changes_requested'
/** groups = round-robin groups, then a knockout between the teams that go through. */
export type Format = 'knockout' | 'league' | 'groups'
export type Category = 'sports' | 'esports'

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
  /** Cricket only; null for other sports. */
  overs_per_innings: number | null
  /** Groups format only; null otherwise. */
  group_count: number | null
  advance_per_group: number | null
  organizer: UserBrief
  champion_team_id: number | null
  approved_teams: number
  pending_teams: number
  /** How many users follow it (never who). */
  followers: number
  /** Whether the signed-in user follows it. */
  following: boolean
  /** Set while an admin has hidden it (only its organizer and admins see it then). */
  hidden_at: string | null
  hidden_reason: string | null
  hidden_by: UserBrief | null
  created_at: string
}

/** One audit log entry: who changed what, and the values before and after. */
export type AuditEntry = {
  id: number
  action: string
  entity: 'tournament' | 'team' | 'match' | 'user' | 'channel'
  entity_id: number | null
  tournament_id: number | null
  /** null once the tournament (a draft) has been deleted. */
  tournament: { id: number; name: string } | null
  actor: UserBrief | null
  summary: string
  before: Record<string, unknown> | null
  after: Record<string, unknown> | null
  created_at: string
}

export type AuditFilter = { tournamentId?: number; actorId?: number; action?: string; beforeId?: number; limit?: number }

const auditQuery = (f: AuditFilter) => {
  const q = new URLSearchParams()
  if (f.tournamentId) q.set('tournament_id', String(f.tournamentId))
  if (f.actorId) q.set('actor_id', String(f.actorId))
  if (f.action) q.set('action', f.action)
  if (f.beforeId) q.set('before_id', String(f.beforeId))
  if (f.limit) q.set('limit', String(f.limit))
  const qs = q.toString()
  return qs ? `?${qs}` : ''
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
  overs_per_innings?: number | null
  group_count?: number | null
  advance_per_group?: number | null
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
  /** Groups format: the group the team was drawn into ("A", "B", ...). */
  group_label: string | null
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
  status: MatchStatus
  is_bye: boolean
  scheduled_at: string | null
  venue: string | null
  scorer: UserBrief | null
  next_match_id: number | null
  /** Groups format: the group of a group-stage match (null = knockout match). */
  group_label: string | null
  /** Groups format: where an empty knockout slot is filled from ("A1" = Group A winner). */
  home_from: string | null
  away_from: string | null
  /** Cricket only (null otherwise). Runs are home_score / away_score; balls are legal deliveries. */
  home_wickets: number | null
  away_wickets: number | null
  home_balls: number | null
  away_balls: number | null
  batted_first_team_id: number | null
  no_result: boolean
  /** Needs a winner: a knockout match, including the knockout after the groups. */
  knockout: boolean
  /** Set only for cricket matches: the tournament's overs per innings. */
  overs_per_innings: number | null
  /** Cricket, once completed: "CSE Strikers won by 23 runs", "Match tied", "No result". */
  result_text: string | null
  /** Cricket while live: "ME Titans 16/1 (0.5 ov) · RR 19.20", "Civil Royals need 5 runs from 9 balls · RRR 3.33". */
  live_text: string | null
}

export type AssignedMatch = Match & { tournament_name: string }

/** Plain sports send the two scores. Cricket adds wickets, overs ("18.3") and who batted first, or no_result. */
export type ResultInput = {
  home_score?: number | null
  away_score?: number | null
  winner_team_id?: number | null
  home_wickets?: number | null
  away_wickets?: number | null
  home_overs?: string | null
  away_overs?: string | null
  batted_first_team_id?: number | null
  no_result?: boolean
}

/* ---------------------------------------------------------------- live scoring */

export type EventKindInfo = {
  kind: string
  label: string
  needs_team: boolean
  allows_player: boolean
  scores: boolean
  /** The point goes to the other team (own goal). */
  for_opponent: boolean
  /** Allowed values for this kind (cricket: runs 0–6, a wide 1–5, ...); empty: the rule set's values. */
  values: number[]
  /** Cricket: counts as one of the over's six balls. */
  legal_ball: boolean
  /** Cricket: a wicket falls. */
  wicket: boolean
}

/** A sport's live-scoring rules, as the server describes them. */
export type SportRules = {
  key: 'football' | 'esports' | 'points' | 'cricket'
  score_unit: string
  uses_clock: boolean
  /** Fixed period names; empty means any short text ("Map 2", "Q3", "Set 2"). */
  periods: string[]
  /** Sizes a scoring event may have, e.g. basketball [1, 2, 3]. */
  values: number[]
  kinds: EventKindInfo[]
}

export type MatchEvent = {
  id: number
  seq: number
  kind: string
  team_id: number | null
  player_id: number | null
  player_name: string | null
  value: number
  minute: number | null
  period: string | null
  created_at: string
  voided: boolean
}

export type RosterPlayer = { id: number; name: string; jersey_number: number | null; position: string | null }

export type MatchLive = Match & {
  version: number
  period: string | null
  clock_seconds: number
  clock_running: boolean
  started_at: string | null
  finished_at: string | null
  tournament_name: string
  tournament_format: Format
  sport: string
  /** null: no live scoring for this sport (enter the result instead). */
  rules: SportRules | null
  events: MatchEvent[]
  can_score: boolean
  can_confirm: boolean
  home_players: RosterPlayer[]
  away_players: RosterPlayer[]
}

export type EventInput = {
  kind: string
  team_id?: number | null
  player_id?: number | null
  value?: number
  minute?: number | null
  period?: string | null
  /** Set by this device so a re-sent event is stored once. */
  client_id?: string
}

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
  /** Cricket: goals_for / goals_against are runs; balls are legal deliveries counted for NRR. */
  no_result: number
  balls_faced: number
  balls_bowled: number
  /** Net run rate, 3 decimals; null until overs have been entered. */
  nrr: number | null
}

export type StatLeader = { team_name: string; value: number }

export type PlayerStat = { player_name: string; team_id: number; team_name: string; value: number; matches: number }
export type TeamCards = { team_id: number; team_name: string; yellow: number; red: number }
/** Top scorers and cards from live-scoring events. score_unit null: no live scoring for the sport. */
export type TournamentStats = { score_unit: string | null; top_scorers: PlayerStat[]; cards: TeamCards[]; matches_with_events: number }

/** Groups format: one table per group; the top `advance` go through to the knockout. */
export type GroupTable = { label: string; table: StandingRow[]; advance: number; complete: boolean }

export type Standings = {
  /** Empty for the groups format: see groups. */
  table: StandingRow[]
  groups: GroupTable[]
  most_wins: StatLeader | null
  best_attack: StatLeader | null
  best_defence: StatLeader | null
  matches_played: number
  matches_total: number
  /** Ranked by points, then net run rate. */
  cricket: boolean
}

export type Notification = {
  id: number
  type: string
  message: string
  link: string | null
  is_read: boolean
  created_at: string
}

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  body: body === undefined ? undefined : JSON.stringify(body),
})

const ifMatch = (init: RequestInit, version?: number): RequestInit =>
  version === undefined ? init : { ...init, headers: { ...(init.headers as Record<string, string>), 'If-Match': `"${version}"` } }

/* AI assistant: what goes with a question. The server only includes what the user may see. */
export type AIContextCategory = 'public_tournaments' | 'owned_tournaments' | 'assigned_scorer_matches'
export type AIContext = { categories?: AIContextCategory[]; tournament_id?: number | null }

export const aiApi = {
  status: () => req<{ enabled: boolean }>('/ai/status'),
  chat: (body: { message: string; context?: AIContext }) =>
    req<{ reply: string; model: string }>('/ai/chat', json('POST', body)),
}

export const tournamentsApi = {
  list: (f: { status?: TournamentStatus | ''; category?: Category | ''; mine?: boolean; following?: boolean } = {}) => {
    const q = new URLSearchParams()
    if (f.status) q.set('status', f.status)
    if (f.category) q.set('category', f.category)
    if (f.mine) q.set('mine', 'true')
    if (f.following) q.set('following', 'true')
    const qs = q.toString()
    return req<Tournament[]>(`/tournaments${qs ? `?${qs}` : ''}`)
  },
  get: (id: number | string) => req<Tournament>(`/tournaments/${id}`),
  /** The tournament's history (its organizer and admins). */
  auditLog: (id: number, f: Pick<AuditFilter, 'beforeId' | 'limit'> = {}) =>
    req<AuditEntry[]>(`/tournaments/${id}/audit-log${auditQuery(f)}`),
  /** Follow (true) or unfollow (false); both are safe to repeat. Returns the updated tournament. */
  setFollowing: (id: number, follow: boolean) =>
    req<Tournament>(`/tournaments/${id}/follow`, json(follow ? 'PUT' : 'DELETE')),
  create: (body: TournamentInput) => req<Tournament>('/tournaments', json('POST', body)),
  setStatus: (id: number, status: TournamentStatus) => req<Tournament>(`/tournaments/${id}/status`, json('PATCH', { status })),
  remove: (id: number) => req<void>(`/tournaments/${id}`, json('DELETE')),
  teams: (id: number | string) => req<Team[]>(`/tournaments/${id}/teams`),
  matches: (id: number | string) => req<Match[]>(`/tournaments/${id}/matches`),
  standings: (id: number | string) => req<Standings>(`/tournaments/${id}/standings`),
  stats: (id: number | string) => req<TournamentStats>(`/tournaments/${id}/stats`),
  generateFixtures: (id: number, opts: { shuffle: boolean; double_round_robin: boolean }) =>
    req<Match[]>(`/tournaments/${id}/fixtures`, json('POST', opts)),
  resetFixtures: (id: number) => req<void>(`/tournaments/${id}/fixtures`, json('DELETE')),
  registerTeam: (id: number, body: { team_id: number } | { name: string; players: PlayerInput[] }) =>
    req<Team>(`/tournaments/${id}/teams`, json('POST', body)),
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
  result: (id: number, body: ResultInput) =>
    req<Match>(`/matches/${id}/result`, json('POST', body)),
  // Live scoring. `version` (when given) is sent as If-Match: the server refuses with 409 if the
  // match changed since, e.g. on another scorer's phone.
  live: (id: number | string) => req<MatchLive>(`/matches/${id}`),
  start: (id: number, version?: number) => req<MatchLive>(`/matches/${id}/start`, ifMatch(json('POST'), version)),
  addEvent: (id: number, body: EventInput) => req<MatchLive>(`/matches/${id}/events`, json('POST', body)),
  undo: (id: number, eventId: number, version?: number) =>
    req<MatchLive>(`/matches/${id}/events/${eventId}/undo`, ifMatch(json('POST'), version)),
  clock: (id: number, body: { action: 'start' | 'stop' | 'set'; seconds?: number }, version?: number) =>
    req<MatchLive>(`/matches/${id}/clock`, ifMatch(json('POST', body), version)),
  finish: (id: number, version?: number) => req<MatchLive>(`/matches/${id}/finish`, ifMatch(json('POST'), version)),
  /** `noResult`: cricket leagues only, for a match abandoned part-way (e.g. rain). */
  confirm: (id: number, winnerTeamId?: number | null, version?: number, noResult = false) =>
    req<MatchLive>(`/matches/${id}/confirm`, ifMatch(json('POST', { winner_team_id: winnerTeamId ?? null, no_result: noResult }), version)),
}

export const usersApi = {
  list: (role?: Role) => req<User[]>(`/users${role ? `?role=${role}` : ''}`),
  lookup: (username: string) => req<UserBrief[]>(`/users/lookup?username=${encodeURIComponent(username)}`),
  setRole: (id: number, role: Role) => req<User>(`/users/${id}/role`, json('PATCH', { role })),
  setActive: (id: number, active: boolean) => req<User>(`/users/${id}/active?active=${active}`, json('PATCH')),
}

export const adminApi = {
  tournaments: (f: { q?: string; hidden?: boolean } = {}) => {
    const q = new URLSearchParams()
    if (f.q?.trim()) q.set('q', f.q.trim())
    if (f.hidden !== undefined) q.set('hidden', String(f.hidden))
    const qs = q.toString()
    return req<Tournament[]>(`/admin/tournaments${qs ? `?${qs}` : ''}`)
  },
  hide: (id: number, reason: string) => req<Tournament>(`/admin/tournaments/${id}/hide`, json('POST', { reason })),
  unhide: (id: number) => req<Tournament>(`/admin/tournaments/${id}/unhide`, json('POST')),
  auditLog: (f: AuditFilter = {}) => req<AuditEntry[]>(`/admin/audit-log${auditQuery(f)}`),
}

export const notificationsApi = {
  list: () => req<Notification[]>('/notifications'),
  unreadCount: () => req<{ count: number }>('/notifications/unread-count').then((r) => r.count),
  read: (id: number) => req<Notification>(`/notifications/${id}/read`, json('POST')),
  readAll: () => req<{ ok: boolean }>('/notifications/read-all', json('POST')),
}

/* ---------------------------------------------------------------- permissions (UX only; server enforces) */

export const can = {
  organize: (u: User | null) => !!u && (u.role === 'organizer' || u.role === 'admin'),
  captain: (u: User | null) => !!u && (u.role === 'captain' || u.role === 'admin'),
  player: (u: User | null) => !!u && (u.role === 'player' || u.role === 'admin'),
  score: (u: User | null) => !!u && u.role === 'scorer',
  admin: (u: User | null) => !!u && u.role === 'admin',
  ownTournament: (u: User | null, t: Tournament) => !!u && (u.role === 'admin' || u.id === t.organizer.id),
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
  live: 'Live',
  finished: 'Awaiting confirmation',
}

export const isCricket = (sport: string | null | undefined) => (sport ?? '').trim().toLowerCase() === 'cricket'

/** Defaults the API also applies: 2 for a win, 1 for a tie or no result. */
export const CRICKET_POINTS = { win: 2, draw: 1, loss: 0 }
export const DEFAULT_POINTS = { win: 3, draw: 1, loss: 0 }
export const DEFAULT_OVERS = 20

export const FORMAT_LABEL: Record<Format, string> = { knockout: 'Knockout', league: 'League', groups: 'Groups + knockout' }
/** Defaults the API also applies for the groups format. */
export const DEFAULT_GROUPS = 2
export const DEFAULT_ADVANCE = 2
/** Every group needs at least one team more than it sends through. */
export const minTeamsForGroups = (groups: number, advance: number) => groups * (advance + 1)

export const sportLabel = (s: string) => s.replace(/\b\w/g, (c) => c.toUpperCase())
