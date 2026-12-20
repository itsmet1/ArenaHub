import { useEffect, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowRight } from 'lucide-react'
import { sportLabel, tournamentsApi, type Category, type Format } from '@/lib/api'
import { RequireUser } from '@/app/Gate'
import { Container, Loading, PageHeader } from '@/app/kit'
import { ErrorBar, Field, Page, Segmented, inputCls } from '@/app/ui'
import { useAuth } from '@/lib/auth'
import { sportImage } from '../TournamentCard'
import {
  canCreateIndividualTournament,
  tournamentInputForOwner,
} from '../permissions'
import { useTournamentCreationAccess } from '../useTournamentPermissions'

const SPORTS: Record<Category, string[]> = {
  sports: ['football', 'cricket', 'basketball', 'volleyball', 'badminton', 'table tennis'],
  esports: ['valorant', 'cs2', 'efootball', 'pubg mobile', 'dota 2', 'fifa'],
}

export function TournamentForm() {
  return (
    <RequireUser>
      <Form />
    </RequireUser>
  )
}

function NumberField({
  label,
  value,
  onChange,
  min,
  max,
}: {
  label: string
  value: number
  onChange: (v: number) => void
  min: number
  max: number
}) {
  return (
    <Field label={label}>
      <input
        type="number"
        className={inputCls}
        min={min}
        max={max}
        required
        value={Number.isNaN(value) ? '' : value}
        onChange={(e) => onChange(e.target.valueAsNumber)}
      />
    </Field>
  )
}

function Form() {
  const nav = useNavigate()
  const { user } = useAuth()
  const individualAllowed = canCreateIndividualTournament(user)
  const creationAccess = useTournamentCreationAccess(user)
  const organizations = creationAccess.organizations
  const [name, setName] = useState('')
  const [ownershipMode, setOwnershipMode] = useState<'individual' | 'organization'>(
    individualAllowed ? 'individual' : 'organization',
  )
  const [ownerOrganizationId, setOwnerOrganizationId] = useState('')
  const [category, setCategory] = useState<Category>('sports')
  const [sport, setSport] = useState('football')
  const [format, setFormat] = useState<Format>('knockout')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [venue, setVenue] = useState('')
  const [maxTeams, setMaxTeams] = useState(8)
  const [minSquad, setMinSquad] = useState(5)
  const [maxSquad, setMaxSquad] = useState(15)
  const [points, setPoints] = useState({ win: 3, draw: 1, loss: 0 })
  const [rules, setRules] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!organizations.some((organization) => String(organization.id) === ownerOrganizationId)) {
      setOwnerOrganizationId(
        ownershipMode === 'organization' ? String(organizations[0]?.id ?? '') : '',
      )
    }
  }, [organizations, ownerOrganizationId, ownershipMode])

  if (!individualAllowed && creationAccess.loading) {
    return (
      <Page>
        <Container>
          <Loading />
        </Container>
      </Page>
    )
  }
  if (!individualAllowed && creationAccess.error) {
    return (
      <Page>
        <Container>
          <ErrorBar>Could not verify organization creation permissions: {creationAccess.error.message}</ErrorBar>
        </Container>
      </Page>
    )
  }
  if (!individualAllowed && organizations.length === 0) {
    return (
      <Page>
        <Container>
          <ErrorBar>You need to own an organization or be an active organization admin to create its tournament.</ErrorBar>
        </Container>
      </Page>
    )
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (minSquad > maxSquad) return setError('Minimum squad size is larger than the maximum.')
    if (start && end && end < start) return setError('The end date is before the start date.')
    const selectedOrganization =
      ownershipMode === 'organization'
        ? organizations.find((organization) => String(organization.id) === ownerOrganizationId)
        : undefined
    if (ownershipMode === 'organization' && !selectedOrganization) {
      setError('Choose an organization you are authorized to manage.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      const input = tournamentInputForOwner({
        name: name.trim(),
        category,
        sport,
        format,
        start_date: start || null,
        end_date: end || null,
        venue: venue.trim() || null,
        max_teams: maxTeams,
        min_squad: minSquad,
        max_squad: maxSquad,
        rules: rules.trim() || null,
        points_win: points.win,
        points_draw: points.draw,
        points_loss: points.loss,
      }, selectedOrganization?.id)
      const t = await tournamentsApi.create(input)
      nav(`/tournaments/${t.id}`)
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }

  return (
    <Page>
      <Container>
        <PageHeader
          tag="New tournament"
          title={
            <>
              Set up the <span className="text-primary">arena</span>
            </>
          }
        />
        <div className="grid gap-10 lg:grid-cols-12">
          <aside className="flex flex-col gap-6 lg:col-span-4">
            <p className="text-pretty leading-relaxed opacity-80">
              It starts as a <strong>draft</strong> only you can see. From its page you open registration, review teams,
              then generate the fixtures.
            </p>
            <div className="relative hidden aspect-[4/3] overflow-hidden border-2 border-foreground bg-foreground lg:block">
              <img src={sportImage({ sport, category })} alt="" aria-hidden className="size-full object-cover grayscale contrast-125" />
              <div className="absolute inset-0 bg-primary opacity-30 mix-blend-multiply" aria-hidden />
              <div className="absolute inset-x-0 bottom-0 flex flex-col gap-1 bg-foreground/85 p-4 text-background">
                <span className="font-mono text-[10px] uppercase tracking-widest opacity-70">
                  {category} · {sportLabel(sport)} · {format}
                </span>
                <span className="display text-4xl">{name || 'Your tournament'}</span>
              </div>
            </div>
          </aside>

          <form onSubmit={submit} className="flex flex-col gap-6 border-2 border-foreground p-5 md:p-8 lg:col-span-8">
            {individualAllowed && organizations.length ? (
              <Field label="Tournament owner">
                <select
                  className={inputCls}
                  value={ownershipMode}
                  onChange={(e) => setOwnershipMode(e.target.value as 'individual' | 'organization')}
                >
                  <option value="individual">My account</option>
                  <option value="organization">An organization</option>
                </select>
              </Field>
            ) : null}
            {ownershipMode === 'organization' ? (
              <Field label="Organization">
                <select
                  className={inputCls}
                  required
                  value={ownerOrganizationId}
                  onChange={(e) => setOwnerOrganizationId(e.target.value)}
                >
                  <option value="" disabled>
                    Select an organization
                  </option>
                  {organizations.map((organization) => (
                    <option key={organization.id} value={organization.id}>
                      {organization.name}
                    </option>
                  ))}
                </select>
              </Field>
            ) : null}
            {creationAccess.error ? (
              <ErrorBar>
                Could not load organization permissions: {creationAccess.error.message} Individual creation remains available.
              </ErrorBar>
            ) : null}
            <Field label="Name">
              <input
                className={inputCls}
                required
                minLength={3}
                maxLength={150}
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Inter-Dept Cup 2027"
              />
            </Field>

            <div className="grid gap-6 md:grid-cols-2">
              <div className="flex flex-col gap-2">
                <span className="font-mono text-xs uppercase tracking-widest opacity-70">Category</span>
                <Segmented<Category>
                  label="Category"
                  value={category}
                  onChange={(c) => {
                    setCategory(c)
                    setSport(SPORTS[c][0])
                  }}
                  options={[
                    { value: 'sports', label: 'Sports' },
                    { value: 'esports', label: 'Esports' },
                  ]}
                />
              </div>
              <div className="flex flex-col gap-2">
                <span className="font-mono text-xs uppercase tracking-widest opacity-70">Format</span>
                <Segmented<Format>
                  label="Format"
                  tone="accent"
                  value={format}
                  onChange={setFormat}
                  options={[
                    { value: 'knockout', label: 'Knockout' },
                    { value: 'league', label: 'League' },
                  ]}
                />
              </div>
            </div>

            <div className="grid gap-6 md:grid-cols-3">
              <Field label={category === 'esports' ? 'Game' : 'Sport'}>
                <select className={inputCls} value={sport} onChange={(e) => setSport(e.target.value)}>
                  {SPORTS[category].map((s) => (
                    <option key={s} value={s}>
                      {sportLabel(s)}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Starts">
                <input type="date" className={inputCls} value={start} onChange={(e) => setStart(e.target.value)} />
              </Field>
              <Field label="Ends">
                <input type="date" className={inputCls} value={end} min={start || undefined} onChange={(e) => setEnd(e.target.value)} />
              </Field>
            </div>

            <Field label="Venue">
              <input className={inputCls} maxLength={150} value={venue} onChange={(e) => setVenue(e.target.value)} placeholder="UIU Main Field / Online" />
            </Field>

            <div className="grid gap-6 md:grid-cols-3">
              <NumberField label="Max teams" value={maxTeams} onChange={setMaxTeams} min={2} max={64} />
              <NumberField label="Min squad" value={minSquad} onChange={setMinSquad} min={1} max={50} />
              <NumberField label="Max squad" value={maxSquad} onChange={setMaxSquad} min={1} max={50} />
            </div>

            {format === 'league' ? (
              <fieldset className="grid gap-6 border-2 border-dashed border-foreground p-4 md:grid-cols-3">
                <legend className="px-2 font-mono text-xs uppercase tracking-widest">League points</legend>
                <NumberField label="Win" value={points.win} onChange={(v) => setPoints({ ...points, win: v })} min={0} max={10} />
                <NumberField label="Draw" value={points.draw} onChange={(v) => setPoints({ ...points, draw: v })} min={0} max={10} />
                <NumberField label="Loss" value={points.loss} onChange={(v) => setPoints({ ...points, loss: v })} min={0} max={10} />
              </fieldset>
            ) : null}

            <Field label="Rules" hint="Match length, tie-breaks, eligibility…">
              <textarea className={`${inputCls} min-h-28 resize-y`} value={rules} onChange={(e) => setRules(e.target.value)} />
            </Field>

            {error ? <ErrorBar>{error}</ErrorBar> : null}

            <button
              type="submit"
              disabled={busy}
              className="clip-slash flex items-center justify-center gap-2 bg-foreground px-6 py-5 font-mono text-sm font-bold uppercase tracking-widest text-background transition-colors hover:bg-primary hover:text-primary-foreground disabled:opacity-50"
            >
              {busy ? 'Creating…' : 'Create draft'} <ArrowRight className="size-4" aria-hidden />
            </button>
          </form>
        </div>
      </Container>
    </Page>
  )
}
