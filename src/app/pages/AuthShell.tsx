import type { ReactNode } from 'react'
import { Page, SPORT_IMAGE, Tag } from '../ui'

/** Only allow redirects back into this app (never to another site). */
export function safeNext(next: string | null, fallback = '/tournaments'): string {
  return next && next.startsWith('/') && !next.startsWith('//') ? next : fallback
}

/** Two-column layout shared by the sign-in and sign-up pages. */
export function AuthShell({
  tag,
  title,
  kicker,
  children,
}: {
  tag: string
  title: ReactNode
  kicker: string
  children: ReactNode
}) {
  return (
    <Page>
      <div className="mx-auto grid max-w-[1600px] gap-10 px-4 py-12 md:px-8 lg:grid-cols-12">
        <div className="flex flex-col gap-6 lg:col-span-6">
          <Tag>{tag}</Tag>
          <h1 className="display text-7xl md:text-9xl">{title}</h1>
          <p className="max-w-md text-pretty leading-relaxed opacity-80">{kicker}</p>
          <div className="relative hidden aspect-[16/9] overflow-hidden border-2 border-foreground bg-foreground lg:block">
            <img src={SPORT_IMAGE.football} alt="" aria-hidden className="size-full object-cover grayscale contrast-125" />
            <div className="absolute inset-0 bg-primary opacity-30 mix-blend-multiply" aria-hidden />
            <div className="grid-lines absolute inset-0 text-background" aria-hidden />
          </div>
        </div>
        <div className="flex flex-col gap-6 self-start border-2 border-foreground p-5 md:p-8 lg:col-span-6">{children}</div>
      </div>
    </Page>
  )
}
