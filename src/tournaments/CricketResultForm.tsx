import { useState, type FormEvent } from 'react'
import { Check } from 'lucide-react'
import { matchesApi, type Match, type TeamBrief } from '@/lib/api'
import { ErrorBar, Field, Segmented, inputCls } from '@/app/ui'
import { oversText } from './cricket'

type Innings = { runs: number; wickets: number; overs: string }

const OVERS_PATTERN = '\\d{1,2}(\\.[0-5])?'

function startingInnings(m: Match, side: 'home' | 'away', quota: number): Innings {
  const runs = side === 'home' ? m.home_score : m.away_score
  const wickets = side === 'home' ? m.home_wickets : m.away_wickets
  const balls = side === 'home' ? m.home_balls : m.away_balls
  return { runs: runs ?? 0, wickets: wickets ?? 0, overs: balls != null ? oversText(balls) : `${quota}` }
}

function InningsFields({ team, value, onChange, quota }: { team: TeamBrief; value: Innings; onChange: (v: Innings) => void; quota: number }) {
  return (
    <fieldset className="flex flex-col gap-3 border-2 border-foreground p-4">
      <legend className="px-2 text-lg font-bold uppercase">{team.name}</legend>
      <div className="grid grid-cols-3 gap-3">
        <Field label="Runs">
          <input
            type="number"
            inputMode="numeric"
            min={0}
            max={999}
            required
            aria-label={`${team.name} runs`}
            className={inputCls}
            value={Number.isNaN(value.runs) ? '' : value.runs}
            onChange={(e) => onChange({ ...value, runs: e.target.valueAsNumber })}
          />
        </Field>
        <Field label="Wickets">
          <select
            aria-label={`${team.name} wickets`}
            className={inputCls}
            value={value.wickets}
            onChange={(e) => onChange({ ...value, wickets: Number(e.target.value) })}
          >
            {Array.from({ length: 11 }, (_, w) => (
              <option key={w} value={w}>
                {w === 10 ? '10 (all out)' : w}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Overs">
          <input
            inputMode="decimal"
            required
            pattern={OVERS_PATTERN}
            title={`Overs and balls, e.g. 18.3 (at most ${quota})`}
            aria-label={`${team.name} overs`}
            placeholder={`${quota}.0`}
            className={inputCls}
            value={value.overs}
            onChange={(e) => onChange({ ...value, overs: e.target.value.trim() })}
          />
        </Field>
      </div>
    </fieldset>
  )
}

/**
 * Enter or correct a cricket result: runs, wickets and overs per side and who batted first.
 * A league match can be marked "no result"; a tied knockout needs the super-over winner.
 */
export function CricketResultForm({ match, knockout, onSaved }: { match: Match; knockout: boolean; onSaved: () => void }) {
  const home = match.home_team!
  const away = match.away_team!
  const quota = match.overs_per_innings ?? 20
  const [homeInn, setHomeInn] = useState(() => startingInnings(match, 'home', quota))
  const [awayInn, setAwayInn] = useState(() => startingInnings(match, 'away', quota))
  const [battedFirst, setBattedFirst] = useState(match.batted_first_team_id ? String(match.batted_first_team_id) : '')
  const [noResult, setNoResult] = useState(match.no_result)
  const [superOver, setSuperOver] = useState(
    match.winner_team_id && match.home_score === match.away_score ? String(match.winner_team_id) : '',
  )
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const tie = homeInn.runs === awayInn.runs
  const needsSuperOver = knockout && tie && !noResult

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!noResult && !battedFirst) return setError('Choose who batted first.')
    if (needsSuperOver && !superOver) return setError('Scores level in a knockout: choose who won the super over.')
    setBusy(true)
    setError(null)
    try {
      await matchesApi.result(
        match.id,
        noResult
          ? { no_result: true }
          : {
              home_score: homeInn.runs,
              home_wickets: homeInn.wickets,
              home_overs: homeInn.overs,
              away_score: awayInn.runs,
              away_wickets: awayInn.wickets,
              away_overs: awayInn.overs,
              batted_first_team_id: Number(battedFirst),
              winner_team_id: needsSuperOver ? Number(superOver) : null,
            },
      )
      onSaved()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  // The side batting first is shown first, like a scorecard.
  const sides = [
    { team: home, value: homeInn, set: setHomeInn },
    { team: away, value: awayInn, set: setAwayInn },
  ]
  if (battedFirst === String(away.id)) sides.reverse()
  const corrected = match.status === 'completed'

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      {!knockout ? (
        <label className="flex items-center gap-3 font-mono text-xs uppercase tracking-widest">
          <input type="checkbox" className="size-5 accent-primary" checked={noResult} onChange={(e) => setNoResult(e.target.checked)} />
          No result (abandoned): each side gets the tie points
        </label>
      ) : null}

      {!noResult ? (
        <>
          <div className="flex flex-col gap-2">
            <span className="font-mono text-xs uppercase tracking-widest opacity-70">Batted first</span>
            <Segmented<string>
              label="Batted first"
              value={battedFirst}
              onChange={setBattedFirst}
              options={[
                { value: String(home.id), label: home.name },
                { value: String(away.id), label: away.name },
              ]}
            />
          </div>
          <div className="grid gap-4 md:grid-cols-2">
            {sides.map(({ team, value, set }) => (
              <InningsFields key={team.id} team={team} value={value} onChange={set} quota={quota} />
            ))}
          </div>
          <p className="text-xs opacity-60">
            Overs as overs.balls, e.g. 18.3; at most {quota}. A side bowled out counts all {quota} overs in net run rate.
          </p>
          {needsSuperOver ? (
            <div className="flex flex-col gap-2">
              <span className="font-mono text-xs uppercase tracking-widest opacity-70">Tied: who won the super over?</span>
              <Segmented<string>
                label="Super over winner"
                tone="accent"
                value={superOver}
                onChange={setSuperOver}
                options={[
                  { value: String(home.id), label: home.name },
                  { value: String(away.id), label: away.name },
                ]}
              />
            </div>
          ) : null}
        </>
      ) : null}

      {error ? <ErrorBar>{error}</ErrorBar> : null}
      <button
        type="submit"
        disabled={busy}
        className="clip-slash flex items-center justify-center gap-2 bg-primary px-6 py-4 font-mono text-sm font-bold uppercase tracking-widest text-primary-foreground transition-colors hover:bg-foreground hover:text-background disabled:opacity-50"
      >
        <Check className="size-4" aria-hidden />
        {busy ? 'Saving…' : corrected ? 'Save correction' : 'Confirm result'}
      </button>
      {corrected ? (
        <p className="text-xs opacity-60">Correcting updates the bracket or table. It's blocked once the next round has been played.</p>
      ) : null}
    </form>
  )
}
