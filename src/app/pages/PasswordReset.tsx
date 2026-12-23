import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ArrowRight, MailCheck } from 'lucide-react'
import { api } from '@/lib/api'
import { AuthShell } from './AuthShell'
import { ErrorBar, Field, inputCls } from '../ui'

const submitCls =
  'clip-slash flex items-center justify-center gap-2 bg-foreground px-6 py-5 font-mono text-sm font-bold uppercase tracking-widest text-background transition-colors hover:bg-primary hover:text-primary-foreground disabled:opacity-50'

/** /forgot-password: ask for a reset link. The answer never reveals whether the email has an account. */
export function ForgotPassword() {
  const [email, setEmail] = useState('')
  const [busy, setBusy] = useState(false)
  const [sent, setSent] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      setSent((await api.forgotPassword(email.trim())).detail)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthShell
      tag="Password reset"
      title={
        <>
          Forgot your <span className="text-primary-ink">password?</span>
        </>
      }
      kicker="Enter your account's email and we'll send a link to choose a new password. The link works once and expires in 30 minutes."
    >
      {sent ? (
        <div className="flex flex-col gap-4" role="status">
          <MailCheck className="size-8 text-primary-ink" aria-hidden />
          <p className="text-lg font-semibold">{sent}</p>
          <p className="text-sm opacity-70">Check your inbox (and spam folder). Nothing arrived? You can ask again in a few minutes.</p>
          <Link to="/login" className="font-semibold underline underline-offset-4">
            Back to sign in
          </Link>
        </div>
      ) : (
        <form onSubmit={submit} className="flex flex-col gap-6">
          <Field label="Email">
            <input className={inputCls} type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </Field>
          {error ? <ErrorBar>{error}</ErrorBar> : null}
          <button type="submit" disabled={busy} className={submitCls}>
            {busy ? 'Sending…' : 'Send reset link'} <ArrowRight className="size-4" aria-hidden />
          </button>
          <Link to="/login" className="text-sm font-semibold underline underline-offset-4">
            Back to sign in
          </Link>
        </form>
      )}
    </AuthShell>
  )
}

/** /reset-password?token=…: choose a new password. Signs the account out everywhere. */
export function ResetPassword() {
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const nav = useNavigate()
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (password !== confirm) return setError("The two passwords don't match.")
    setBusy(true)
    setError(null)
    try {
      await api.resetPassword(token, password)
      nav('/login?reset=1', { replace: true })
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }

  return (
    <AuthShell
      tag="Password reset"
      title={
        <>
          Choose a new <span className="text-primary-ink">password</span>
        </>
      }
      kicker="After this, you'll be signed out on every device and can sign in with the new password."
    >
      {!token ? (
        <div className="flex flex-col gap-4">
          <ErrorBar>This page needs the link from your reset email.</ErrorBar>
          <Link to="/forgot-password" className="font-semibold underline underline-offset-4">
            Request a new link
          </Link>
        </div>
      ) : (
        <form onSubmit={submit} className="flex flex-col gap-6">
          <Field label="New password" hint="At least 6 characters.">
            <input className={inputCls} type="password" autoComplete="new-password" required minLength={6} maxLength={128}
              value={password} onChange={(e) => setPassword(e.target.value)} />
          </Field>
          <Field label="Repeat new password">
            <input className={inputCls} type="password" autoComplete="new-password" required minLength={6} maxLength={128}
              value={confirm} onChange={(e) => setConfirm(e.target.value)} />
          </Field>
          {error ? <ErrorBar>{error}</ErrorBar> : null}
          {error?.includes('expired') ? (
            <Link to="/forgot-password" className="text-sm font-semibold underline underline-offset-4">
              Request a new link
            </Link>
          ) : null}
          <button type="submit" disabled={busy} className={submitCls}>
            {busy ? 'Saving…' : 'Save new password'} <ArrowRight className="size-4" aria-hidden />
          </button>
        </form>
      )}
    </AuthShell>
  )
}
