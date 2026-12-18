import { useState } from 'react'
import type { FormEvent } from 'react'
import { useAuth } from '../auth/AuthContext'
import { Button, ErrorBanner, Field, Input, NoticeBar } from '../components/ui'

type Mode = 'signin' | 'register'

export function LoginPage() {
  const { login, register, error } = useAuth()
  const [mode, setMode] = useState<Mode>('signin')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [fullName, setFullName] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [localError, setLocalError] = useState<string | null>(null)

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setLocalError(null)
    if (!email.trim() || !password) {
      setLocalError('Email and password are required.')
      return
    }
    setSubmitting(true)
    try {
      if (mode === 'signin') await login(email.trim(), password)
      else await register(email.trim(), password, fullName.trim() || email.trim().split('@')[0])
    } catch (err) {
      setLocalError(err instanceof Error ? err.message : String(err))
    } finally {
      setSubmitting(false)
    }
  }

  const message = localError ?? error

  return (
    <div className="flex min-h-full items-center justify-center bg-ink-950 px-4 py-10">
      <div className="w-full max-w-[420px]">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded border border-accent-500/50 bg-accent-600/20 text-[15px] font-bold text-accent-300">
            M
          </div>
          <div>
            <div className="text-[15px] font-semibold tracking-tight text-ink-50">M&amp;A Intelligence OS</div>
            <div className="text-[11px] uppercase tracking-[0.16em] text-ink-500">Decision platform</div>
          </div>
        </div>

        <form
          onSubmit={onSubmit}
          className="rounded-lg border border-ink-700 bg-ink-850 p-5 shadow-[0_18px_50px_-24px_rgba(0,0,0,0.9)]"
        >
          <h1 className="text-[14px] font-semibold text-ink-100">
            {mode === 'signin' ? 'Sign in' : 'Create an account'}
          </h1>
          <p className="mt-1 text-[11.5px] leading-relaxed text-ink-400">
            {mode === 'signin'
              ? 'Access your workspaces, deals and model runs.'
              : 'Accounts are local to this deployment; no data leaves the service.'}
          </p>

          <div className="mt-4 grid gap-3">
            {mode === 'register' && (
              <Field label="Full name">
                <Input
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Jane Analyst"
                  autoComplete="name"
                />
              </Field>
            )}
            <Field label="Email" required>
              <Input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="jane@firm.com"
                autoComplete="email"
              />
            </Field>
            <Field label="Password" required hint={mode === 'register' ? 'Minimum 8 characters.' : undefined}>
              <Input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                autoComplete={mode === 'signin' ? 'current-password' : 'new-password'}
              />
            </Field>
          </div>

          {message && (
            <div className="mt-3">
              <ErrorBanner message={message} />
            </div>
          )}

          <div className="mt-4 flex items-center justify-between gap-3">
            <Button type="submit" variant="primary" disabled={submitting}>
              {submitting ? 'Working…' : mode === 'signin' ? 'Sign in' : 'Create account'}
            </Button>
            <button
              type="button"
              className="text-[11.5px] text-accent-300 hover:text-accent-400"
              onClick={() => {
                setMode(mode === 'signin' ? 'register' : 'signin')
                setLocalError(null)
              }}
            >
              {mode === 'signin' ? 'Create an account' : 'Back to sign in'}
            </button>
          </div>
        </form>

        <div className="mt-4">
          <NoticeBar>
            Live SEC EDGAR ingestion is available for US public companies. Committed benchmark cases
            (Synopsys/ANSYS, Cisco/Splunk) are included for full-model validation; every figure is source-labeled.
          </NoticeBar>
        </div>
      </div>
    </div>
  )
}
