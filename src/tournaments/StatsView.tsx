import type { Tournament, TournamentStats } from '@/lib/api'
import { Empty } from '@/app/kit'

const UNIT_TITLE: Record<string, string> = { goals: 'Top scorers', points: 'Top scorers', maps: 'Most maps won' }

/** Top scorers and cards, worked out from the events scorers record live. */
export function StatsView({ data, tournament }: { data: TournamentStats; tournament: Tournament }) {
  if (!data.score_unit) {
    return (
      <Empty title="No player stats for this sport yet">
        {tournament.sport} results are entered as final scores, so there are no goals or points to count per player.
      </Empty>
    )
  }
  if (!data.matches_with_events) {
    return (
      <Empty title="No stats yet">
        They fill in as scorers record matches live: every goal with its scorer{data.score_unit === 'goals' ? ' and every card' : ''} counts.
      </Empty>
    )
  }
  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <section className="flex flex-col border-2 border-foreground lg:col-span-2" aria-label={UNIT_TITLE[data.score_unit] ?? 'Top scorers'}>
        <div className="flex items-center justify-between border-b-2 border-foreground bg-foreground px-4 py-3 text-background">
          <span className="font-mono text-xs uppercase tracking-widest">{UNIT_TITLE[data.score_unit] ?? 'Top scorers'}</span>
          <span className="font-mono text-xs uppercase tracking-widest opacity-70">
            From {data.matches_with_events} match{data.matches_with_events === 1 ? '' : 'es'} scored live
          </span>
        </div>
        {data.top_scorers.length ? (
          <ol className="flex flex-col">
            {data.top_scorers.map((p, i) => (
              <li key={`${p.team_id}-${p.player_name}`} className="grid grid-cols-[2rem_1fr_auto] items-center gap-3 border-b border-foreground/15 px-4 py-3">
                <span className="display text-2xl opacity-60">{i + 1}</span>
                <span className="flex flex-col">
                  <span className="font-bold">{p.player_name}</span>
                  <span className="font-mono text-[10px] uppercase tracking-widest opacity-60">
                    {p.team_name} · {p.matches} match{p.matches === 1 ? '' : 'es'}
                  </span>
                </span>
                <span className="display text-3xl text-primary-ink">
                  {p.value}
                  <span className="ml-1 font-mono text-xs uppercase text-foreground opacity-60">{data.score_unit}</span>
                </span>
              </li>
            ))}
          </ol>
        ) : (
          <p className="p-4 text-sm opacity-70">No {data.score_unit} with a named player yet.</p>
        )}
      </section>

      {data.score_unit === 'goals' ? (
        <section className="flex flex-col border-2 border-foreground" aria-label="Cards">
          <div className="border-b-2 border-foreground bg-foreground px-4 py-3 font-mono text-xs uppercase tracking-widest text-background">
            Cards
          </div>
          {data.cards.length ? (
            <ul className="flex flex-col">
              {data.cards.map((c) => (
                <li key={c.team_id} className="flex items-center justify-between gap-3 border-b border-foreground/15 px-4 py-3">
                  <span className="font-bold uppercase">{c.team_name}</span>
                  <span className="flex items-center gap-3 font-mono text-sm font-bold">
                    <span className="flex items-center gap-1.5" aria-label={`${c.yellow} yellow`}>
                      <span className="h-4 w-3 rounded-[2px] bg-yellow-400" aria-hidden /> {c.yellow}
                    </span>
                    <span className="flex items-center gap-1.5" aria-label={`${c.red} red`}>
                      <span className="h-4 w-3 rounded-[2px] bg-red-600" aria-hidden /> {c.red}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="p-4 text-sm opacity-70">No cards shown yet.</p>
          )}
        </section>
      ) : null}
    </div>
  )
}
