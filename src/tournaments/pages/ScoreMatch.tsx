import { useCallback, useState, type FormEvent, type ReactNode } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowUpRight, CloudOff, Flag, Pause, Play, RotateCcw, Timer, Undo2, Wifi, X } from 'lucide-react'
import {
  ApiError,
  can,
  matchesApi,
  type EventKindInfo,
  type MatchEvent,
  type MatchLive,
  type RosterPlayer,
} from '@/lib/api'
import { useRealtimeConnected } from '@/lib/realtime'
import { formatMatchClock, useMatchClock } from '@/lib/matchClock'
import { cn } from '@/lib/utils'
import { RequireUser } from '@/app/Gate'
import { ConfirmButton, Container, Loading, StatusBadge } from '@/app/kit'
import { Btn, ErrorBar, Page, inputCls, usePoll } from '@/app/ui'
import { useEventQueue, type PendingEvent } from '../live/useEventQueue'
import { kindLabel, minuteAt, scoreWith, teamName } from '../live/score'

/** /scorer/matches/:id — the live scoring console, built for a phone held at the touchline. */
export function ScoreMatch() {
  return (
    <RequireUser
      allow={(u) => can.score(u) || can.organize(u)}
      denied={{ title: 'This is the scoring console', text: "Only a match's scorer or its organizer can score it." }}
    >
      <Console />
    </RequireUser>
  )
}

type Side = 'home' | 'away'

function Console() {
  const id = Number(useParams().id)
  const { data: m, error: loadError, refresh, setData } = usePoll(() => matchesApi.live(id), 5000, [id], [`match:${id}`])
  // Keep the newest state: a slower poll must not overwrite what a just-sent event returned.
  const accept = useCallback(
    (next: MatchLive) => setData((prev) => (!prev || next.version >= prev.version ? next : prev)),
    [setData],
  )
  const queue = useEventQueue(id, accept)
  const connected = useRealtimeConnected()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [picking, setPicking] = useState<{ kind: EventKindInfo; side: Side } | null>(null)
  const clock = useMatchClock(m?.clock_seconds, Boolean(m?.clock_running))

  if (!m) {
    return (
      <Page>
        <Container>{loadError ? <ErrorBar>{loadError.message}</ErrorBar> : <Loading label="Loading match" />}</Container>
      </Page>
    )
  }

  /** Commands that need the server right away (start, clock, undo, finish): not queued. */
  const run = async (fn: () => Promise<MatchLive>) => {
    setBusy(true)
    setError(null)
    try {
      accept(await fn())
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) void refresh()
      setError(e instanceof ApiError && e.status === 0 ? 'No connection. Try again when you have signal.' : (e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const live = m.status === 'live'
  const rules = m.rules
  const [home, away] = scoreWith(m, queue.pending)
  const teamOf = (side: Side) => (side === 'home' ? m.home_team : m.away_team)
  const playersOf = (side: Side) => (side === 'home' ? m.home_players : m.away_players)

  const record = (kind: EventKindInfo, side: Side | null, extra: { value?: number; player?: RosterPlayer | null; period?: string } = {}) => {
    navigator.vibrate?.(25)
    queue.enqueue({
      kind: kind.kind,
      team_id: side ? teamOf(side)!.id : null,
      player_id: extra.player?.id ?? null,
      value: extra.value ?? 1,
      period: extra.period ?? null,
      // Taken now, not when the event reaches the server (it may wait in the queue).
      minute: rules?.uses_clock && (m.clock_running || m.clock_seconds) ? minuteAt(clock) : null,
    })
  }

  const tap = (kind: EventKindInfo, side: Side, value?: number) => {
    if (kind.allows_player && playersOf(side).length) setPicking({ kind, side })
    else record(kind, side, { value })
  }

  const lastStored = [...m.events].reverse().find((e) => !e.voided)
  const undoLast = () => {
    if (queue.dropLast()) return
    if (lastStored) void run(() => matchesApi.undo(m.id, lastStored.id, m.version))
  }

  return (
    <Page className="pb-28">
      <Container className="max-w-3xl">
        <div className="flex flex-wrap items-center justify-between gap-3 font-mono text-[10px] uppercase tracking-widest">
          <Link to={`/tournaments/${m.tournament_id}?tab=fixtures`} className="flex items-center gap-1 hover:text-primary">
            {m.tournament_name} · {m.round_name} <ArrowUpRight className="size-3" aria-hidden />
          </Link>
          <SyncState connected={connected} offline={queue.offline} pending={queue.pending.length} />
        </div>

        <section aria-label="Score" className="flex flex-col gap-3 bg-foreground p-4 text-background md:p-6">
          <div className="flex items-center justify-between">
            <StatusBadge status={m.status} />
            <span className="font-mono text-xs uppercase tracking-widest opacity-80">{m.period ?? (live ? 'No period set' : '')}</span>
          </div>
          <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-3">
            <span className="text-right text-lg font-bold uppercase leading-tight md:text-2xl">{m.home_team?.name ?? 'TBD'}</span>
            <span className="display px-2 text-6xl text-primary tabular-nums md:text-7xl" aria-live="polite" data-testid="console-score">
              {home}–{away}
            </span>
            <span className="text-lg font-bold uppercase leading-tight md:text-2xl">{m.away_team?.name ?? 'TBD'}</span>
          </div>
          {rules?.uses_clock && m.status !== 'scheduled' ? (
            <ClockBar m={m} seconds={clock ?? 0} busy={busy} controls={live} onRun={run} />
          ) : null}
        </section>

        {error ? <ErrorBar>{error}</ErrorBar> : null}
        {queue.error ? (
          <ErrorBar>
            {queue.error}{' '}
            <button type="button" className="underline" onClick={queue.clearError}>
              Dismiss
            </button>
          </ErrorBar>
        ) : null}

        {!m.can_score ? (
          <p className="border-2 border-foreground p-4 text-sm">You're not assigned to score this match. You can follow it here.</p>
        ) : !rules ? (
          <p className="border-2 border-foreground p-4 text-sm">
            Live scoring isn't available for {m.sport} yet. Enter the final result from{' '}
            <Link to="/scorer" className="underline">
              My matches
            </Link>
            .
          </p>
        ) : m.status === 'scheduled' ? (
          <Btn variant="primary" className="py-6 text-base" disabled={busy || !m.home_team || !m.away_team} onClick={() => run(() => matchesApi.start(m.id, m.version))}>
            <Play className="size-5" aria-hidden /> Start match
          </Btn>
        ) : live ? (
          <>
            <div className="grid grid-cols-2 gap-3">
              {(['home', 'away'] as const).map((side) => (
                <TeamPad key={side} name={teamOf(side)?.name ?? ''} kinds={rules.kinds} values={rules.values} onTap={(k, v) => tap(k, side, v)} />
              ))}
            </div>
            <PeriodBar m={m} onSet={(period) => record(rules.kinds.find((k) => k.kind === 'period')!, null, { period })} />
            <div className="flex flex-wrap gap-3">
              <Btn className="flex-1" disabled={busy || (!queue.pending.length && !lastStored)} onClick={undoLast}>
                <Undo2 className="size-4" aria-hidden /> Undo last
              </Btn>
              <ConfirmButton
                label="Finish match"
                icon={<Flag className="size-4" aria-hidden />}
                question={`Finish at ${home}–${away}? The organizer then confirms the result.`}
                confirmLabel="Yes, finish"
                disabled={busy || queue.pending.length > 0}
                onConfirm={() => run(() => matchesApi.finish(m.id, m.version))}
              />
            </div>
          </>
        ) : m.status === 'finished' ? (
          <div className="flex flex-col gap-3 border-2 border-foreground p-4">
            <p className="text-sm">
              <strong>Finished.</strong> The organizer confirms the result; then the bracket and standings update.
            </p>
            <Btn disabled={busy} onClick={() => run(() => matchesApi.start(m.id, m.version))}>
              <RotateCcw className="size-4" aria-hidden /> Reopen to fix events
            </Btn>
          </div>
        ) : (
          <p className="border-2 border-foreground p-4 text-sm">
            <strong>Final result confirmed.</strong> Corrections go through the organizer's result form.
          </p>
        )}

        <Timeline m={m} pending={queue.pending} />
      </Container>

      {picking ? (
        <PlayerSheet
          title={`${picking.kind.label} · ${teamOf(picking.side)?.name}`}
          players={playersOf(picking.side)}
          onPick={(player) => {
            record(picking.kind, picking.side, { player })
            setPicking(null)
          }}
          onClose={() => setPicking(null)}
        />
      ) : null}
    </Page>
  )
}

function SyncState({ connected, offline, pending }: { connected: boolean; offline: boolean; pending: number }) {
  if (offline || pending) {
    return (
      <span className={cn('flex items-center gap-1.5 px-2 py-1 font-bold', offline ? 'bg-primary text-primary-foreground' : 'bg-accent text-accent-foreground')} role="status">
        <CloudOff className="size-3.5" aria-hidden />
        {offline ? 'Offline' : 'Sending'}
        {pending ? ` · ${pending} waiting to send` : ''}
      </span>
    )
  }
  return (
    <span className="flex items-center gap-1.5 opacity-70" role="status">
      <Wifi className="size-3.5" aria-hidden /> {connected ? 'Live sync' : 'Connected'}
    </span>
  )
}

function TeamPad({
  name,
  kinds,
  values,
  onTap,
}: {
  name: string
  kinds: EventKindInfo[]
  values: number[]
  onTap: (kind: EventKindInfo, value?: number) => void
}) {
  const teamKinds = kinds.filter((k) => k.needs_team)
  return (
    <div className="flex flex-col gap-2">
      <span className="truncate font-mono text-xs font-bold uppercase tracking-widest">{name}</span>
      {teamKinds.flatMap((k) =>
        k.scores && values.length > 1
          ? values.map((v) => (
              <PadButton key={`${k.kind}-${v}`} strong onClick={() => onTap(k, v)} label={`+${v} for ${name}`}>
                +{v}
              </PadButton>
            ))
          : [
              <PadButton key={k.kind} strong={k.scores && !k.for_opponent} card={k.kind} onClick={() => onTap(k)} label={`${k.label} for ${name}`}>
                {k.label}
              </PadButton>,
            ],
      )}
    </div>
  )
}

function PadButton({ children, onClick, label, strong, card }: { children: ReactNode; onClick: () => void; label: string; strong?: boolean; card?: string }) {
  return (
    <button
      type="button"
      aria-label={label}
      onClick={onClick}
      className={cn(
        'flex min-h-14 items-center justify-center gap-2 border-2 border-foreground px-3 font-mono text-sm font-bold uppercase tracking-widest transition-colors active:scale-[0.98]',
        strong ? 'bg-foreground text-background hover:bg-primary hover:text-primary-foreground' : 'hover:bg-foreground hover:text-background',
      )}
    >
      {card === 'yellow' || card === 'red' ? (
        <span className={cn('h-4 w-3 rounded-[2px]', card === 'yellow' ? 'bg-yellow-400' : 'bg-red-600')} aria-hidden />
      ) : null}
      {children}
    </button>
  )
}

function PeriodBar({ m, onSet }: { m: MatchLive; onSet: (period: string) => void }) {
  const [text, setText] = useState('')
  const fixed = m.rules?.periods ?? []
  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (text.trim()) onSet(text.trim())
    setText('')
  }
  return (
    <section className="flex flex-col gap-2" aria-label="Period">
      <span className="font-mono text-xs uppercase tracking-widest opacity-70">Period</span>
      {fixed.length ? (
        <div className="flex flex-wrap gap-2">
          {fixed.map((p) => (
            <button
              key={p}
              type="button"
              aria-pressed={m.period === p}
              onClick={() => onSet(p)}
              className={cn(
                'border-2 border-foreground px-3 py-2 font-mono text-[11px] font-bold uppercase tracking-widest transition-colors hover:bg-foreground hover:text-background',
                m.period === p && 'bg-primary text-primary-foreground',
              )}
            >
              {p}
            </button>
          ))}
        </div>
      ) : (
        <form onSubmit={submit} className="flex gap-2">
          <input
            className={inputCls}
            value={text}
            maxLength={20}
            onChange={(e) => setText(e.target.value)}
            placeholder={m.rules?.key === 'esports' ? 'Map 2 · Ascent' : 'Q2, Set 3…'}
            aria-label="Period name"
          />
          <Btn type="submit" disabled={!text.trim()}>
            Set
          </Btn>
        </form>
      )}
    </section>
  )
}

function ClockBar({ m, seconds, busy, controls, onRun }: { m: MatchLive; seconds: number; busy: boolean; controls: boolean; onRun: (fn: () => Promise<MatchLive>) => Promise<void> }) {
  const [setting, setSetting] = useState(false)
  const [minutes, setMinutes] = useState('')
  const set = (e: FormEvent) => {
    e.preventDefault()
    const value = Number(minutes)
    if (!Number.isFinite(value) || value < 0) return
    setSetting(false)
    setMinutes('')
    void onRun(() => matchesApi.clock(m.id, { action: 'set', seconds: Math.round(value * 60) }, m.version))
  }
  return (
    <div className="flex flex-wrap items-center justify-center gap-2 border-t border-background/20 pt-3">
      <span className="flex items-center gap-2 font-mono text-2xl font-bold tabular-nums" data-testid="console-clock">
        <Timer className="size-5 text-primary" aria-hidden /> {formatMatchClock(seconds)}
      </span>
      {!controls ? null : m.clock_running ? (
        <Btn variant="primary" disabled={busy} onClick={() => onRun(() => matchesApi.clock(m.id, { action: 'stop' }, m.version))}>
          <Pause className="size-4" aria-hidden /> Stop clock
        </Btn>
      ) : (
        <Btn variant="primary" disabled={busy} onClick={() => onRun(() => matchesApi.clock(m.id, { action: 'start' }, m.version))}>
          <Play className="size-4" aria-hidden /> Start clock
        </Btn>
      )}
      {!controls ? null : setting ? (
        <form onSubmit={set} className="flex gap-2">
          <input
            className={cn(inputCls, 'w-24 border-background bg-foreground text-background')}
            inputMode="decimal"
            autoFocus
            value={minutes}
            onChange={(e) => setMinutes(e.target.value)}
            placeholder="45"
            aria-label="Clock minutes"
          />
          <Btn type="submit" variant="outline" className="border-background">
            Set
          </Btn>
        </form>
      ) : (
        <Btn variant="ghost" className="hover:bg-background/10" disabled={busy} onClick={() => setSetting(true)}>
          Set time
        </Btn>
      )}
    </div>
  )
}

function Timeline({ m, pending }: { m: MatchLive; pending: PendingEvent[] }) {
  const stored = [...m.events].reverse()
  if (!stored.length && !pending.length) return null
  return (
    <section className="flex flex-col gap-2" aria-label="Timeline">
      <h2 className="display border-b-2 border-foreground pb-1 text-3xl">Timeline</h2>
      <ol className="flex flex-col">
        {[...pending].reverse().map((p) => (
          <TimelineRow key={p.client_id} m={m} e={{ ...p, minute: p.minute ?? null, voided: false }} waiting />
        ))}
        {stored.map((e) => (
          <TimelineRow key={e.id} m={m} e={e} />
        ))}
      </ol>
    </section>
  )
}

type Row = Pick<MatchEvent, 'kind' | 'minute' | 'voided'> & { team_id?: number | null; player_name?: string | null; player_id?: number | null; value?: number; period?: string | null }

function TimelineRow({ m, e, waiting }: { m: MatchLive; e: Row; waiting?: boolean }) {
  const player = e.player_name ?? [...m.home_players, ...m.away_players].find((p) => p.id === e.player_id)?.name
  const isPeriod = e.kind === 'period'
  return (
    <li className={cn('flex items-center gap-3 border-b border-foreground/15 py-2.5 text-sm', e.voided && 'opacity-40', waiting && 'opacity-60')}>
      <span className="w-10 shrink-0 font-mono text-xs tabular-nums opacity-70">{e.minute != null ? `${e.minute}′` : ''}</span>
      <span className={cn('flex-1', e.voided && 'line-through')}>
        {isPeriod ? (
          <strong className="uppercase">{e.period}</strong>
        ) : (
          <>
            <strong>{kindLabel(m.rules, e.kind)}</strong>
            {e.value && e.value > 1 ? ` +${e.value}` : ''} · {teamName(m, e.team_id)}
            {player ? ` · ${player}` : ''}
          </>
        )}
      </span>
      {waiting ? <span className="font-mono text-[10px] uppercase tracking-widest">waiting to send</span> : null}
      {e.voided ? <span className="font-mono text-[10px] uppercase tracking-widest">undone</span> : null}
    </li>
  )
}

function PlayerSheet({ title, players, onPick, onClose }: { title: string; players: RosterPlayer[]; onPick: (p: RosterPlayer | null) => void; onClose: () => void }) {
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-foreground/60 md:items-center" role="dialog" aria-modal="true" aria-label={title} onClick={onClose}>
      <div className="flex max-h-[80vh] w-full max-w-md flex-col gap-3 overflow-y-auto bg-background p-4" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between">
          <span className="font-mono text-xs font-bold uppercase tracking-widest">{title}</span>
          <button type="button" aria-label="Cancel" onClick={onClose} className="hover:text-primary">
            <X className="size-5" aria-hidden />
          </button>
        </div>
        <div className="grid grid-cols-2 gap-2">
          {players.map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => onPick(p)}
              className="flex min-h-12 items-center gap-2 border-2 border-foreground px-3 text-left text-sm font-bold transition-colors hover:bg-foreground hover:text-background"
            >
              {p.jersey_number != null ? <span className="font-mono text-xs opacity-70">#{p.jersey_number}</span> : null}
              {p.name}
            </button>
          ))}
        </div>
        <Btn onClick={() => onPick(null)}>Don't know / skip</Btn>
      </div>
    </div>
  )
}
