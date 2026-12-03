import { useEffect, useState } from 'react'
import { Link, Navigate, useSearchParams } from 'react-router-dom'
import { AlertTriangle, KeyRound, Loader2, LogIn } from 'lucide-react'
import api from '@/lib/api'
import { useAuthStore } from '@/store/auth'
import { AuthLayout } from '@/components/layout/AuthLayout'

interface SsoConfig {
  enabled: boolean
  provider_name: string
  password_login_enabled: boolean
}

/** Friendly text for the `sso_error` code the backend puts on /login after a
 * failed single-sign-on attempt. Unknown codes fall back to a generic line. */
const SSO_ERRORS: Record<string, string> = {
  no_account: 'You signed in successfully, but you don’t have a Nexus account yet. Ask an administrator to invite you.',
  account_deactivated: 'Your Nexus account is deactivated. Ask an administrator to re-enable it.',
  domain_not_allowed: 'That email address isn’t allowed to sign in to Nexus.',
  identity_conflict: 'That email is already linked to a different sign-in identity. Ask an administrator for help.',
  email_not_verified: 'Your identity provider reports that your email address isn’t verified yet.',
  no_email: 'Your identity provider didn’t share an email address, so Nexus can’t tell who you are.',
  access_denied: 'Sign-in was cancelled.',
  session_expired: 'The sign-in attempt timed out. Please try again.',
  state_mismatch: 'The sign-in attempt couldn’t be verified. Please try again.',
  provider_unreachable: 'The single sign-on service can’t be reached right now. Please try again shortly.',
  not_configured: 'Single sign-on isn’t set up on this server.',
}
const SSO_ERROR_FALLBACK = 'Single sign-on failed. Please try again, or contact an administrator if it keeps happening.'

export function LoginPage() {
  const user = useAuthStore((s) => s.user)
  const login = useAuthStore((s) => s.login)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [searchParams] = useSearchParams()
  const ssoErrorCode = searchParams.get('sso_error')
  const [sso, setSso] = useState<SsoConfig | null>(null)
  const [ssoRedirecting, setSsoRedirecting] = useState(false)
  // When password sign-in is restricted to administrators, the form stays
  // tucked away until asked for.
  const [showPasswordForm, setShowPasswordForm] = useState(false)

  useEffect(() => {
    api
      .get<SsoConfig>('/auth/sso/config')
      .then(({ data }) => setSso(data))
      .catch(() => setSso(null)) // older backend or network hiccup: plain password login
  }, [])

  const ssoEnabled = Boolean(sso?.enabled)
  const passwordFormVisible = !ssoEnabled || sso?.password_login_enabled || showPasswordForm

  if (user) return <Navigate to="/documents" replace />

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      await login(email, password)
    } catch (err) {
      const status = (err as { response?: { status?: number } })?.response?.status
      setError(
        status === 403
          ? 'Password sign-in is disabled for your account. Use single sign-on.'
          : status === 429
            ? 'Too many attempts. Please wait a minute and try again.'
            : 'Invalid email/username or password',
      )
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthLayout>
      {ssoErrorCode && (
        <p role="alert" className="login-error mb-4 flex items-start gap-1.5">
          <AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" aria-hidden />
          <span>{SSO_ERRORS[ssoErrorCode] ?? SSO_ERROR_FALLBACK}</span>
        </p>
      )}

      {ssoEnabled && (
        <>
          {/* A real navigation (not an XHR): the backend answers with a
              redirect to the identity provider. */}
          <a href="/api/auth/sso/login" onClick={() => setSsoRedirecting(true)} className="submit-button">
            {ssoRedirecting ? <Loader2 className="w-4 h-4 animate-spin" /> : <KeyRound className="w-4 h-4" />}
            <span>Sign in with {sso?.provider_name}</span>
          </a>
          {passwordFormVisible ? (
            <div className="login-divider">
              {sso?.password_login_enabled ? 'or use your password' : 'administrator sign-in'}
            </div>
          ) : (
            <div className="text-center mt-4">
              <button type="button" onClick={() => setShowPasswordForm(true)} className="login-link">
                Administrator sign-in with a password
              </button>
            </div>
          )}
        </>
      )}

      {passwordFormVisible && (
        <form onSubmit={handleSubmit}>
          {error && (
            <p role="alert" className="login-error mb-4 flex items-start gap-1.5">
              <AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" aria-hidden />
              <span>{error}</span>
            </p>
          )}
          <label className="field-label" htmlFor="login-email">
            Email or username
          </label>
          <input
            id="login-email"
            type="text"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="field-input"
            placeholder="Enter your email or username"
            required
            autoFocus={!ssoEnabled}
            autoComplete="username"
            autoCapitalize="off"
            autoCorrect="off"
            spellCheck={false}
          />
          <div className="flex justify-between items-baseline mt-4">
            <label className="field-label" htmlFor="login-password">
              Password
            </label>
            <Link to="/forgot-password" className="login-link">
              Forgot password?
            </Link>
          </div>
          <input
            id="login-password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="field-input"
            placeholder="Enter your password"
            autoComplete="current-password"
            required
          />
          <button
            type="submit"
            disabled={loading}
            className={ssoEnabled ? 'submit-button submit-button--outline mt-6' : 'submit-button mt-6'}
          >
            {loading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <LogIn className="w-3.5 h-3.5" />}
            <span>{ssoEnabled ? 'Sign in with password' : 'Sign In'}</span>
          </button>
        </form>
      )}
    </AuthLayout>
  )
}
