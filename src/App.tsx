import { Nav } from '@/components/Nav'
import { Hero } from '@/components/Hero'
import { Ticker } from '@/components/Ticker'
import { Problem } from '@/components/Problem'
import { Roles } from '@/components/Roles'
import { Workflow } from '@/components/Workflow'
import { Bracket } from '@/components/Bracket'
import { LiveMatch } from '@/components/LiveMatch'
import { Standings } from '@/components/Standings'
import { Broadcast } from '@/components/Broadcast'
import { Signals } from '@/components/Signals'
import { CaseStudy } from '@/components/CaseStudy'
import { Footer } from '@/components/Footer'
import { SkipLink } from '@/app/ui'

export function App() {
  return (
    <>
      <SkipLink />
      <Nav />
      <main id="main" tabIndex={-1} className="outline-none">
        <Hero />
        <Ticker />
        <Problem />
        <Roles />
        <Workflow />
        <Bracket />
        <Standings />
        <LiveMatch />
        <Broadcast />
        <Signals />
        <CaseStudy />
      </main>
      <Footer />
    </>
  )
}
