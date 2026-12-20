import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Lock, LockOpen, RotateCcw, Shuffle, Trash2, Zap } from 'lucide-react'
import { tournamentsApi, type Match, type Tournament, type TournamentStatus } from '@/lib/api'
import { cn } from '@/lib/utils'
import { ConfirmButton } from '@/app/kit'
import { ErrorBar } from '@/app/ui'

const STEPS: { key: TournamentStatus; label: string }[] = [
  { key: 'draft', label: 'Draft' },
  { key: 'registration_open', label: 'Registration' },
  { key: 'registration_closed', label: 'Review' },
  { key: 'in_progress', label: 'Matches' },
  { key: 'completed', label: 'Done' },
]

function DarkToggle({ label, checked, onChange }: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      onClick={() => onChange(!checked)}
      className="flex items-center justify-between gap-4 border-2 border-background/30 px-3 py-2.5 text-left font-mono text-xs font-bold uppercase tracking-widest"
    >
      {label}
      <span className={cn('px-2 py-0.5', checked ? 'bg-primary text-primary-foreground' : 'bg-background/15')}>
        {checked ? 'On' : 'Off'}
      </span>
    </button>
  )
}

const bigBtn =
  'clip-slash flex items-center justify-center gap-2 bg-primary px-6 py-4 font-mono text-sm font-bold uppercase tracking-widest text-primary-foreground transition-colors hover:bg-background hover:text-foreground disabled:pointer-events-none disabled:opacity-40'
const smallBtn =
  'flex items-center justify-center gap-2 border-2 border-background/40 px-4 py-3 font-mono text-xs font-bold uppercase tracking-widest transition-colors hover:bg-background hover:text-foreground disabled:opacity-40'

/** Management data and capability-specific tournament controls. */
export function OrganizerPanel({
  t,
  matches,
  canManageSettings,
  canManageFixtures,
  onChange,
}: {
  t: Tournament
  matches: Match[]
  canManageSettings: boolean
  canManageFixtures: boolean
  onChange: () => void
}) {
  const nav = useNavigate()
  const [shuffle, setShuffle] = useState(false)
  const [double, setDouble] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true)
    setError(null)
    try {
      await fn()
      onChange()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const setStatus = (s: TournamentStatus) => run(() => tournamentsApi.setStatus(t.id, s))
  const step = STEPS.findIndex((s) => s.key === t.status)
  const hasResults = matches.some((m) => m.status === 'completed' && !m.is_bye)
  const scheduled = matches.filter((m) => !m.is_bye && m.status !== 'completed')
  // Only matches whose two teams are known can be scored; later rounds (TBD vs TBD) don't count yet.
  const unassigned = scheduled.filter((m) => m.home_team && m.away_team && !m.scorer).length

  return (
    <section className="flex flex-col gap-5 bg-foreground p-5 text-background md:p-6" aria-label="Tournament management">
      <span className="font-mono text-xs uppercase tracking-widest opacity-60">Tournament management</span>
      <ol className="grid grid-cols-5 gap-px bg-background/15" aria-label="Tournament progress">
        {STEPS.map((s, i) => (
          <li
            key={s.key}
            aria-current={i === step ? 'step' : undefined}
            className={cn(
              'px-1 py-2 text-center font-mono text-[9px] uppercase tracking-widest sm:text-[10px]',
              i < step && 'bg-foreground opacity-50',
              i === step && 'bg-primary font-bold text-primary-foreground',
              i > step && 'bg-foreground opacity-30',
            )}
          >
            {s.label}
          </li>
        ))}
      </ol>

      {error ? <ErrorBar>{error}</ErrorBar> : null}

      {t.status === 'draft' ? (
        <div className="flex flex-col gap-3">
          <p className="text-sm opacity-80">This draft is not publicly listed. Open registration when it is ready.</p>
          {canManageSettings ? (
            <button type="button" className={bigBtn} disabled={busy} onClick={() => setStatus('registration_open')}>
              <LockOpen className="size-4" aria-hidden /> Open registration
            </button>
          ) : null}
          {canManageSettings ? (
            <ConfirmButton
              tone="dark"
              label="Delete draft"
              icon={<Trash2 className="size-4" aria-hidden />}
              question="Delete this draft for good?"
              onConfirm={async () => {
                try {
                  await tournamentsApi.remove(t.id)
                  nav('/tournaments')
                } catch (err) {
                  setError((err as Error).message)
                }
              }}
            />
          ) : null}
        </div>
      ) : null}

      {t.status === 'registration_open' ? (
        <div className="flex flex-col gap-3">
          <p className="text-sm opacity-80">
            <strong className="text-primary">{t.approved_teams}</strong> approved ·{' '}
            <strong className="text-primary">{t.pending_teams}</strong> waiting for review (Teams tab).
          </p>
          {canManageSettings ? (
            <button type="button" className={bigBtn} disabled={busy} onClick={() => setStatus('registration_closed')}>
              <Lock className="size-4" aria-hidden /> Close registration
            </button>
          ) : null}
        </div>
      ) : null}

      {t.status === 'registration_closed' ? (
        <div className="flex flex-col gap-3">
          <p className="text-sm opacity-80">
            <strong className="text-primary">{t.approved_teams}</strong> approved teams get fixtures
            {t.format === 'knockout' ? ' (top seeds get byes if the count isn’t a power of two)' : ''}.
          </p>
          {canManageFixtures ? (
            <>
              <DarkToggle label="Random draw (off = registration order)" checked={shuffle} onChange={setShuffle} />
              {t.format === 'league' ? <DarkToggle label="Home and away" checked={double} onChange={setDouble} /> : null}
              <button
                type="button"
                className={bigBtn}
                disabled={busy || t.approved_teams < 2}
                onClick={() => run(() => tournamentsApi.generateFixtures(t.id, { shuffle, double_round_robin: double }))}
              >
                {shuffle ? <Shuffle className="size-4" aria-hidden /> : <Zap className="size-4" aria-hidden />} Generate fixtures
              </button>
            </>
          ) : null}
          {t.approved_teams < 2 ? <p className="text-xs opacity-60">At least 2 approved teams are needed.</p> : null}
          {canManageSettings ? (
            <button type="button" className={smallBtn} disabled={busy} onClick={() => setStatus('registration_open')}>
              <LockOpen className="size-4" aria-hidden /> Reopen registration
            </button>
          ) : null}
        </div>
      ) : null}

      {t.status === 'in_progress' ? (
        <div className="flex flex-col gap-3">
          <p className="text-sm opacity-80">
            {scheduled.length} matches to play
            {unassigned ? (
              <>
                {' '}
                · <strong className="text-primary">
                  {unassigned} ready {unassigned === 1 ? 'match' : 'matches'} without a scorer
                </strong>
              </>
            ) : null}
            . Use Fixtures → Manage to set times, assign scorers and enter results.
          </p>
          {canManageFixtures && !hasResults ? (
            <ConfirmButton
              tone="dark"
              label="Reset fixtures"
              icon={<RotateCcw className="size-4" aria-hidden />}
              question="Delete all fixtures and go back to review?"
              onConfirm={() => run(() => tournamentsApi.resetFixtures(t.id))}
            />
          ) : null}
        </div>
      ) : null}

      {t.status === 'completed' ? <p className="text-sm opacity-80">Finished. Results and the champion are stored.</p> : null}
    </section>
  )
}
