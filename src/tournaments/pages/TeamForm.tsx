import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowRight, Plus, X } from 'lucide-react'
import { can, teamsApi, tournamentsApi, usersApi, type Team, type Tournament } from '@/lib/api'
import { RequireUser } from '@/app/Gate'
import { Container, Loading, PageHeader, StatusBadge, useLoad } from '@/app/kit'
import { ErrorBar, Field, Page, inputCls } from '@/app/ui'

type Row = { key: number; username: string; name: string; jersey: string; position: string }
let nextKey = 1
const blank = (): Row => ({ key: nextKey++, username: '', name: '', jersey: '', position: '' })

/** Register a team (/tournaments/:id/register) or edit a pending one (/teams/:teamId/edit). */
export function TeamForm() {
  return (
    <RequireUser
      allow={can.captain}
      denied={{
        title: 'Team registration is for captains',
        text: 'Sign up as a Team Captain (or ask an admin to change your role) to register a team.',
      }}
    >
      <Loader />
    </RequireUser>
  )
}

export function CreateTeam() {
  return (
    <RequireUser
      allow={can.captain}
      denied={{ title: 'Team creation is for captains', text: 'Sign in with a Team Captain account.' }}
    >
      <ReusableTeamForm />
    </RequireUser>
  )
}

function ReusableTeamForm({ team }: { team?: Team }) {
  const nav = useNavigate()
  const [name, setName] = useState(team?.name ?? '')
  const [rows, setRows] = useState<Row[]>(() =>
    team
      ? team.players.map((p) => ({
          key: nextKey++,
          username: p.username ?? '',
          name: p.name,
          jersey: p.jersey_number?.toString() ?? '',
          position: p.position ?? '',
        }))
      : [blank()],
  )
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const update = (key: number, patch: Partial<Row>) =>
    setRows((rs) => rs.map((r) => (r.key === key ? { ...r, ...patch } : r)))

  const lookupUsername = async (row: Row) => {
    if (!row.username.trim()) return
    try {
      const users = await usersApi.lookup(row.username.trim())
      const found = users.find((u) => u.username.toLowerCase() === row.username.trim().toLowerCase())
      if (!found) return setError(`No account found for username "${row.username.trim()}".`)
      update(row.key, { name: found.name })
      setError(null)
    } catch (err) {
      setError((err as Error).message)
    }
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    const players = rows
      .filter((r) => r.username.trim())
      .map((r) => ({
        username: r.username.trim(),
        name: null,
        jersey_number: r.jersey === '' ? null : Number(r.jersey),
        position: r.position.trim() || null,
      }))
    if (!players.length) return setError('Add at least one player by username.')
    setBusy(true)
    setError(null)
    try {
      if (team) await teamsApi.update(team.id, { name: name.trim(), players })
      else await teamsApi.create({ name: name.trim(), players })
      nav('/my-teams')
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }

  return (
    <Page>
      <Container>
        <PageHeader
          tag="Team captain"
          title={
            team ? (
              <>Edit <span className="text-primary-ink">team</span></>
            ) : (
              <>Create <span className="text-primary-ink">team</span></>
            )
          }
        />
        <form onSubmit={submit} className="flex flex-col gap-6 border-2 border-foreground p-5 md:p-8">
          <Field label="Team name">
            <input
              className={inputCls}
              required
              minLength={2}
              maxLength={100}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </Field>
          <fieldset className="flex flex-col gap-3">
            <legend className="font-mono text-xs uppercase tracking-widest opacity-70">Players</legend>
            {rows.map((row, i) => (
              <div key={row.key} className="grid gap-2 md:grid-cols-[2rem_1fr_1fr_5rem_10rem_2.5rem]">
                <span className="flex items-center font-mono text-xs text-primary-ink">{i + 1}</span>
                <input
                  className={inputCls}
                  aria-label={`Player ${i + 1} username`}
                  placeholder="Username"
                  value={row.username}
                  onChange={(e) => update(row.key, { username: e.target.value, name: '' })}
                  onBlur={() => void lookupUsername(row)}
                />
                <input className={inputCls} value={row.name} placeholder="Account name" readOnly />
                <input
                  className={inputCls}
                  type="number"
                  placeholder="#"
                  value={row.jersey}
                  onChange={(e) => update(row.key, { jersey: e.target.value })}
                />
                <input
                  className={inputCls}
                  aria-label={`Player ${i + 1} role`}
                  placeholder="Position / role"
                  maxLength={50}
                  value={row.position}
                  onChange={(e) => update(row.key, { position: e.target.value })}
                />
                <button
                  type="button"
                  aria-label="Remove player"
                  disabled={rows.length <= 1}
                  onClick={() => setRows((rs) => rs.filter((r) => r.key !== row.key))}
                  className="flex size-10 items-center justify-center border-2 border-foreground disabled:opacity-30"
                >
                  <X className="size-4" aria-hidden />
                </button>
              </div>
            ))}
            <button
              type="button"
              onClick={() => setRows((rs) => [...rs, blank()])}
              className="flex w-fit items-center gap-2 border-2 border-dashed border-foreground px-4 py-2.5 font-mono text-xs font-bold uppercase tracking-widest"
            >
              <Plus className="size-4" aria-hidden /> Add player
            </button>
          </fieldset>
          {error ? <ErrorBar>{error}</ErrorBar> : null}
          <button
            type="submit"
            disabled={busy}
            className="clip-slash flex items-center justify-center gap-2 bg-foreground px-6 py-5 font-mono text-sm font-bold uppercase tracking-widest text-background disabled:opacity-50"
          >
            {busy ? 'Saving…' : team ? 'Save team' : 'Create team'} <ArrowRight className="size-4" aria-hidden />
          </button>
        </form>
      </Container>
    </Page>
  )
}

function Loader() {
  const { id, teamId } = useParams()
  const { data, error } = useLoad(async () => {
    if (teamId) {
      const team = await teamsApi.get(teamId)
      if (team.tournament_id !== null && team.source_team_id !== null) {
        const reusableTeam = await teamsApi.get(team.source_team_id)
        return {
          team: reusableTeam,
          tournament: null,
          reusableTeams: [],
        }
      }
      return {
        team,
        tournament: team.tournament_id ? await tournamentsApi.get(team.tournament_id) : null,
        reusableTeams: [],
      }
    }
    return {
      team: null,
      tournament: await tournamentsApi.get(id!),
      reusableTeams: await teamsApi.mine(),
    }
  }, [id, teamId])

  if (!data) {
    return (
      <Page>
        <Container>{error ? <ErrorBar>{error.message}</ErrorBar> : <Loading />}</Container>
      </Page>
    )
  }
  if (!data.team && data.tournament) {
    return <Form tournament={data.tournament} team={null} reusableTeams={data.reusableTeams} />
  }
  if (data.team && data.team.tournament_id === null) {
    return <ReusableTeamForm team={data.team} />
  }
  return data.team && data.tournament ? <Form tournament={data.tournament} team={data.team} reusableTeams={[]} /> : null
}

function Form({
  tournament: t,
  team,
  reusableTeams,
}: {
  tournament: Tournament
  team: Team | null
  reusableTeams: Team[]
}) {
  const nav = useNavigate()
  const [name, setName] = useState(team?.name ?? '')
  const [selectedTeamId, setSelectedTeamId] = useState<number | null>(
    team ? (team.source_team_id ?? null) : null,
  )
  const [rows, setRows] = useState<Row[]>(() =>
    team
      ? team.players.map((p) => ({ key: nextKey++, username: p.username ?? '', name: p.name, jersey: p.jersey_number?.toString() ?? '', position: p.position ?? '' }))
      : Array.from({ length: Math.max(1, t.min_squad) }, blank),
  )
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    document.title = `${team ? 'Edit' : 'Register'} team · ${t.name} — ArenaHub`
  }, [t.name, team])

  const filled = rows.filter((r) => r.username.trim() || r.name.trim()).length
  const okCount = filled >= t.min_squad && filled <= t.max_squad
  const update = (key: number, patch: Partial<Row>) => setRows((rs) => rs.map((r) => (r.key === key ? { ...r, ...patch } : r)))

  const lookupUsername = async (row: Row) => {
    const username = row.username.trim()
    if (!username) return
    try {
      const matches = await usersApi.lookup(username)
      const user = matches.find((x) => x.username.toLowerCase() === username.toLowerCase())
      update(row.key, { name: user?.name ?? '' })
      if (!user) setError(`No account found for username "${username}".`)
      else setError(null)
    } catch (err) {
      setError((err as Error).message)
    }
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    if (!team) {
      if (!selectedTeamId) {
        setBusy(false)
        setError('Choose one of your teams to register.')
        return
      }
      try {
        await tournamentsApi.registerTeam(t.id, { team_id: selectedTeamId })
        nav(`/tournaments/${t.id}?tab=teams`)
      } catch (err) {
        setError((err as Error).message)
        setBusy(false)
      }
      return
    }
    if (!okCount) {
      setBusy(false)
      return setError(`The squad needs ${t.min_squad}–${t.max_squad} players (you have ${filled}).`)
    }
    const body = {
      name: name.trim(),
      players: rows
        .filter((r) => r.username.trim() || r.name.trim())
        .map((r) => ({
          username: r.username.trim() || null,
          name: r.username.trim() ? null : r.name.trim(),
          jersey_number: r.jersey === '' ? null : Number(r.jersey),
          position: r.position.trim() || null,
        })),
    }
    try {
      if (team) await teamsApi.update(team.id, body)
      else await tournamentsApi.registerTeam(t.id, body)
      nav(`/tournaments/${t.id}?tab=teams`)
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }

  return (
    <Page>
      <Container>
        <PageHeader
          tag={
            <Link to={`/tournaments/${t.id}`} className="hover:text-primary-ink">
              {t.name}
            </Link>
          }
          title={
            team ? (
              <>
                Edit <span className="text-primary-ink">team</span>
              </>
            ) : (
              <>
                Register your <span className="text-primary-ink">team</span>
              </>
            )
          }

          meta={team ? <StatusBadge status={team.status} /> : undefined}
        />

        {team?.review_note ? (
          <p className="border-l-4 border-accent pl-3">
            <span className="font-mono text-xs uppercase tracking-widest opacity-60">Organizer asked · </span>
            {team.review_note}
          </p>
        ) : null}

        <form onSubmit={submit} className="flex flex-col gap-6 border-2 border-foreground p-5 md:p-8">
          {!team && reusableTeams.length === 0 ? (
            <div className="flex flex-col gap-4 border-2 border-dashed border-foreground p-6">
              <h2 className="display text-3xl">No teams available</h2>
              <p className="opacity-70">
                Create a reusable team in <strong>My Teams</strong> before registering for this tournament.
              </p>
              <Link to="/my-teams" className="w-fit border-2 border-foreground px-4 py-3 font-mono text-xs font-bold uppercase tracking-widest hover:bg-foreground hover:text-background">
                Go to My Teams
              </Link>
            </div>
          ) : null}
          {!team && reusableTeams.length > 0 ? (
            <fieldset className="flex flex-col gap-3">
              <legend className="font-mono text-xs uppercase tracking-widest opacity-70">Choose an existing team</legend>
              <div className="grid gap-2 md:grid-cols-2">
                {reusableTeams.map((reusable) => (
                  <button
                    type="button"
                    key={reusable.id}
                    onClick={() => setSelectedTeamId((selected) => selected === reusable.id ? null : reusable.id)}
                    className={`flex items-center justify-between border-2 p-4 text-left transition-colors ${
                      selectedTeamId === reusable.id
                        ? 'border-primary bg-primary text-primary-foreground'
                        : 'border-foreground hover:bg-foreground hover:text-background'
                    }`}
                  >
                    <span>
                      <span className="display block text-2xl">{reusable.name}</span>
                      <span className="font-mono text-[10px] uppercase tracking-widest opacity-70">
                        {reusable.players.length} players
                      </span>
                    </span>
                    {selectedTeamId === reusable.id ? <span className="font-mono text-xs uppercase">Selected</span> : null}
                  </button>
                ))}
              </div>
            </fieldset>
          ) : null}
          {team ? (
            <>
              <Field label="Team name">
                <input className={inputCls} required minLength={2} maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
              </Field>
              <fieldset className="flex flex-col gap-3">
                <legend className="mb-3 flex w-full items-center justify-between font-mono text-xs uppercase tracking-widest">
                  <span className="opacity-70">Squad · {t.min_squad}–{t.max_squad} players</span>
                  <span className={okCount ? 'text-accent' : 'text-primary-ink'}>{filled} named</span>
                </legend>
                <ol className="flex flex-col gap-2">
                  {rows.map((r, i) => (
                    <li key={r.key} className="grid grid-cols-[2rem_1fr_5rem_2.5rem] items-center gap-2 md:grid-cols-[2rem_1fr_12rem_5rem_12rem_2.5rem]">
                      <span className="font-mono text-xs text-primary-ink">{String(i + 1).padStart(2, '0')}</span>
                      <input className={inputCls} aria-label={`Player ${i + 1} username`} placeholder="Username" maxLength={30} value={r.username} onChange={(e) => update(r.key, { username: e.target.value, name: '' })} onBlur={() => void lookupUsername(r)} />
                      <input className={`${inputCls} col-span-2 col-start-2 row-start-2 md:col-span-1 md:col-start-3 md:row-start-1`} aria-label={`Player ${i + 1} name`} placeholder="Account name" value={r.name} readOnly={Boolean(r.username)} />
                      <input className={`${inputCls} col-start-3 row-start-1 md:col-start-4`} type="number" min={0} max={999} aria-label={`Player ${i + 1} number`} placeholder="#" value={r.jersey} onChange={(e) => update(r.key, { jersey: e.target.value })} />
                      <input className={`${inputCls} col-span-2 col-start-2 row-start-3 md:col-span-1 md:col-start-5 md:row-start-1`} aria-label={`Player ${i + 1} position`} placeholder="Position / role" value={r.position} onChange={(e) => update(r.key, { position: e.target.value })} />
                    </li>
                  ))}
                </ol>
              </fieldset>
            </>
          ) : null}

          {error ? <ErrorBar>{error}</ErrorBar> : null}

          <button
            type="submit"
            disabled={busy || (!team && (!reusableTeams.length || !selectedTeamId))}
            className="clip-slash flex items-center justify-center gap-2 bg-foreground px-6 py-5 font-mono text-sm font-bold uppercase tracking-widest text-background transition-colors hover:bg-primary hover:text-primary-foreground disabled:opacity-50"
          >
            {busy ? 'Sending…' : team ? 'Save & resubmit for review' : 'Submit for approval'} <ArrowRight className="size-4" aria-hidden />
          </button>
          <p className="text-sm opacity-70">The organizer reviews every team and you'll get a notification with the decision.</p>
        </form>
      </Container>
    </Page>
  )
}
