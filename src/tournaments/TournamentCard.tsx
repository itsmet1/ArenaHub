import { Link } from 'react-router-dom'
import { ArrowUpRight, MapPin } from 'lucide-react'
import { FORMAT_LABEL, sportLabel, type Tournament } from '@/lib/api'
import { cn } from '@/lib/utils'
import { StatusBadge, formatDate } from '@/app/kit'
import { SPORT_IMAGE } from '@/app/ui'
import { followersLabel } from './FollowButton'

export function sportImage(t: Pick<Tournament, 'sport' | 'category'>) {
  if (t.category === 'esports') return SPORT_IMAGE.esports
  if (t.sport.toLowerCase() === 'cricket') return SPORT_IMAGE.cricket
  return SPORT_IMAGE.football
}

export function TournamentCard({ t }: { t: Tournament }) {
  const active = t.status === 'in_progress' || t.status === 'registration_open'
  const fill = Math.min(100, Math.round((t.approved_teams / t.max_teams) * 100))
  return (
    <article className="group relative flex h-full flex-col border-2 border-foreground bg-background transition-colors hover:bg-foreground hover:text-background">
      <Link to={`/tournaments/${t.id}`} className="absolute inset-0 z-10" aria-label={`Open ${t.name}`} />
      <div className="relative aspect-[16/9] overflow-hidden border-b-2 border-foreground bg-foreground">
        <img
          src={sportImage(t)}
          alt=""
          aria-hidden
          className={cn(
            'size-full object-cover transition duration-700 group-hover:scale-105',
            active ? 'grayscale-0' : 'opacity-60 grayscale contrast-125',
          )}
        />
        <div className="absolute left-3 top-3">
          <StatusBadge status={t.status} className={t.status === 'registration_closed' || t.status === 'draft' ? 'bg-background text-foreground' : ''} />
        </div>
        <span className="absolute bottom-3 left-3 bg-foreground px-2 py-1 font-mono text-[10px] uppercase tracking-widest text-background">
          {FORMAT_LABEL[t.format]}
        </span>
      </div>
      <div className="flex flex-1 flex-col gap-3 p-4">
        <span className="font-mono text-[10px] uppercase tracking-widest opacity-60">
          {t.category} · {sportLabel(t.sport)} · {t.organizer.name}
        </span>
        <h2 className="display text-4xl">{t.name}</h2>
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm opacity-80">
          <span>
            {formatDate(t.start_date)}
            {t.end_date ? ` → ${formatDate(t.end_date)}` : ''}
          </span>
          {t.venue ? (
            <span className="flex items-center gap-1">
              <MapPin className="size-3.5" aria-hidden /> {t.venue}
            </span>
          ) : null}
        </div>
        <div className="mt-auto flex flex-col gap-2 pt-2">
          <div className="flex items-center justify-between font-mono text-xs uppercase tracking-widest">
            <span>
              {t.approved_teams}/{t.max_teams} teams
              {t.followers ? <span className="opacity-70"> · {followersLabel(t.followers)}</span> : null}
            </span>
            <ArrowUpRight
              className="size-4 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5"
              aria-hidden
            />
          </div>
          <div className="h-1.5 bg-foreground/15 group-hover:bg-background/20" aria-hidden>
            <div className="h-full bg-primary" style={{ width: `${fill}%` }} />
          </div>
        </div>
      </div>
    </article>
  )
}
