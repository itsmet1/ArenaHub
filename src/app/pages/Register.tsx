import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ArrowRight } from 'lucide-react'
import { useAuth } from '@/lib/auth'
import { AuthShell, safeNext } from './AuthShell'
import { ErrorBar, Field, Segmented, inputCls } from '../ui'

type SignupRole = 'viewer' | 'player' | 'captain'

export function Register() {
  const { register } = useAuth()
  const nav = useNavigate()
  const [params] = useSearchParams()
  const next = safeNext(params.get('next'))
  const [name, setName] = useState('')
  const [username, setUsername] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState<SignupRole>('viewer')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await register({ name: name.trim(), username: username.trim(), email: email.trim(), password, role })
      nav(next, { replace: true })
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }

  return (
    <AuthShell
      tag="Create account"
      title={
        <>
          Join the <span className="text-primary-ink">arena</span>
        </>
      }
      kicker="Watch and follow matches, join a team as a player, or register a team as its captain. Organizer and scorer accounts are given out by an admin."
    >
      <form onSubmit={submit} className="flex flex-col gap-6">
        <Field label="Name">
          <input
            className={inputCls}
            autoComplete="name"
            required
            minLength={2}
            maxLength={100}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </Field>
        <Field label="Username" hint="Unique. Team captains use this to add you.">
          <input
            className={inputCls}
            autoComplete="username"
            required
            minLength={3}
            maxLength={30}
            pattern="[A-Za-z0-9_.-]+"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="rahim.m"
          />
        </Field>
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
        <Field label="Password" hint="At least 6 characters.">
          <input
            className={inputCls}
            type="password"
            autoComplete="new-password"
            required
            minLength={6}
            maxLength={128}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </Field>
        <div className="flex flex-col gap-2">
          <span className="font-mono text-xs uppercase tracking-widest opacity-70">I want to</span>
          <Segmented<SignupRole>
            label="Account type"
            value={role}
            onChange={setRole}
            options={[
              { value: 'viewer', label: 'Watch & follow' },
              { value: 'player', label: 'Join a team' },
              { value: 'captain', label: 'Captain a team' },
            ]}
          />
        </div>
        {error ? <ErrorBar>{error}</ErrorBar> : null}
        <button
          type="submit"
          disabled={busy}
          className="clip-slash flex items-center justify-center gap-2 bg-foreground px-6 py-5 font-mono text-sm font-bold uppercase tracking-widest text-background transition-colors hover:bg-primary hover:text-primary-foreground disabled:opacity-50"
        >
          {busy ? 'Creating…' : 'Create account'} <ArrowRight className="size-4" aria-hidden />
        </button>
        <p className="text-sm opacity-80">
          Already registered?{' '}
          <Link to={`/login?next=${encodeURIComponent(next)}`} className="font-semibold underline underline-offset-4">
            Sign in
          </Link>
        </p>
      </form>
    </AuthShell>
  )
}
