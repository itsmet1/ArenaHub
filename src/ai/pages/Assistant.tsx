import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { Bot, Info, LoaderCircle, RefreshCw, Send, UserRound } from 'lucide-react'
import { RequireUser } from '@/app/Gate'
import { Btn, ErrorBar, Field, Page, Tag } from '@/app/ui'
import { useAiEnabled } from '@/ai/useAiEnabled'
import { aiApi, ApiError, can, tournamentsApi, type AIContext, type AIContextCategory, type Tournament, type User } from '@/lib/api'
import { useAuth } from '@/lib/auth'

const MAX_MESSAGE_CHARS = 2000

const GENERAL_PROMPTS = [
  'Which tournaments are open for registration?',
  'Explain the difference between league and knockout formats.',
  'What should I consider when planning a tournament?',
]
const TOURNAMENT_PROMPTS = [
  'Write a short recap of the latest results.',
  'Who is in the lead, and what decides it?',
  'Draft an announcement for the next matches.',
]

type Message = {
  id: number
  role: 'user' | 'assistant'
  content: string
  /** User messages: what was sent along, for the retry and for the reader. */
  context?: AIContext
  sources?: string
  model?: string
  error?: string
}

function dataOptions(user: User | null): { category: AIContextCategory; label: string }[] {
  return [
    { category: 'public_tournaments' as const, label: 'Public tournaments', show: true },
    { category: 'owned_tournaments' as const, label: 'My tournaments', show: can.organize(user) },
    { category: 'assigned_scorer_matches' as const, label: 'Matches I score', show: can.score(user) },
  ].filter((o) => o.show)
}

function errorText(error: unknown) {
  return error instanceof ApiError ? error.message : 'The assistant could not answer. Please try again.'
}

export function Assistant() {
  const { user } = useAuth()
  return (
    <RequireUser>
      <AssistantPage key={user?.id} user={user} />
    </RequireUser>
  )
}

function AssistantPage({ user }: { user: User | null }) {
  const enabled = useAiEnabled(!!user)
  return (
    <Page>
      <div className="mx-auto flex max-w-5xl flex-col gap-6 px-4 py-8 md:px-8 md:py-10">
        <header className="flex flex-col gap-3 border-b-2 border-foreground pb-6">
          <Tag>Assistant</Tag>
          <h1 className="text-4xl font-black tracking-tight md:text-5xl">
            ArenaHub <span className="text-primary-ink">AI</span>
          </h1>
          <p className="max-w-2xl text-sm leading-relaxed md:text-base">
            Ask about a tournament, get a recap, or draft an announcement. The assistant only reads: it can&apos;t
            change a score, a team or a tournament.
          </p>
        </header>
        {enabled === null ? (
          <p role="status" className="font-mono text-sm">Loading…</p>
        ) : enabled ? (
          <Chat user={user} />
        ) : (
          <p className="border-2 border-foreground p-6">The AI assistant is switched off on this server.</p>
        )}
      </div>
    </Page>
  )
}

function Chat({ user }: { user: User | null }) {
  const [messages, setMessages] = useState<Message[]>([])
  const [draft, setDraft] = useState('')
  const [pending, setPending] = useState(false)
  const [tournaments, setTournaments] = useState<Tournament[]>([])
  const [listFailed, setListFailed] = useState(false)
  const [tournamentId, setTournamentId] = useState<number | null>(null)
  const [categories, setCategories] = useState<AIContextCategory[]>(['public_tournaments'])
  const composer = useRef<HTMLTextAreaElement>(null)
  const transcript = useRef<HTMLDivElement>(null)
  const nextId = useRef(0)
  const inFlight = useRef(false)
  const options = dataOptions(user)

  useEffect(() => {
    let active = true
    tournamentsApi.list().then(
      (list) => active && setTournaments(list),
      () => active && setListFailed(true),
    )
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    transcript.current?.scrollTo({ top: transcript.current.scrollHeight })
  }, [messages, pending])

  const send = async (content: string, context: AIContext, sources: string, retryId?: number) => {
    if (inFlight.current) return
    inFlight.current = true
    setPending(true)
    const id = retryId ?? nextId.current++
    setMessages((all) =>
      retryId === undefined
        ? [...all, { id, role: 'user', content, context, sources }]
        : all.map((m) => (m.id === id ? { ...m, error: undefined } : m)),
    )
    try {
      const answer = await aiApi.chat({ message: content, context })
      const reply: Message = { id: nextId.current++, role: 'assistant', content: answer.reply, model: answer.model }
      // Right under its question, also when an older question was retried.
      setMessages((all) => all.flatMap((m) => (m.id === id ? [m, reply] : [m])))
    } catch (error) {
      setMessages((all) => all.map((m) => (m.id === id ? { ...m, error: errorText(error) } : m)))
    } finally {
      inFlight.current = false
      setPending(false)
    }
  }

  const submit = () => {
    const content = draft.trim()
    if (!content || pending) return
    const chosen = tournaments.find((t) => t.id === tournamentId)
    const sources = [chosen?.name, ...options.filter((o) => categories.includes(o.category)).map((o) => o.label)]
      .filter(Boolean)
      .join(', ')
    setDraft('')
    void send(content, { categories, tournament_id: tournamentId }, sources || 'none')
  }

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      submit()
    }
  }

  return (
    <section aria-label="Conversation with ArenaHub AI" className="border-2 border-foreground bg-white/60">
      <div
        ref={transcript}
        role="log"
        aria-label="Messages"
        aria-busy={pending}
        tabIndex={0}
        className="h-[min(52vh,36rem)] min-h-[320px] overflow-y-auto px-4 py-5 focus-visible:outline-2 focus-visible:outline-accent md:px-6"
      >
        {messages.length === 0 ? (
          <div className="flex min-h-full flex-col items-center justify-center gap-5 text-center">
            <Bot className="size-10 text-accent" aria-hidden />
            <h2 className="text-xl font-bold">What would you like to know?</h2>
            <ul className="flex w-full max-w-2xl flex-col gap-2 sm:flex-row sm:justify-center">
              {(tournamentId ? TOURNAMENT_PROMPTS : GENERAL_PROMPTS).map((prompt) => (
                <li key={prompt} className="flex sm:flex-1">
                  <button
                    type="button"
                    onClick={() => {
                      setDraft(prompt)
                      composer.current?.focus()
                    }}
                    className="w-full border border-foreground/40 bg-background px-4 py-3 text-left text-sm transition-colors hover:border-accent"
                  >
                    {prompt}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="flex flex-col gap-5">
            {messages.map((m) => (
              <article key={m.id} className={`flex min-w-0 gap-3 ${m.role === 'user' ? 'flex-row-reverse' : ''}`}>
                <span className="flex size-9 shrink-0 items-center justify-center border border-foreground/40">
                  {m.role === 'user' ? <UserRound className="size-5" aria-hidden /> : <Bot className="size-5" aria-hidden />}
                </span>
                <div className="flex min-w-0 max-w-[85%] flex-col gap-2">
                  <div className={`px-4 py-3 ${m.role === 'user' ? 'bg-foreground text-background' : 'border-l-4 border-accent bg-background'}`}>
                    <p className="mb-1 font-mono text-xs font-bold uppercase tracking-widest">
                      {m.role === 'user' ? 'You' : 'ArenaHub AI'}
                    </p>
                    <p className="whitespace-pre-wrap text-sm leading-relaxed [overflow-wrap:anywhere]">{m.content}</p>
                    <p className="mt-2 font-mono text-xs [overflow-wrap:anywhere]">
                      {m.role === 'user' ? `Data sent: ${m.sources}` : `Written by ${m.model}. Check it before you share it.`}
                    </p>
                  </div>
                  {m.error ? (
                    <ErrorBar>
                      <span className="flex flex-wrap items-center justify-between gap-3">
                        {m.error}
                        <button
                          type="button"
                          disabled={pending}
                          onClick={() => void send(m.content, m.context ?? {}, m.sources ?? 'none', m.id)}
                          className="inline-flex items-center gap-2 border border-foreground px-3 py-2 uppercase disabled:opacity-50"
                        >
                          <RefreshCw className="size-3.5" aria-hidden /> Retry
                        </button>
                      </span>
                    </ErrorBar>
                  ) : null}
                </div>
              </article>
            ))}
            {pending ? (
              <p role="status" className="flex items-center gap-2 text-sm">
                <LoaderCircle className="size-4 animate-spin text-accent" aria-hidden /> Thinking… this can take up to a minute.
              </p>
            ) : null}
          </div>
        )}
      </div>

      <form
        onSubmit={(event: FormEvent) => {
          event.preventDefault()
          submit()
        }}
        className="flex flex-col gap-4 border-t-2 border-foreground bg-background p-4 md:p-6"
      >
        <Field label="Ask about a tournament">
          <select
            value={tournamentId ?? ''}
            onChange={(event) => setTournamentId(event.target.value ? Number(event.target.value) : null)}
            className="w-full min-w-0 border-2 border-foreground bg-background px-3 py-3"
          >
            <option value="">No particular one</option>
            {tournaments.map((t) => (
              <option key={t.id} value={t.id}>{t.name}</option>
            ))}
          </select>
        </Field>
        {listFailed ? <p role="alert" className="text-sm">The tournament list didn&apos;t load. Reload the page to choose one.</p> : null}
        <fieldset className="flex flex-wrap gap-x-6 gap-y-2">
          <legend className="mb-2 font-mono text-xs uppercase tracking-widest">Also send</legend>
          {options.map((o) => (
            <label key={o.category} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={categories.includes(o.category)}
                onChange={(event) => {
                  const on = event.target.checked
                  setCategories((all) => (on ? [...all, o.category] : all.filter((c) => c !== o.category)))
                }}
                className="size-4 accent-accent"
              />
              {o.label}
            </label>
          ))}
        </fieldset>
        <Field label="Your question">
          <textarea
            ref={composer}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={onKeyDown}
            rows={3}
            maxLength={MAX_MESSAGE_CHARS}
            className="w-full resize-y border-2 border-foreground bg-background px-3 py-3 text-sm leading-relaxed"
          />
        </Field>
        <div className="flex flex-wrap items-center justify-between gap-4">
          <p className="flex max-w-xl items-start gap-2 text-xs leading-relaxed">
            <Info className="mt-0.5 size-4 shrink-0" aria-hidden />
            Each question stands alone: the assistant doesn&apos;t remember earlier ones. It can be wrong, so official
            results are the ones on the tournament page.
          </p>
          <Btn variant="primary" type="submit" disabled={!draft.trim() || pending}>
            <Send className="size-4" aria-hidden /> {pending ? 'Sending…' : 'Send'}
          </Btn>
        </div>
      </form>
    </section>
  )
}
