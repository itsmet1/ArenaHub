import { useState, type FormEvent } from 'react'
import { Check, Minus, Plus } from 'lucide-react'
import { matchesApi, type Match } from '@/lib/api'
import { ErrorBar, Segmented } from '@/app/ui'
import { CricketResultForm } from './CricketResultForm'
import { isCricketMatch } from './cricket'

function ScoreInput({ value, onChange, label }: { value: number; onChange: (v: number) => void; label: string }) {
  return (
    <div className="flex items-stretch">
      <button
        type="button"
        aria-label={`Decrease ${label}`}
        disabled={value <= 0}
        onClick={() => onChange(Math.max(0, value - 1))}
        className="border-2 border-r-0 border-foreground px-1.5 transition-colors sm:px-2 hover:bg-foreground hover:text-background disabled:opacity-30"
      >
        <Minus className="size-4" aria-hidden />
      </button>
      <input
        type="number"
        inputMode="numeric"
        min={0}
        max={999}
        aria-label={label}
        value={value}
        onChange={(e) => onChange(Math.max(0, Math.min(999, Number(e.target.value) || 0)))}
        className="display w-14 border-2 border-foreground bg-foreground text-center text-4xl sm:w-20 sm:text-5xl text-primary-ink outline-none [appearance:textfield] focus:bg-primary focus:text-primary-foreground [&::-webkit-inner-spin-button]:appearance-none"
      />
      <button
        type="button"
        aria-label={`Increase ${label}`}
        onClick={() => onChange(Math.min(999, value + 1))}
        className="border-2 border-l-0 border-foreground px-1.5 transition-colors sm:px-2 hover:bg-foreground hover:text-background"
      >
        <Plus className="size-4" aria-hidden />
      </button>
    </div>
  )
}

type FormProps = { match: Match; knockout: boolean; onSaved: () => void }

/** Enter or correct a final score; cricket gets its scorecard form. */
export function ResultForm(props: FormProps) {
  return isCricketMatch(props.match) ? <CricketResultForm {...props} /> : <ScoreResultForm {...props} />
}

/** Two scores. A drawn knockout match needs a winner (e.g. on penalties). */
function ScoreResultForm({ match, knockout, onSaved }: FormProps) {
  const home = match.home_team!
  const away = match.away_team!
  const [homeScore, setHomeScore] = useState(match.home_score ?? 0)
  const [awayScore, setAwayScore] = useState(match.away_score ?? 0)
  const [winner, setWinner] = useState<string>(
    match.winner_team_id && match.home_score === match.away_score ? String(match.winner_team_id) : '',
  )
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const draw = homeScore === awayScore
  const needsWinner = knockout && draw

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (needsWinner && !winner) {
      setError('Level score in a knockout: pick who went through.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      await matchesApi.result(match.id, {
        home_score: homeScore,
        away_score: awayScore,
        winner_team_id: needsWinner ? Number(winner) : null,
      })
      onSaved()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const corrected = match.status === 'completed'
  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      {/* Phone: names above their scores. Wider: name, score – score, name in one row. */}
      <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2 sm:grid-cols-[1fr_auto_auto_auto_1fr] sm:gap-3">
        <span className="col-start-1 row-start-1 min-w-0 break-words text-center text-lg font-bold uppercase sm:text-right">{home.name}</span>
        <div className="col-start-1 row-start-2 justify-self-center sm:col-start-2 sm:row-start-1">
          <ScoreInput value={homeScore} onChange={setHomeScore} label={`${home.name} score`} />
        </div>
        <span className="display col-start-2 row-start-2 text-4xl sm:col-start-3 sm:row-start-1" aria-hidden>–</span>
        <div className="col-start-3 row-start-2 justify-self-center sm:col-start-4 sm:row-start-1">
          <ScoreInput value={awayScore} onChange={setAwayScore} label={`${away.name} score`} />
        </div>
        <span className="col-start-3 row-start-1 min-w-0 break-words text-center text-lg font-bold uppercase sm:col-start-5 sm:text-left">{away.name}</span>
      </div>
      {needsWinner ? (
        <div className="flex flex-col gap-2">
          <span className="font-mono text-xs uppercase tracking-widest opacity-70">Level: who went through (penalties / tiebreak)?</span>
          <Segmented<string>
            label="Winner"
            tone="accent"
            value={winner}
            onChange={setWinner}
            options={[
              { value: String(home.id), label: home.name },
              { value: String(away.id), label: away.name },
            ]}
          />
        </div>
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
