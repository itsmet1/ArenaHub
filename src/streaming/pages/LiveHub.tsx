import { Link } from 'react-router-dom'
import { motion } from 'motion/react'
import { ArrowUpRight, Radio } from 'lucide-react'
import { api, type Channel } from '@/lib/api'
import { manageTokens } from '@/lib/manageTokens'
import { cn } from '@/lib/utils'
import { ErrorBar, LiveBadge, Page, SPORT_IMAGE, Tag, ViewerBadge, timeAgo, usePoll, useNow } from '../ui'

export function LiveHub() {
  const { data, error } = usePoll(api.listChannels, 5000)
  const now = useNow(30000)
  const channels = data ?? []
  const liveCount = channels.filter((c) => c.status.live).length
  const mediaDown = channels.some((c) => c.status.media_server === 'unreachable')

  return (
    <Page>
      <section className="relative overflow-hidden border-b-2 border-foreground">
        <div className="grid-lines pointer-events-none absolute inset-0 text-foreground" aria-hidden />
        <div className="relative mx-auto flex max-w-[1600px] flex-col gap-8 px-4 pb-14 pt-12 md:px-8">
          <div className="flex flex-wrap items-center justify-between gap-4 font-mono text-xs uppercase tracking-widest">
            <span>ArenaHub broadcast</span>
            <span className="flex items-center gap-2">
              <span className={cn('size-2 rounded-full', liveCount ? 'animate-blink bg-primary' : 'bg-muted')} aria-hidden />
              {liveCount} on air now
            </span>
          </div>
          <div className="flex flex-col gap-6 md:flex-row md:items-end md:justify-between">
            <h1 className="display overflow-hidden text-[22vw] md:text-[12vw]">
              <motion.span
                className="block"
                initial={{ y: '100%' }}
                animate={{ y: 0 }}
                transition={{ duration: 0.8, ease: [0.16, 1, 0.3, 1] }}
              >
                On <span className="text-primary">Air</span>
              </motion.span>
            </h1>
            <div className="flex max-w-sm flex-col gap-5">
              <p className="text-pretty leading-relaxed opacity-80">
                Matches streamed straight through ArenaHub. Under a second behind the pitch, with the official score on
                top. No YouTube, no Twitch, no link hunting.
              </p>
              <Link
                to="/live/new"
                className="clip-slash flex w-fit items-center gap-2 bg-foreground px-6 py-4 font-mono text-sm font-bold uppercase tracking-widest text-background transition-colors hover:bg-primary hover:text-primary-foreground"
              >
                <Radio className="size-4" aria-hidden /> Start a broadcast
              </Link>
            </div>
          </div>
        </div>
      </section>

      <section className="mx-auto flex max-w-[1600px] flex-col gap-6 px-4 py-14 md:px-8">
        {error ? <ErrorBar>{error.message}</ErrorBar> : null}
        {mediaDown && !error ? <ErrorBar>Media server unreachable. Streams can't be played right now.</ErrorBar> : null}

        <div className="flex items-end justify-between gap-4">
          <Tag>Channels · {channels.length}</Tag>
        </div>

        {data && channels.length === 0 ? (
          <div className="flex flex-col items-start gap-4 border-2 border-dashed border-foreground p-10">
            <span className="display text-5xl md:text-7xl">Nothing on yet</span>
            <p className="max-w-md opacity-70">Create a channel, point OBS at it or go live from this browser.</p>
            <Link
              to="/live/new"
              className="border-2 border-foreground px-6 py-3 font-mono text-xs font-bold uppercase tracking-widest transition-colors hover:bg-foreground hover:text-background"
            >
              Create the first channel
            </Link>
          </div>
        ) : null}

        <ul className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {channels.map((c, i) => (
            <motion.li
              key={c.slug}
              initial={{ opacity: 0, y: 24 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5, delay: Math.min(i, 8) * 0.05, ease: [0.16, 1, 0.3, 1] }}
            >
              <ChannelCard c={c} now={now} />
            </motion.li>
          ))}
        </ul>
      </section>
    </Page>
  )
}

function ChannelCard({ c, now }: { c: Channel; now: number }) {
  const live = c.status.live
  const mine = Boolean(manageTokens.get(c.slug))
  const sb = c.scoreboard
  return (
    <article className="group relative flex h-full flex-col border-2 border-foreground bg-background transition-colors hover:bg-foreground hover:text-background">
      <Link to={`/live/${c.slug}`} className="absolute inset-0 z-10" aria-label={`Watch ${c.title}`} />
      <div className="relative aspect-video overflow-hidden border-b-2 border-foreground bg-foreground">
        <img
          src={SPORT_IMAGE[c.sport]}
          alt=""
          aria-hidden
          className={cn(
            'size-full object-cover transition duration-700 group-hover:scale-105',
            live ? 'grayscale-0' : 'grayscale contrast-125 opacity-60',
          )}
        />
        {live ? <div className="absolute inset-0 bg-primary opacity-20 mix-blend-multiply" aria-hidden /> : null}
        <div className="absolute left-3 top-3 flex gap-2">
          <LiveBadge live={live} />
          {live ? <ViewerBadge count={c.status.viewers} /> : null}
        </div>
        {sb.home_team && sb.away_team ? (
          <div className="absolute inset-x-0 bottom-0 flex items-center justify-between bg-foreground/85 px-3 py-2 font-mono text-sm font-bold uppercase text-background">
            <span className="truncate">{sb.home_team}</span>
            <span className="px-2 text-primary">
              {sb.home_score}–{sb.away_score}
            </span>
            <span className="truncate text-right">{sb.away_team}</span>
          </div>
        ) : null}
      </div>
      <div className="flex flex-1 flex-col gap-3 p-4">
        <span className="font-mono text-[10px] uppercase tracking-widest opacity-60">
          {c.sport} · {live ? 'Streaming now' : `Last live ${timeAgo(c.last_live_at, now)}`}
        </span>
        <h2 className="display text-4xl">{c.title}</h2>
        <div className="mt-auto flex items-center justify-between pt-2 font-mono text-xs font-bold uppercase tracking-widest">
          <span className="flex items-center gap-1">
            Watch <ArrowUpRight className="size-4 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5" aria-hidden />
          </span>
          {mine ? (
            <Link to={`/studio/${c.slug}`} className="relative z-20 bg-primary px-2 py-1 text-primary-foreground hover:bg-background hover:text-foreground">
              Studio
            </Link>
          ) : null}
        </div>
      </div>
    </article>
  )
}
