import { StrictMode, useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { App } from './App'
import { Cursor } from '@/components/Cursor'
import { LiveHub } from '@/streaming/pages/LiveHub'
import { NewChannel } from '@/streaming/pages/NewChannel'
import { Watch } from '@/streaming/pages/Watch'
import { Studio } from '@/streaming/pages/Studio'
import { Login } from '@/app/pages/Login'
import { Register } from '@/app/pages/Register'
import { AuthProvider } from '@/lib/auth'
import { AdminUsers } from '@/app/pages/AdminUsers'
import { Notifications } from '@/app/pages/Notifications'
import { TournamentList } from '@/tournaments/pages/TournamentList'
import { TournamentDetail } from '@/tournaments/pages/TournamentDetail'
import { TournamentForm } from '@/tournaments/pages/TournamentForm'
import { TeamForm } from '@/tournaments/pages/TeamForm'
import { MyTeams } from '@/tournaments/pages/MyTeams'
import { ScorerMatches } from '@/tournaments/pages/ScorerMatches'
import './index.css'

/** Scroll to top on page change, or to the #section when the URL has one. */
function ScrollManager() {
  const { pathname, hash } = useLocation()
  useEffect(() => {
    if (hash) {
      requestAnimationFrame(() => document.getElementById(hash.slice(1))?.scrollIntoView())
    } else {
      window.scrollTo(0, 0)
    }
  }, [pathname, hash])
  return null
}

function Shell() {
  return (
    <>
      <ScrollManager />
      <Cursor />
      <Outlet />
    </>
  )
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route element={<Shell />}>
            <Route index element={<App />} />
            <Route path="live" element={<LiveHub />} />
            <Route path="live/new" element={<NewChannel />} />
            <Route path="live/:slug" element={<Watch />} />
            <Route path="studio/:slug" element={<Studio />} />
            <Route path="login" element={<Login />} />
            <Route path="register" element={<Register />} />
            <Route path="tournaments" element={<TournamentList />} />
            <Route path="tournaments/new" element={<TournamentForm />} />
            <Route path="tournaments/:id" element={<TournamentDetail />} />
            <Route path="tournaments/:id/register" element={<TeamForm />} />
            <Route path="teams/:teamId/edit" element={<TeamForm />} />
            <Route path="my-teams" element={<MyTeams />} />
            <Route path="scorer" element={<ScorerMatches />} />
            <Route path="admin/users" element={<AdminUsers />} />
            <Route path="notifications" element={<Notifications />} />
            <Route path="*" element={<App />} />
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  </StrictMode>,
)
