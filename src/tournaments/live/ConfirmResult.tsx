import { useState } from 'react'
import { CheckCircle2 } from 'lucide-react'
import { api, matchesApi, type Channel, type Match } from '@/lib/api'
import { ErrorBar, Toggle } from '@/app/ui'
import { ctaCls } from '@/app/kit'

/**
 * The organizer makes a finished match official: the bracket advances, the table updates and
 * the captains are told. A knockout draw needs the winner (e.g. on penalties). Streams showing
 * the match can be stopped in the same step, so the encoder doesn't keep broadcasting.
 */
export function ConfirmResult({
  match,
  knockout,
  streams,
  onDone,
}: {
  match: Match
  knockout: boolean
  streams: Channel[]
  onDone: () => void
}) {
  const draw = match.home_score === match.away_score
  const needsWinner = knockout && draw
  const stoppable = streams.filter((c) => c.can_stop && !c.stopped_at)
  const [winner, setWinner] = useState<number | null>(null)
  // Streams on air are stopped by default; the organizer can untick any of them.
  const [choice, setChoice] = useState<Record<string, boolean>>({})
  const stopping = (c: Channel) => choice[c.slug] ?? c.status.live
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const confirm = async () => {
    setBusy(true)
    setError(null)
    try {
      await matchesApi.confirm(match.id, needsWinner ? winner : null)
      const failed: string[] = []
      for (const c of stoppable.filter(stopping)) {
        try {
          await api.stopChannel(c.slug)
        } catch {
          failed.push(c.title)
        }
      }
      if (failed.length) setError(`Result confirmed, but these streams couldn't be stopped: ${failed.join(', ')}. Stop them from the studio.`)
      onDone()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="flex flex-col gap-4 border-2 border-primary p-4" aria-label="Confirm result">
      <p className="text-sm">
        The scorer finished at{' '}
        <strong>
          {match.home_team?.name} {match.home_score}–{match.away_score} {match.away_team?.name}
        </strong>
        . Confirming makes it official: {knockout ? 'the winner moves on in the bracket' : 'the table updates'} and both
        captains are told.
      </p>
      {needsWinner ? (
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 font-mono text-xs uppercase tracking-widest">Level score: who goes through?</legend>
          {[match.home_team, match.away_team].map((t) =>
            t ? (
              <label key={t.id} className="flex items-center gap-2 text-sm">
                <input type="radio" name={`winner-${match.id}`} checked={winner === t.id} onChange={() => setWinner(t.id)} />
                {t.name} (on penalties)
              </label>
            ) : null,
          )}
        </fieldset>
      ) : null}
      {stoppable.map((c) => (
        <Toggle
          key={c.slug}
          label={`Also stop the stream “${c.title}”${c.status.live ? ' (on air now)' : ''}`}
          checked={stopping(c)}
          onChange={(on) => setChoice((prev) => ({ ...prev, [c.slug]: on }))}
        />
      ))}
      {error ? <ErrorBar>{error}</ErrorBar> : null}
      <button type="button" className={`${ctaCls} w-fit`} disabled={busy || (needsWinner && winner === null)} onClick={confirm}>
        <CheckCircle2 className="size-4" aria-hidden /> Confirm result
      </button>
    </section>
  )
}
