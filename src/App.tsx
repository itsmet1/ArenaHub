import { Nav } from '@/components/Nav'
import { Cursor } from '@/components/Cursor'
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

export function App() {
  return (
    <>
      <Cursor />
      <Nav />
      <main>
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
