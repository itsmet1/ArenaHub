import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Clapperboard, Play, Settings2, Trophy } from 'lucide-react'
import { api, ApiError, type Recording } from '@/lib/api'
import { useLiveTopics } from '@/lib/realtime'
import { cn } from '@/lib/utils'
import { Player } from '../Player'
import { CopyField, ErrorBar, Page, Tag, formatDuration, timeAgo, useNow, usePoll } from '@/app/ui'

export function Watch() {
  const { slug = '' } = useParams()
  const { data: channel, error, refresh } = usePoll(() => api.getChannel(slug), 3000, [slug], [`channel:${slug}`])
  // The linked fixture's confirmed result replaces the overlay score as soon as it is entered.
  useLiveTopics([channel?.match && `tournament:${channel.match.tournament_id}`], refresh)
  const [recordings, setRecordings] = useState<Recording[] | null>(null)
  const [vod, setVod] = useState<Recording | null>(null)
  const now = useNow(1000)

  const wasLive = channel?.status.live
  useEffect(() => {
    // refresh the replay list on load and whenever a broadcast ends
    api.recordings(slug).then(setRecordings, () => setRecordings([]))
  }, [slug, wasLive])

  useEffect(() => {
    if (channel) document.title = `${channel.status.live ? '● ' : ''}${channel.title} — ArenaHub`
  }, [channel])

  if (error instanceof ApiError && error.status === 404) {
    return (
      <Page>
        <div className="mx-auto flex max-w-[1600px] flex-col items-start gap-6 px-4 py-20 md:px-8">
          <Tag>404</Tag>
          <h1 className="display text-7xl md:text-9xl">No such channel</h1>
          <Link to="/live" className="border-2 border-foreground px-6 py-3 font-mono text-xs font-bold uppercase tracking-widest hover:bg-foreground hover:text-background">
            All streams
          </Link>
        </div>
      </Page>
    )
  }

  const st = channel?.status
  const uptime = st?.live && st.since ? formatDuration((now - new Date(st.since).getTime()) / 1000) : null

  return (
    <Page>
      <div className="mx-auto flex max-w-[1600px] flex-col gap-6 px-4 py-8 md:px-8">
        {error && !channel ? <ErrorBar>{error.message}</ErrorBar> : null}

        <div className="flex flex-wrap items-end justify-between gap-4">
          <div className="flex flex-col gap-3">
            <Tag>
              {channel ? `${channel.sport} · ${st?.live ? 'On air' : 'Off air'} · by ${channel.owner.name}` : 'Loading'}
            </Tag>
            <h1 className="display text-5xl md:text-7xl">{channel?.title ?? '—'}</h1>
            {channel?.match ? (
              <Link
                to={`/tournaments/${channel.match.tournament_id}?tab=fixtures`}
                className="flex w-fit items-center gap-2 font-mono text-xs font-bold uppercase tracking-widest hover:text-primary-ink"
              >
                <Trophy className="size-4" aria-hidden />
                {channel.match.home_team} vs {channel.match.away_team} · {channel.match.round_name} · {channel.match.tournament_name}
              </Link>
            ) : null}
          </div>
          {channel?.can_manage ? (
            <Link
              to={`/studio/${slug}`}
              className="flex items-center gap-2 border-2 border-foreground px-4 py-3 font-mono text-xs font-bold uppercase tracking-widest transition-colors hover:bg-foreground hover:text-background"
            >
              <Settings2 className="size-4" aria-hidden /> Open studio
            </Link>
          ) : null}
        </div>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="lg:col-span-8">
            {channel ? (
              <Player channel={channel} vod={vod} onExitVod={() => setVod(null)} />
            ) : (
              <div className="aspect-video w-full animate-pulse border-2 border-foreground bg-foreground/10" />
            )}
            {channel?.description ? <p className="mt-4 max-w-3xl whitespace-pre-line leading-relaxed opacity-80">{channel.description}</p> : null}
          </div>

          <aside className="flex flex-col gap-4 lg:col-span-4">
            <div className="flex flex-col gap-4 bg-foreground p-5 text-background">
              <span className="font-mono text-xs uppercase tracking-widest opacity-60">Broadcast</span>
              <dl className="grid grid-cols-2 gap-px bg-background/15">
                <Stat label="Status" value={st?.live ? 'Live' : 'Off air'} accent={st?.live} />
                <Stat label="Watching" value={st?.live ? st.viewers.toLocaleString() : '—'} />
                <Stat label="Uptime" value={uptime ?? '—'} />
                <Stat label="Last live" value={st?.live ? 'Now' : timeAgo(channel?.last_live_at ?? null, now)} />
                <Stat label="Video" value={st?.video_codec ?? '—'} />
                <Stat label="Audio" value={st?.audio_codec ?? '—'} />
              </dl>
              {st?.recording ? (
                <span className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-widest text-primary-ink">
                  <span className="size-2 animate-blink rounded-full bg-primary" aria-hidden /> Recording for replay
                </span>
              ) : null}
            </div>

            <div className="flex flex-col gap-3 border-2 border-foreground p-5">
              <span className="flex items-center gap-2 font-mono text-xs uppercase tracking-widest">
                <Clapperboard className="size-4" aria-hidden /> Replays
              </span>
              {recordings === null ? (
                <span className="font-mono text-xs opacity-60">Loading…</span>
              ) : recordings.length === 0 ? (
                <span className="text-sm opacity-60">
                  {channel?.record ? 'Past broadcasts will appear here.' : 'Recording is off for this channel.'}
                </span>
              ) : (
                <ul className="flex max-h-80 flex-col overflow-y-auto">
                  {recordings.map((r) => {
                    const active = vod?.start === r.start
                    return (
                      <li key={r.start}>
                        <button
                          type="button"
                          onClick={() => setVod(r)}
                          aria-pressed={active}
                          className={cn(
                            'flex w-full items-center justify-between gap-3 border-b-2 border-foreground/15 px-2 py-3 text-left font-mono text-sm transition-colors hover:bg-foreground hover:text-background',
                            active && 'bg-primary text-primary-foreground',
                          )}
                        >
                          <span className="flex items-center gap-3">
                            <Play className="size-4" aria-hidden />
                            {new Date(r.start).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}
                          </span>
                          <span className="opacity-70">{formatDuration(r.duration)}</span>
                        </button>
                      </li>
                    )
                  })}
                </ul>
              )}
            </div>

            <div className="border-2 border-foreground p-5">
              <CopyField label="Share this stream" value={typeof window !== 'undefined' ? window.location.href : ''} />
            </div>
          </aside>
        </div>
      </div>
    </Page>
  )
}

function Stat({ label, value, accent }: { label: string; value: string; accent?: boolean }) {
  return (
    <div className="flex flex-col gap-1 bg-foreground p-3">
      <dt className="font-mono text-[10px] uppercase tracking-widest opacity-60">{label}</dt>
      <dd className={cn('display text-3xl', accent && 'text-primary-ink')}>{value}</dd>
    </div>
  )
}
