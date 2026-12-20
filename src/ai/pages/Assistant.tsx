import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { Bot, Info, LoaderCircle, RefreshCw, Send, Sparkles, UserRound } from 'lucide-react'
import { RequireUser } from '@/app/Gate'
import { Btn, ErrorBar, Page, Tag } from '@/app/ui'
import {
  aiApi,
  ApiError,
  organizationsApi,
  type AIContextCategory,
  type AIContextSelection,
  type Organization,
} from '@/lib/api'
import { buildAIChatRequest } from '@/ai/contextSelection'
import { useAuth } from '@/lib/auth'

const MAX_MESSAGE_CHARS = 4000

const starterPrompts = [
  'What should I consider when planning a tournament?',
  'Explain the difference between league and knockout formats.',
  'How can I make a tournament schedule easier to follow?',
]

type ConversationMessage = {
  id: number
  role: 'user' | 'assistant'
  content: string
  contextSelection?: AIContextSelection
  provider?: string
  model?: string
  error?: string
}

const contextOptions: {
  category: AIContextCategory
  label: string
  description: string
}[] = [
  {
    category: 'public_tournaments',
    label: 'Public tournaments',
    description: 'Non-draft tournament summaries, including sport, format, status, dates and approved counts.',
  },
  {
    category: 'owned_tournaments',
    label: 'Tournaments you own',
    description: 'Tournament summaries owned directly by your account or by an active organization you own.',
  },
  {
    category: 'registration_management',
    label: 'Registration management',
    description: 'Approved counts and, where permitted, pending counts. No individual rosters or player details.',
  },
  {
    category: 'assigned_scorer_matches',
    label: 'Assigned scorer matches',
    description: 'Schedule, status and result details for matches assigned to your account.',
  },
  {
    category: 'organization_profiles',
    label: 'Organization profiles',
    description: 'Names, slugs and access roles for organizations the backend authorizes.',
  },
]

function contextCategoryLabel(category: AIContextCategory) {
  return contextOptions.find((option) => option.category === category)?.label ?? category
}

function formatContextSelection(
  categories: readonly AIContextCategory[],
  organizationCount: number,
) {
  if (!categories.length) return 'None; only your message will be sent.'
  return categories
    .map((category) => {
      if (category !== 'organization_profiles') return contextCategoryLabel(category)
      return organizationCount
        ? `${contextCategoryLabel(category)} (${organizationCount} specific)`
        : `${contextCategoryLabel(category)} (category-level)`
    })
    .join(', ')
}

function friendlyError(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 0) return error.message
    if (error.status === 401) return 'Your session has expired. Sign in again to continue.'
    if (error.status === 429) return 'The assistant is busy or you have reached the request limit. Try again shortly.'
    if (error.status === 503) return 'The AI service is currently unavailable. Try again later.'
    if (error.status === 504) return 'The AI provider took too long to respond. Please try again.'
  }
  return 'The assistant could not respond. Please try again.'
}

export function Assistant() {
  const { user } = useAuth()
  return (
    <RequireUser>
      <AssistantPage key={user?.id ?? 'anonymous'} />
    </RequireUser>
  )
}

function AssistantPage() {
  const [messages, setMessages] = useState<ConversationMessage[]>([])
  const [draft, setDraft] = useState('')
  const [pending, setPending] = useState(false)
  const [selectedCategories, setSelectedCategories] = useState<AIContextCategory[]>([])
  const [selectedOrganizationIds, setSelectedOrganizationIds] = useState<number[]>([])
  const [organizationOptions, setOrganizationOptions] = useState<Organization[] | null>(null)
  const [organizationLoading, setOrganizationLoading] = useState(false)
  const [organizationLoadError, setOrganizationLoadError] = useState(false)
  const composerRef = useRef<HTMLTextAreaElement>(null)
  const transcriptRef = useRef<HTMLDivElement>(null)
  const nextId = useRef(0)
  const requestInFlight = useRef(false)
  const organizationListRequested = useRef(false)
  const characterCount = Array.from(draft).length
  const organizationSelectionLoading =
    selectedCategories.includes('organization_profiles') && organizationLoading
  const canSend =
    Boolean(draft.trim()) &&
    characterCount <= MAX_MESSAGE_CHARS &&
    !pending &&
    !organizationSelectionLoading
  const selectedContextSummary = formatContextSelection(
    selectedCategories,
    selectedOrganizationIds.length,
  )

  useEffect(() => {
    const transcript = transcriptRef.current
    if (transcript) transcript.scrollTop = transcript.scrollHeight
  }, [messages, pending])

  const loadOrganizationOptions = () => {
    if (organizationListRequested.current) return
    organizationListRequested.current = true
    setOrganizationLoading(true)
    setOrganizationLoadError(false)
    void organizationsApi
      .list()
      .then((organizations) => {
        const ids = organizations.map((organization) => organization.id)
        if (
          ids.some((id) => !Number.isInteger(id) || id < 1) ||
          new Set(ids).size !== ids.length
        ) {
          throw new TypeError('Organization list contains invalid identifiers')
        }
        setOrganizationOptions(organizations)
      })
      .catch(() => {
        organizationListRequested.current = false
        setOrganizationLoadError(true)
      })
      .finally(() => setOrganizationLoading(false))
  }

  const changeContextCategory = (category: AIContextCategory, checked: boolean) => {
    if (category === 'organization_profiles') {
      if (checked) {
        loadOrganizationOptions()
      } else {
        setSelectedOrganizationIds([])
      }
    }

    setSelectedCategories((current) =>
      checked
        ? current.includes(category)
          ? current
          : [...current, category]
        : current.filter((selected) => selected !== category),
    )
  }

  const sendMessage = async (
    content: string,
    categories: readonly AIContextCategory[],
    organizationIds: readonly number[],
    retryId?: number,
  ) => {
    if (requestInFlight.current) return
    requestInFlight.current = true
    setPending(true)

    const request = buildAIChatRequest(content, categories, organizationIds)
    const messageId = retryId ?? nextId.current++
    if (retryId === undefined) {
      setMessages((current) => [
        ...current,
        { id: messageId, role: 'user', content, contextSelection: request.context },
      ])
      setDraft('')
    } else {
      setMessages((current) =>
        current.map((message) =>
          message.id === messageId ? { ...message, error: undefined } : message,
        ),
      )
    }

    try {
      const response = await aiApi.chat(request)
      setMessages((current) => [
        ...current,
        {
          id: nextId.current++,
          role: 'assistant',
          content: response.reply,
          provider: response.provider,
          model: response.model,
        },
      ])
    } catch (error) {
      setDraft((current) => current || content)
      setMessages((current) =>
        current.map((message) =>
          message.id === messageId
            ? { ...message, error: friendlyError(error) }
            : message,
        ),
      )
    } finally {
      requestInFlight.current = false
      setPending(false)
    }
  }

  const submitDraft = () => {
    const content = draft.trim()
    if (
      !content ||
      Array.from(content).length > MAX_MESSAGE_CHARS ||
      pending ||
      organizationSelectionLoading
    ) {
      return
    }
    void sendMessage(content, selectedCategories, selectedOrganizationIds)
  }

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    submitDraft()
  }

  const handleComposerKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (
      event.key === 'Enter' &&
      !event.shiftKey &&
      !event.nativeEvent.isComposing
    ) {
      event.preventDefault()
      submitDraft()
    }
  }

  return (
    <Page>
      <div className="mx-auto flex max-w-5xl flex-col gap-6 px-4 py-8 md:px-8 md:py-10">
        <header className="flex flex-col gap-4 border-b-2 border-foreground pb-6 sm:flex-row sm:items-end sm:justify-between">
          <div className="flex flex-col gap-3">
            <Tag>Assistant</Tag>
            <h1 className="text-4xl font-black tracking-tight md:text-5xl">
              ArenaHub <span className="text-primary">AI</span>
            </h1>
            <p className="max-w-2xl text-sm leading-relaxed opacity-75 md:text-base">
              Ask for guidance about tournaments and ArenaHub workflows. Replies are generated by
              ArenaHub&apos;s configured AI provider.
            </p>
          </div>
          <div className="flex w-fit items-center gap-2 rounded-full border border-foreground/25 bg-white/50 px-3 py-2 font-mono text-[10px] font-bold uppercase tracking-wider">
            <Sparkles className="size-4 text-accent" aria-hidden />
            AI-generated responses
          </div>
        </header>

        <p className="flex items-start gap-3 rounded-xl border border-accent/25 bg-accent/5 px-4 py-3 text-xs leading-relaxed">
          <Info className="mt-0.5 size-4 shrink-0 text-accent" aria-hidden />
          <span>
            Each request is independent: it sends only the new message and the categories shown for
            that message. Earlier conversation is never sent; the transcript stays local to this page.
          </span>
        </p>

        <section
          aria-label="Conversation with ArenaHub AI"
          aria-busy={pending}
          className="overflow-hidden rounded-2xl border-2 border-foreground bg-white/60 shadow-[6px_6px_0_0_rgba(13,14,17,0.12)]"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-foreground/15 px-4 py-3 md:px-6">
            <h2 className="font-mono text-xs font-bold uppercase tracking-widest">Conversation</h2>
            <span className="rounded-full bg-accent/10 px-3 py-1 font-mono text-[10px] font-bold uppercase tracking-wider text-foreground">
              Local to this page
            </span>
          </div>

          <div
            ref={transcriptRef}
            role="log"
            aria-label="Conversation messages"
            aria-live="polite"
            aria-relevant="additions text"
            className="h-[min(58vh,38rem)] min-h-[320px] overflow-y-auto px-4 py-5 md:px-6 md:py-7"
          >
            {messages.length === 0 ? (
              <div className="flex min-h-full flex-col items-center justify-center gap-5 py-5 text-center">
                <div className="flex size-14 items-center justify-center rounded-2xl bg-accent/10 text-accent">
                  <Bot className="size-7" aria-hidden />
                </div>
                <div className="flex max-w-xl flex-col gap-2">
                  <h3 className="text-xl font-bold">What would you like help with?</h3>
                  <p className="text-sm leading-relaxed opacity-70">
                    Ask a question or choose an example to get started. Tournament and account
                    records are included only when you enable their categories below. The assistant
                    cannot make changes.
                  </p>
                </div>
                <ul className="flex w-full max-w-2xl flex-col gap-2 sm:flex-row sm:flex-wrap sm:justify-center">
                  {starterPrompts.map((prompt) => (
                    <li key={prompt}>
                      <button
                        type="button"
                        onClick={() => {
                          setDraft(prompt)
                          composerRef.current?.focus()
                        }}
                        className="w-full rounded-xl border border-foreground/20 bg-background px-4 py-3 text-left text-sm transition-colors hover:border-accent hover:bg-accent/5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent sm:w-auto sm:max-w-60"
                      >
                        {prompt}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <div className="flex flex-col gap-5">
                {messages.map((message) => (
                  <article
                    key={message.id}
                    className={`flex min-w-0 gap-3 ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}
                  >
                    {message.role === 'assistant' ? (
                      <div className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-accent/10 text-accent">
                        <Bot className="size-5" aria-hidden />
                      </div>
                    ) : null}
                    <div className={`min-w-0 max-w-[calc(100%-3rem)] ${message.role === 'user' ? 'order-first' : ''}`}>
                      <div
                        className={`rounded-2xl px-4 py-3 ${
                          message.role === 'user'
                            ? 'bg-foreground text-background'
                            : 'border border-foreground/15 border-l-4 border-l-accent bg-background text-foreground'
                        }`}
                      >
                        <p className="mb-1 font-mono text-[10px] font-bold uppercase tracking-widest opacity-70">
                          {message.role === 'user' ? 'You' : 'ArenaHub AI'}
                        </p>
                        <p className="whitespace-pre-wrap break-words [overflow-wrap:anywhere] text-sm leading-relaxed">
                          {message.content}
                        </p>
                        {message.role === 'user' ? (
                          <p className="mt-3 border-t border-background/15 pt-2 font-mono text-[10px] leading-relaxed opacity-70">
                            Context sent:{' '}
                            {message.contextSelection?.categories?.length
                              ? formatContextSelection(
                                  message.contextSelection.categories,
                                  message.contextSelection.organization_ids?.length ?? 0,
                                )
                              : 'none'}
                          </p>
                        ) : null}
                        {message.provider && message.model ? (
                          <p className="mt-3 border-t border-foreground/10 pt-2 font-mono text-[10px] uppercase tracking-wider opacity-60">
                            Generated by {message.provider} | {message.model}
                          </p>
                        ) : null}
                      </div>
                      {message.error ? (
                        <ErrorBar>
                          <div className="flex flex-wrap items-center justify-between gap-3">
                            <span>{message.error}</span>
                            <button
                              type="button"
                              disabled={pending}
                              onClick={() =>
                                void sendMessage(
                                  message.content,
                                  message.contextSelection?.categories ?? [],
                                  message.contextSelection?.organization_ids ?? [],
                                  message.id,
                                )
                              }
                              className="inline-flex items-center gap-2 rounded-lg border border-foreground px-3 py-2 font-mono text-[10px] font-bold uppercase tracking-widest text-foreground transition-colors hover:bg-foreground hover:text-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-foreground disabled:opacity-50"
                            >
                              <RefreshCw className="size-3.5" aria-hidden />
                              Retry
                            </button>
                          </div>
                        </ErrorBar>
                      ) : null}
                    </div>
                    {message.role === 'user' ? (
                      <div className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-primary/15 text-foreground">
                        <UserRound className="size-5" aria-hidden />
                      </div>
                    ) : null}
                  </article>
                ))}
                {pending ? (
                  <div className="flex items-center gap-3" role="status" aria-live="polite">
                    <div className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-accent/10 text-accent">
                      <Bot className="size-5" aria-hidden />
                    </div>
                    <div className="flex items-center gap-2 rounded-2xl border border-foreground/15 bg-background px-4 py-3 text-sm">
                      <LoaderCircle className="size-4 animate-spin text-accent" aria-hidden />
                      <span>Waiting for ArenaHub AI...</span>
                    </div>
                  </div>
                ) : null}
              </div>
            )}
          </div>

          <div className="border-t border-foreground/15 bg-background/80 p-4 md:p-6">
            <details className="mb-4 rounded-xl border border-foreground/15 bg-background/70">
              <summary className="flex cursor-pointer flex-wrap items-center justify-between gap-2 rounded-xl px-4 py-3 font-mono text-xs font-bold uppercase tracking-widest focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent">
                <span>Choose context categories</span>
                <span className="rounded-full bg-accent/10 px-3 py-1 text-[10px]">
                  {selectedCategories.length} of 5 selected
                </span>
              </summary>
              <fieldset disabled={pending} className="grid gap-2 px-4 pb-4 sm:grid-cols-2">
                <legend className="sr-only">Context categories to include with each request</legend>
                {contextOptions.map((option) => {
                  const checked = selectedCategories.includes(option.category)
                  return (
                    <label
                      key={option.category}
                      className={`flex cursor-pointer items-start gap-3 rounded-xl border p-3 transition-colors ${
                        checked
                          ? 'border-accent bg-accent/5'
                          : 'border-foreground/15 bg-white/40 hover:border-foreground/40'
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={(event) =>
                          changeContextCategory(option.category, event.currentTarget.checked)
                        }
                        className="mt-1 size-4 shrink-0 accent-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2"
                      />
                      <span className="flex min-w-0 flex-col gap-1">
                        <span className="text-sm font-bold">{option.label}</span>
                        <span className="text-xs leading-relaxed opacity-70">{option.description}</span>
                      </span>
                    </label>
                  )
                })}
              </fieldset>
              {selectedCategories.includes('organization_profiles') ? (
                <div className="mx-4 mb-4 rounded-xl border border-foreground/15 bg-white/40 p-3">
                  <div className="mb-3">
                    <p className="font-mono text-[10px] font-bold uppercase tracking-widest">
                      Specific organizations (optional, up to 4)
                    </p>
                    <p className="mt-1 text-xs leading-relaxed opacity-70">
                      Choices come only from the authenticated organization list. The server
                      rechecks access for every request; only checked organization IDs are sent.
                    </p>
                  </div>
                  {organizationLoading ? (
                    <p className="flex items-center gap-2 py-2 text-xs" role="status" aria-live="polite">
                      <LoaderCircle className="size-4 animate-spin text-accent" aria-hidden />
                      Loading available organizations...
                    </p>
                  ) : null}
                  {organizationLoadError ? (
                    <ErrorBar>
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <span>
                          Could not load the authorized organization list. You can retry, or send
                          category-level context without IDs; some accounts may receive no
                          organization profiles without explicit IDs.
                        </span>
                        <button
                          type="button"
                          disabled={pending}
                          onClick={loadOrganizationOptions}
                          className="rounded-lg border border-foreground px-3 py-2 text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-foreground disabled:opacity-50"
                        >
                          Retry list
                        </button>
                      </div>
                    </ErrorBar>
                  ) : null}
                  {organizationOptions && organizationOptions.length === 0 ? (
                    <p className="py-2 text-xs leading-relaxed opacity-70">
                      No organizations are available from the existing authorized list. It does
                      not provide a platform-wide directory, so organization-specific context
                      cannot be selected here; category-level requests may return no organization
                      profiles.
                    </p>
                  ) : null}
                  {organizationOptions && organizationOptions.length > 0 ? (
                    <fieldset disabled={pending} className="flex flex-col gap-2">
                      <legend className="sr-only">Choose organizations for AI context</legend>
                      <div className="grid max-h-56 gap-2 overflow-y-auto sm:grid-cols-2">
                        {organizationOptions.map((organization) => {
                          const checked = selectedOrganizationIds.includes(organization.id)
                          const selectionLimitReached =
                            !checked && selectedOrganizationIds.length >= 4
                          return (
                            <label
                              key={organization.id}
                              className={`flex items-center gap-3 rounded-lg border px-3 py-2 text-sm ${
                                checked
                                  ? 'border-accent bg-accent/5'
                                  : 'border-foreground/15 bg-background'
                              } ${selectionLimitReached ? 'cursor-not-allowed opacity-50' : 'cursor-pointer'}`}
                            >
                              <input
                                type="checkbox"
                                checked={checked}
                                disabled={selectionLimitReached}
                                onChange={(event) => {
                                  const isChecked = event.currentTarget.checked
                                  setSelectedOrganizationIds((current) =>
                                    isChecked
                                      ? current.includes(organization.id) || current.length >= 4
                                        ? current
                                        : [...current, organization.id]
                                      : current.filter((id) => id !== organization.id),
                                  )
                                }}
                                className="size-4 shrink-0 accent-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 disabled:opacity-50"
                              />
                              <span className="min-w-0 break-words">{organization.name}</span>
                            </label>
                          )
                        })}
                      </div>
                      <p className="font-mono text-[10px] uppercase tracking-wider opacity-60">
                        {selectedOrganizationIds.length} / 4 organizations selected
                      </p>
                    </fieldset>
                  ) : null}
                </div>
              ) : null}
              <p className="border-t border-foreground/10 px-4 py-3 text-xs leading-relaxed opacity-70">
                Selections stay on this page only and apply to each message while enabled. The
                backend checks access every time and supplies up to four authorized records per
                selected category. For organization profiles, only selected organization IDs are
                sent; organization names and other profile fields stay out of the request body.
              </p>
            </details>

            <div
              aria-live="polite"
              className="mb-4 rounded-lg border-l-4 border-accent bg-accent/5 px-3 py-2"
            >
              <p className="font-mono text-[10px] font-bold uppercase tracking-widest">
                Context for next message
              </p>
              <p className="mt-1 text-xs leading-relaxed">{selectedContextSummary}</p>
            </div>

            <form onSubmit={handleSubmit} className="flex flex-col gap-3">
              <label htmlFor="assistant-message" className="font-mono text-xs font-bold uppercase tracking-widest">
                Your message
              </label>
              <textarea
                ref={composerRef}
                id="assistant-message"
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={handleComposerKeyDown}
                rows={3}
                placeholder="Ask a question…"
                aria-describedby="assistant-message-help assistant-character-count"
                aria-invalid={characterCount > MAX_MESSAGE_CHARS}
                className="w-full resize-y rounded-xl border-2 border-foreground bg-background px-4 py-3 text-sm leading-relaxed outline-none transition-colors placeholder:text-foreground/45 focus:border-accent focus:ring-2 focus:ring-accent/30"
              />
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
                  <span
                    id="assistant-character-count"
                    aria-live="off"
                    className={`font-mono text-[10px] uppercase tracking-wider ${
                      characterCount > MAX_MESSAGE_CHARS ? 'font-bold text-primary' : 'opacity-60'
                    }`}
                  >
                    {characterCount.toLocaleString()} / {MAX_MESSAGE_CHARS.toLocaleString()} characters
                  </span>
                  <span id="assistant-message-help" className="font-mono text-[10px] uppercase tracking-wider opacity-60">
                    Enter to send | Shift+Enter for a new line
                  </span>
                </div>
                <Btn
                  variant="primary"
                  type="submit"
                  disabled={!canSend}
                  className="rounded-xl px-5 py-3 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2"
                >
                  {pending ? (
                    <LoaderCircle className="size-4 animate-spin" aria-hidden />
                  ) : (
                    <Send className="size-4" aria-hidden />
                  )}
                  {pending ? 'Sending…' : 'Send'}
                </Btn>
              </div>
            </form>
          </div>
        </section>
      </div>
    </Page>
  )
}
