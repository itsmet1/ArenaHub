import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, getToken, renewSession, setToken, setUnauthorizedHandler, type RegisterInput, type User } from './api'

type AuthState = {
  user: User | null
  /** True until we know whether a stored token is still valid. */
  loading: boolean
  login: (email: string, password: string) => Promise<User>
  register: (input: RegisterInput) => Promise<User>
  logout: () => void
  /** Re-read the signed-in account, e.g. after the server changed its role. */
  refreshUser: () => Promise<void>
}

const AuthContext = createContext<AuthState | null>(null)

// Remembers that this browser had a session, so a page load only tries the refresh cookie when one may
// exist (anonymous visitors would otherwise make a failing request on every page).
const SESSION_HINT = 'arenahub.session'
const hint = {
  get: () => {
    try {
      return localStorage.getItem(SESSION_HINT) === '1'
    } catch {
      return false
    }
  },
  set: (on: boolean) => {
    try {
      if (on) localStorage.setItem(SESSION_HINT, '1')
      else localStorage.removeItem(SESSION_HINT)
    } catch {
      /* storage blocked */
    }
  },
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(() => Boolean(getToken()) || hint.get())

  /** Forget the session in this browser only (the server already ended it). */
  const clearLocal = useCallback(() => {
    setToken(null)
    hint.set(false)
    setUser(null)
  }, [])

  /** Sign out: end the session on the server too, so the refresh cookie can't be reused. */
  const logout = useCallback(() => {
    void api.logout().catch(() => {})
    clearLocal()
  }, [clearLocal])

  useEffect(() => {
    setUnauthorizedHandler(clearLocal)
    if (!getToken() && !hint.get()) return
    ;(async () => {
      try {
        // No access token stored (e.g. storage cleared) but a session may live in the cookie.
        if (!getToken() && !(await renewSession())) {
          clearLocal()
          return
        }
        setUser(await api.me())
      } catch {
        clearLocal()
      } finally {
        setLoading(false)
      }
    })()
  }, [clearLocal])

  const login = useCallback(async (email: string, password: string) => {
    const res = await api.login(email, password)
    setToken(res.access_token)
    hint.set(true)
    setUser(res.user)
    return res.user
  }, [])

  const register = useCallback(async (input: RegisterInput) => {
    const res = await api.register(input)
    setToken(res.access_token)
    hint.set(true)
    setUser(res.user)
    return res.user
  }, [])

  const refreshUser = useCallback(async () => {
    if (!getToken()) return
    try {
      setUser(await api.me())
    } catch {
      /* a 401 already signs out via the unauthorized handler */
    }
  }, [])

  const value = useMemo(
    () => ({ user, loading, login, register, logout, refreshUser }),
    [user, loading, login, register, logout, refreshUser],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>')
  return ctx
}
