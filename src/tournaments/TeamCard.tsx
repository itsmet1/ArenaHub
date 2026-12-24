import { useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { Check, ChevronDown, CornerUpLeft, X } from 'lucide-react'
import { teamsApi, type Team } from '@/lib/api'
import { cn } from '@/lib/utils'
import { StatusBadge } from '@/app/kit'
import { Btn, ErrorBar, inputCls } from '@/app/ui'

export function TeamCard({ team, canReview, onChange }: { team: Team; canReview: boolean; onChange: () => void }) {
  const [open, setOpen] = useState(canReview && team.status === 'pending')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const decide = async (decision: 'approved' | 'rejected' | 'changes_requested') => {
    setBusy(true)
    setError(null)
    try {
      await teamsApi.review(team.id, decision, note.trim() || null)
      setNote('')
      onChange()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <li className={cn('border-2 border-foreground', team.status === 'rejected' && 'opacity-60')}>
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full flex-wrap items-center justify-between gap-4 px-4 py-4 text-left transition-colors hover:bg-foreground/5 md:px-6"
      >
        <span className="flex flex-col gap-1">
          <span className="display text-3xl md:text-4xl">{team.name}</span>
          <span className="font-mono text-[10px] uppercase tracking-widest opacity-60">
            {team.group_label ? `Group ${team.group_label} · ` : ''}Captain {team.captain.name} · {team.players.length} players
          </span>
        </span>
        <span className="flex items-center gap-3">
          <StatusBadge status={team.status} />
          <ChevronDown className={cn('size-5 transition-transform', open && 'rotate-180')} aria-hidden />
        </span>
      </button>

      <AnimatePresence initial={false}>
        {open ? (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            className="overflow-hidden"
          >
            <div className="flex flex-col gap-5 border-t-2 border-foreground px-4 py-5 md:px-6">
              {team.review_note ? (
                <p className="border-l-4 border-accent pl-3 text-sm">
                  <span className="font-mono text-[10px] uppercase tracking-widest opacity-60">Organizer note · </span>
                  {team.review_note}
                </p>
              ) : null}
              <ol className="grid gap-px bg-foreground/15 sm:grid-cols-2 lg:grid-cols-3">
                {team.players.map((p, i) => (
                  <li key={p.id} className="flex items-center gap-3 bg-background px-3 py-2">
                    <span className="w-8 font-mono text-xs text-primary-ink">
                      {p.jersey_number != null ? `#${p.jersey_number}` : String(i + 1).padStart(2, '0')}
                    </span>
                    <span className="font-semibold">{p.name}</span>
                    {p.position ? <span className="ml-auto font-mono text-[10px] uppercase opacity-60">{p.position}</span> : null}
                  </li>
                ))}
              </ol>
              {canReview ? (
                <div className="flex flex-col gap-3">
                  <input
                    className={inputCls}
                    value={note}
                    maxLength={500}
                    onChange={(e) => setNote(e.target.value)}
                    placeholder="Optional note to the captain"
                    aria-label="Note to the captain"
                  />
                  <div className="flex flex-wrap gap-2">
                    <Btn variant="solid" disabled={busy || team.status === 'approved'} onClick={() => decide('approved')}>
                      <Check className="size-4" aria-hidden /> Approve
                    </Btn>
                    <Btn disabled={busy || team.status === 'changes_requested'} onClick={() => decide('changes_requested')}>
                      <CornerUpLeft className="size-4" aria-hidden /> Request changes
                    </Btn>
                    <Btn
                      variant="ghost"
                      className="text-primary-ink"
                      disabled={busy || team.status === 'rejected'}
                      onClick={() => decide('rejected')}
                    >
                      <X className="size-4" aria-hidden /> Reject
                    </Btn>
                  </div>
                  {error ? <ErrorBar>{error}</ErrorBar> : null}
                </div>
              ) : null}
            </div>
          </motion.div>
        ) : null}
      </AnimatePresence>
    </li>
  )
}
