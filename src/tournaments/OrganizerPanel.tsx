import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Lock, LockOpen, RotateCcw, Shuffle, Trash2, Zap } from 'lucide-react'
import { minTeamsForGroups, tournamentsApi, type Match, type Tournament, type TournamentStatus } from '@/lib/api'
import { cn } from '@/lib/utils'
import { ConfirmButton } from '@/app/kit'
import { ErrorBar } from '@/app/ui'

// `short` fits a fifth of a phone screen.
const STEPS: { key: TournamentStatus; label: string; short?: string }[] = [
  { key: 'draft', label: 'Draft' },
  { key: 'registration_open', label: 'Registration', short: 'Sign-up' },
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

/** The organizer's step-by-step controls: open → close → generate fixtures → run matches. */
export function OrganizerPanel({ t, matches, onChange }: { t: Tournament; matches: Match[]; onChange: () => void }) {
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
  // Same rule as the API: once any match has started, the fixtures can't be reset.
  const hasResults = matches.some((m) => m.status !== 'scheduled' && !m.is_bye)
  const scheduled = matches.filter((m) => !m.is_bye && m.status !== 'completed')
  // Only matches whose two teams are known can be scored; later rounds (TBD vs TBD) don't count yet.
  const unassigned = scheduled.filter((m) => m.home_team && m.away_team && !m.scorer).length

  return (
    <section className="flex flex-col gap-5 bg-foreground p-5 text-background md:p-6" aria-label="Organizer controls">
      <span className="font-mono text-xs uppercase tracking-widest opacity-60">Organizer controls</span>
      <ol className="grid grid-cols-5 gap-px bg-background/15" aria-label="Tournament progress">
        {STEPS.map((s, i) => (
          <li
            key={s.key}
            aria-current={i === step ? 'step' : undefined}
            className={cn(
              'px-1 py-2 text-center font-mono text-[10px] uppercase tracking-wider sm:tracking-widest',
              i < step && 'bg-foreground text-background/75',
              i === step && 'bg-primary font-bold text-primary-foreground',
              i > step && 'bg-foreground text-background/60',
            )}
          >
            {s.short ? (
              <>
                <span className="sm:hidden">{s.short}</span>
                <span className="hidden sm:inline">{s.label}</span>
              </>
            ) : (
              s.label
            )}
          </li>
        ))}
      </ol>

      {error ? <ErrorBar>{error}</ErrorBar> : null}

      {t.status === 'draft' ? (
        <div className="flex flex-col gap-3">
          <p className="text-sm opacity-80">Only you can see this draft. Open registration so captains can sign up.</p>
          <button type="button" className={bigBtn} disabled={busy} onClick={() => setStatus('registration_open')}>
            <LockOpen className="size-4" aria-hidden /> Open registration
          </button>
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
        </div>
      ) : null}

      {t.status === 'registration_open' ? (
        <div className="flex flex-col gap-3">
          <p className="text-sm opacity-80">
            <strong className="text-primary-ink">{t.approved_teams}</strong> approved ·{' '}
            <strong className="text-primary-ink">{t.pending_teams}</strong> waiting for review (Teams tab).
          </p>
          <button type="button" className={bigBtn} disabled={busy} onClick={() => setStatus('registration_closed')}>
            <Lock className="size-4" aria-hidden /> Close registration
          </button>
        </div>
      ) : null}

      {t.status === 'registration_closed' ? (
        <div className="flex flex-col gap-3">
          <p className="text-sm opacity-80">
            <strong className="text-primary-ink">{t.approved_teams}</strong> approved teams get fixtures
            {t.format === 'knockout' ? ' (top seeds get byes if the count isn’t a power of two)' : ''}
            {t.format === 'groups' && t.group_count && t.advance_per_group
              ? `: dealt into ${t.group_count} groups in a snake (A B, then B A …); the top ${t.advance_per_group} of each go into a knockout bracket that is created now and fills in when the groups finish`
              : ''}
            .
          </p>
          {t.format === 'groups' && t.group_count && t.advance_per_group && t.approved_teams < minTeamsForGroups(t.group_count, t.advance_per_group) ? (
            <p className="text-xs opacity-60">
              {t.group_count} groups with {t.advance_per_group} going through need at least{' '}
              {minTeamsForGroups(t.group_count, t.advance_per_group)} approved teams.
            </p>
          ) : null}
          <DarkToggle label="Random draw (off = registration order)" checked={shuffle} onChange={setShuffle} />
          {t.format !== 'knockout' ? <DarkToggle label="Home and away" checked={double} onChange={setDouble} /> : null}
          <button
            type="button"
            className={bigBtn}
            disabled={busy || t.approved_teams < 2}
            onClick={() => run(() => tournamentsApi.generateFixtures(t.id, { shuffle, double_round_robin: double }))}
          >
            {shuffle ? <Shuffle className="size-4" aria-hidden /> : <Zap className="size-4" aria-hidden />} Generate fixtures
          </button>
          {t.approved_teams < 2 ? <p className="text-xs opacity-60">At least 2 approved teams are needed.</p> : null}
          <button type="button" className={smallBtn} disabled={busy} onClick={() => setStatus('registration_open')}>
            <LockOpen className="size-4" aria-hidden /> Reopen registration
          </button>
        </div>
      ) : null}

      {t.status === 'in_progress' ? (
        <div className="flex flex-col gap-3">
          <p className="text-sm opacity-80">
            {scheduled.length} matches to play
            {unassigned ? (
              <>
                {' '}
                · <strong className="text-primary-ink">
                  {unassigned} ready {unassigned === 1 ? 'match' : 'matches'} without a scorer
                </strong>
              </>
            ) : null}
            . Use Fixtures → Manage to set times, assign scorers and enter results.
          </p>
          {!hasResults ? (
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
