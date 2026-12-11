import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ArrowRight, Plus, X } from 'lucide-react'
import { can, teamsApi, tournamentsApi, type Team, type Tournament } from '@/lib/api'
import { RequireUser } from '@/app/Gate'
import { Container, Loading, PageHeader, StatusBadge, useLoad } from '@/app/kit'
import { ErrorBar, Field, Page, inputCls } from '@/app/ui'

type Row = { key: number; name: string; jersey: string; position: string }
let nextKey = 1
const blank = (): Row => ({ key: nextKey++, name: '', jersey: '', position: '' })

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

function Loader() {
  const { id, teamId } = useParams()
  const { data, error } = useLoad(async () => {
    if (teamId) {
      const team = await teamsApi.get(teamId)
      return { team, tournament: await tournamentsApi.get(team.tournament_id) }
    }
    return { team: null, tournament: await tournamentsApi.get(id!) }
  }, [id, teamId])

  if (!data) {
    return (
      <Page>
        <Container>{error ? <ErrorBar>{error.message}</ErrorBar> : <Loading />}</Container>
      </Page>
    )
  }
  return <Form tournament={data.tournament} team={data.team} />
}

function Form({ tournament: t, team }: { tournament: Tournament; team: Team | null }) {
  const nav = useNavigate()
  const [name, setName] = useState(team?.name ?? '')
  const [rows, setRows] = useState<Row[]>(() =>
    team
      ? team.players.map((p) => ({ key: nextKey++, name: p.name, jersey: p.jersey_number?.toString() ?? '', position: p.position ?? '' }))
      : Array.from({ length: Math.max(1, t.min_squad) }, blank),
  )
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    document.title = `${team ? 'Edit' : 'Register'} team · ${t.name} — ArenaHub`
  }, [t.name, team])

  const filled = rows.filter((r) => r.name.trim()).length
  const okCount = filled >= t.min_squad && filled <= t.max_squad
  const update = (key: number, patch: Partial<Row>) => setRows((rs) => rs.map((r) => (r.key === key ? { ...r, ...patch } : r)))

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!okCount) return setError(`The squad needs ${t.min_squad}–${t.max_squad} players (you have ${filled}).`)
    setBusy(true)
    setError(null)
    const body = {
      name: name.trim(),
      players: rows
        .filter((r) => r.name.trim())
        .map((r) => ({
          name: r.name.trim(),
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
            <Link to={`/tournaments/${t.id}`} className="hover:text-primary">
              {t.name}
            </Link>
          }
          title={
            team ? (
              <>
                Edit <span className="text-primary">team</span>
              </>
            ) : (
              <>
                Register your <span className="text-primary">team</span>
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
          <Field label="Team name">
            <input className={inputCls} required minLength={2} maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
          </Field>

          <fieldset className="flex flex-col gap-3">
            <legend className="mb-3 flex w-full items-center justify-between font-mono text-xs uppercase tracking-widest">
              <span className="opacity-70">
                Squad · {t.min_squad}–{t.max_squad} players
              </span>
              <span className={okCount ? 'text-accent' : 'text-primary'}>{filled} named</span>
            </legend>
            <ol className="flex flex-col gap-2">
              {rows.map((r, i) => (
                <li key={r.key} className="grid grid-cols-[2rem_1fr_5rem_2.5rem] items-center gap-2 md:grid-cols-[2rem_1fr_5rem_12rem_2.5rem]">
                  <span className="font-mono text-xs text-primary">{String(i + 1).padStart(2, '0')}</span>
                  <input
                    className={inputCls}
                    aria-label={`Player ${i + 1} name`}
                    placeholder="Full name"
                    maxLength={100}
                    value={r.name}
                    onChange={(e) => update(r.key, { name: e.target.value })}
                  />
                  <input
                    className={inputCls}
                    type="number"
                    min={0}
                    max={999}
                    aria-label={`Player ${i + 1} number`}
                    placeholder="#"
                    value={r.jersey}
                    onChange={(e) => update(r.key, { jersey: e.target.value })}
                  />
                  <input
                    className={`${inputCls} col-span-2 col-start-2 row-start-2 md:col-span-1 md:col-start-4 md:row-start-1`}
                    aria-label={`Player ${i + 1} position`}
                    placeholder="Position / role"
                    maxLength={50}
                    value={r.position}
                    onChange={(e) => update(r.key, { position: e.target.value })}
                  />
                  <button
                    type="button"
                    aria-label={`Remove player ${i + 1}`}
                    disabled={rows.length <= 1}
                    onClick={() => setRows((rs) => rs.filter((x) => x.key !== r.key))}
                    className="col-start-4 row-start-1 flex size-10 items-center justify-center border-2 border-foreground transition-colors hover:bg-foreground hover:text-background disabled:opacity-30 md:col-start-5"
                  >
                    <X className="size-4" aria-hidden />
                  </button>
                </li>
              ))}
            </ol>
            <button
              type="button"
              disabled={rows.length >= t.max_squad}
              onClick={() => setRows((rs) => [...rs, blank()])}
              className="flex w-fit items-center gap-2 border-2 border-dashed border-foreground px-4 py-2.5 font-mono text-xs font-bold uppercase tracking-widest transition-colors hover:bg-foreground hover:text-background disabled:opacity-30"
            >
              <Plus className="size-4" aria-hidden /> Add player
            </button>
          </fieldset>

          {error ? <ErrorBar>{error}</ErrorBar> : null}

          <button
            type="submit"
            disabled={busy}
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
