import { StrictMode, Suspense, lazy, useEffect, type ComponentType } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { Cursor } from '@/components/Cursor'
import { AuthProvider } from '@/lib/auth'
import './index.css'

/** Code-split a page: its code downloads the first time the route is opened. */
function page<M>(load: () => Promise<M>, pick: (m: M) => ComponentType) {
  return lazy(() => load().then((m) => ({ default: pick(m) })))
}

const App = page(() => import('./App'), (m) => m.App)
const LiveHub = page(() => import('@/streaming/pages/LiveHub'), (m) => m.LiveHub)
const NewChannel = page(() => import('@/streaming/pages/NewChannel'), (m) => m.NewChannel)
const Watch = page(() => import('@/streaming/pages/Watch'), (m) => m.Watch)
const Studio = page(() => import('@/streaming/pages/Studio'), (m) => m.Studio)
const Assistant = page(() => import('@/ai/pages/Assistant'), (m) => m.Assistant)
const Login = page(() => import('@/app/pages/Login'), (m) => m.Login)
const Register = page(() => import('@/app/pages/Register'), (m) => m.Register)
const ForgotPassword = page(() => import('@/app/pages/PasswordReset'), (m) => m.ForgotPassword)
const ResetPassword = page(() => import('@/app/pages/PasswordReset'), (m) => m.ResetPassword)
const AdminUsers = page(() => import('@/app/pages/AdminUsers'), (m) => m.AdminUsers)
const AdminTournaments = page(() => import('@/app/admin/AdminTournaments'), (m) => m.AdminTournaments)
const AdminAudit = page(() => import('@/app/admin/AdminAudit'), (m) => m.AdminAudit)
const Notifications = page(() => import('@/app/pages/Notifications'), (m) => m.Notifications)
const TournamentList = page(() => import('@/tournaments/pages/TournamentList'), (m) => m.TournamentList)
const TournamentDetail = page(() => import('@/tournaments/pages/TournamentDetail'), (m) => m.TournamentDetail)
const TournamentForm = page(() => import('@/tournaments/pages/TournamentForm'), (m) => m.TournamentForm)
const TeamForm = page(() => import('@/tournaments/pages/TeamForm'), (m) => m.TeamForm)
const CreateTeam = page(() => import('@/tournaments/pages/TeamForm'), (m) => m.CreateTeam)
const Following = page(() => import('@/tournaments/pages/Following'), (m) => m.Following)
const MyTeams = page(() => import('@/tournaments/pages/MyTeams'), (m) => m.MyTeams)
const ScorerMatches = page(() => import('@/tournaments/pages/ScorerMatches'), (m) => m.ScorerMatches)
const ScoreMatch = page(() => import('@/tournaments/pages/ScoreMatch'), (m) => m.ScoreMatch)
const MatchPage = page(() => import('@/tournaments/pages/MatchPage'), (m) => m.MatchPage)
const MyPlayer = page(() => import('@/app/pages/MyPlayer'), (m) => m.MyPlayer)
const PlayerTeamDetails = page(() => import('@/app/pages/MyPlayer'), (m) => m.PlayerTeamDetails)

/** Shown for the split second a page's code is downloading: same background, no layout jump. */
function PageFallback() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-background" role="status" aria-label="Loading">
      <span className="size-3 animate-spin bg-primary" aria-hidden />
    </div>
  )
}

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
      <Suspense fallback={<PageFallback />}>
        <Outlet />
      </Suspense>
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
            <Route path="assistant" element={<Assistant />} />
            <Route path="login" element={<Login />} />
            <Route path="register" element={<Register />} />
            <Route path="forgot-password" element={<ForgotPassword />} />
            <Route path="reset-password" element={<ResetPassword />} />
            <Route path="tournaments" element={<TournamentList />} />
            <Route path="tournaments/new" element={<TournamentForm />} />
            <Route path="tournaments/:id" element={<TournamentDetail />} />
            <Route path="tournaments/:id/register" element={<TeamForm />} />
            <Route path="teams/new" element={<CreateTeam />} />
            <Route path="teams/:teamId/edit" element={<TeamForm />} />
            <Route path="my-teams" element={<MyTeams />} />
            <Route path="following" element={<Following />} />
            <Route path="scorer" element={<ScorerMatches />} />
            <Route path="scorer/matches/:id" element={<ScoreMatch />} />
            <Route path="matches/:id" element={<MatchPage />} />
            <Route path="my-player" element={<MyPlayer />} />
            <Route path="player-teams/:teamId" element={<PlayerTeamDetails />} />
            <Route path="admin" element={<Navigate to="/admin/users" replace />} />
            <Route path="admin/users" element={<AdminUsers />} />
            <Route path="admin/tournaments" element={<AdminTournaments />} />
            <Route path="admin/audit" element={<AdminAudit />} />
            <Route path="notifications" element={<Notifications />} />
            <Route path="*" element={<App />} />
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  </StrictMode>,
)
