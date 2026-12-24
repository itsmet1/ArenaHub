import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ArrowRight } from 'lucide-react'
import { useAuth } from '@/lib/auth'
import { AuthShell, safeNext } from './AuthShell'
import { ErrorBar, Field, inputCls } from '../ui'

// Filled in by `python -m app.seed` (password arena123). Shown only in development.
const DEMO = [
  ['Organizer', 'organizer@arenahub.dev'],
  ['Scorer', 'scorer@arenahub.dev'],
  ['Captain', 'cs@arenahub.dev'],
  ['Viewer', 'viewer@arenahub.dev'],
  ['Admin', 'admin@arenahub.dev'],
] as const

export function Login() {
  const { login } = useAuth()
  const nav = useNavigate()
  const [params] = useSearchParams()
  const next = safeNext(params.get('next'))
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await login(email.trim(), password)
      nav(next, { replace: true })
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }

  return (
    <AuthShell
      tag="Sign in"
      title={
        <>
          Welcome <span className="text-primary-ink">back</span>
        </>
      }
      kicker="Organizers run tournaments and streams, scorers update matches, captains manage their teams."
    >
      <form onSubmit={submit} className="flex flex-col gap-6">
        <Field label="Email">
          <input
            className={inputCls}
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </Field>
        <Field label="Password">
          <input
            className={inputCls}
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </Field>
        <Link to="/forgot-password" className="-mt-3 w-fit text-sm font-semibold underline underline-offset-4">
          Forgot password?
        </Link>
        {params.get('reset') ? (
          <p role="status" className="border-l-4 border-accent pl-3 text-sm">
            Password changed. Sign in with your new password.
          </p>
        ) : null}
        {error ? <ErrorBar>{error}</ErrorBar> : null}
        <button
          type="submit"
          disabled={busy}
          className="clip-slash flex items-center justify-center gap-2 bg-foreground px-6 py-5 font-mono text-sm font-bold uppercase tracking-widest text-background transition-colors hover:bg-primary hover:text-primary-foreground disabled:opacity-50"
        >
          {busy ? 'Signing in…' : 'Sign in'} <ArrowRight className="size-4" aria-hidden />
        </button>
        <p className="text-sm opacity-80">
          No account?{' '}
          <Link to={`/register?next=${encodeURIComponent(next)}`} className="font-semibold underline underline-offset-4">
            Create one
          </Link>
        </p>
      </form>

      {import.meta.env.DEV ? (
        <div className="flex flex-col gap-3 border-t-2 border-dashed border-foreground pt-6">
          <span className="font-mono text-xs uppercase tracking-widest opacity-70">Demo accounts · password arena123</span>
          <div className="flex flex-wrap gap-2">
            {DEMO.map(([label, demoEmail]) => (
              <button
                key={demoEmail}
                type="button"
                onClick={() => {
                  setEmail(demoEmail)
                  setPassword('arena123')
                }}
                className="border-2 border-foreground px-2.5 py-1 font-mono text-[10px] font-bold uppercase tracking-widest transition-colors hover:bg-foreground hover:text-background"
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      ) : null}
    </AuthShell>
  )
}
