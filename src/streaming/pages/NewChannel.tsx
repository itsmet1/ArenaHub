import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowRight } from 'lucide-react'
import { api, canBroadcast, type Sport } from '@/lib/api'
import { RequireUser } from '@/app/Gate'
import { ErrorBar, Field, Page, SPORTS, SPORT_IMAGE, Segmented, Tag, Toggle, inputCls } from '@/app/ui'

export function NewChannel() {
  return (
    <RequireUser
      allow={canBroadcast}
      denied={{
        title: 'Broadcasting is for organizers & scorers',
        text: 'Ask an admin to give your account the Organizer or Scorer role. You can still watch every stream.',
      }}
    >
      <NewChannelForm />
    </RequireUser>
  )
}

function NewChannelForm() {
  const nav = useNavigate()
  const [title, setTitle] = useState('')
  const [sport, setSport] = useState<Sport>('football')
  const [home, setHome] = useState('')
  const [away, setAway] = useState('')
  const [description, setDescription] = useState('')
  const [record, setRecord] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const res = await api.createChannel({ title, sport, description, home_team: home, away_team: away, record })
      nav(`/studio/${res.channel.slug}`)
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }

  return (
    <Page>
      <div className="mx-auto grid max-w-[1600px] gap-10 px-4 py-12 md:px-8 lg:grid-cols-12">
        <div className="flex flex-col gap-6 lg:col-span-5">
          <Tag>New broadcast</Tag>
          <h1 className="display text-7xl md:text-9xl">
            Go <span className="text-primary-ink">live</span>
          </h1>
          <p className="max-w-md text-pretty leading-relaxed opacity-80">
            A channel is a permanent stage for a match or a whole tournament. Stream to it from this browser (camera or
            screen) or from OBS. Viewers watch on ArenaHub with the score on top.
          </p>
          <div className="relative hidden aspect-[4/3] overflow-hidden border-2 border-foreground bg-foreground lg:block">
            <img src={SPORT_IMAGE[sport]} alt="" aria-hidden className="size-full object-cover grayscale contrast-125" />
            <div className="absolute inset-0 bg-primary opacity-30 mix-blend-multiply" aria-hidden />
            {home || away ? (
              <div className="absolute left-4 top-4 flex font-mono text-sm font-bold uppercase">
                <span className="bg-primary px-3 py-2 text-primary-foreground">0′</span>
                <span className="flex items-center gap-3 bg-foreground px-4 py-2 text-background">
                  {home || 'Home'} <span className="text-primary-ink">0-0</span> {away || 'Away'}
                </span>
              </div>
            ) : null}
            <span className="absolute bottom-4 left-4 display text-5xl text-background">{title || 'Your match'}</span>
          </div>
        </div>

        <form onSubmit={submit} className="flex flex-col gap-6 border-2 border-foreground p-5 md:p-8 lg:col-span-7">
          <Field label="Title">
            <input
              className={inputCls}
              required
              minLength={3}
              maxLength={120}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Campus Cup · Quarter-final 2"
            />
          </Field>

          <div className="flex flex-col gap-2">
            <span className="font-mono text-xs uppercase tracking-widest opacity-70">Sport</span>
            <Segmented label="Sport" value={sport} onChange={setSport} options={SPORTS} />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={sport === 'esports' ? 'Team A' : 'Home team'}>
              <input className={inputCls} maxLength={40} value={home} onChange={(e) => setHome(e.target.value)} placeholder="CS Dept" />
            </Field>
            <Field label={sport === 'esports' ? 'Team B' : 'Away team'}>
              <input className={inputCls} maxLength={40} value={away} onChange={(e) => setAway(e.target.value)} placeholder="Mech" />
            </Field>
          </div>

          <Field label="Description" hint="Optional. Shown under the player.">
            <textarea
              className={`${inputCls} min-h-24 resize-y`}
              maxLength={2000}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </Field>

          <Toggle label="Record for replays" checked={record} onChange={setRecord} />

          {error ? <ErrorBar>{error}</ErrorBar> : null}

          <button
            type="submit"
            disabled={busy}
            className="clip-slash flex items-center justify-center gap-2 bg-foreground px-6 py-5 font-mono text-sm font-bold uppercase tracking-widest text-background transition-colors hover:bg-primary hover:text-primary-foreground disabled:opacity-50"
          >
            {busy ? 'Creating…' : 'Create channel & open studio'} <ArrowRight className="size-4" aria-hidden />
          </button>
        </form>
      </div>
    </Page>
  )
}
